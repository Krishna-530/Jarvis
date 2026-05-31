import { useEffect, useRef, useState, useCallback } from 'react'

export function useJarvisState() {
  const [state, setState]               = useState('idle')
  const [transcript, setTranscript]     = useState('')
  const [responseText, setResponseText] = useState('')
  const [isStreaming, setIsStreaming]   = useState(false)

  const socketRef                       = useRef(null)
  const recognitionRef                  = useRef(null)
  const silenceTimerRef                 = useRef(null)
  const passiveTimerRef                 = useRef(null)
  const watchdogTimerRef                = useRef(null)
  const finalTranscriptRef              = useRef('')
  const utteranceRef                    = useRef(null) // Prevents TTS garbage collection
  const recognitionLockedRef            = useRef(false) // Prevents abort/start races
  const activeStreamIdRef               = useRef(null) // NEW: Watermarks active stream
  const lastSpokenTextRef               = useRef('')   // NEW: TTS Bleed suppression

  const stateRef = useRef('idle')

  const updateState = useCallback((newState) => {
    if (stateRef.current === newState) return
    console.log(`[Jarvis FSM] Transition: ${stateRef.current} -> ${newState}`)
    stateRef.current = newState
    setState(newState)
  }, [])

  const emit = useCallback((event, data) => {
    if (socketRef.current?.connected) {
      socketRef.current.emit(event, data)
    }
  }, [])

  // ── 1. SOCKET.IO SETUP ────────────────────────────────────────────────────────
  useEffect(() => {
    const SOCKET_URL = process.env.NEXT_PUBLIC_SOCKET_URL || 'http://localhost:8000'

    import('socket.io-client').then(({ io }) => {
      const socket = io(SOCKET_URL, { transports: ['websocket', 'polling'] })
      socketRef.current = socket

      socket.on('connect', () => console.log('[Jarvis Socket] Connected'))
      socket.on('jarvis:error', () => {
        updateState('error')
        setTimeout(() => updateState('idle'), 3000)
      })

      socket.on('jarvis:stream_start', (data) => {
        clearTimeout(watchdogTimerRef.current)
        activeStreamIdRef.current = data?.stream_id || null
        setResponseText('')
        setIsStreaming(true)
      })

      socket.on('jarvis:response_token', (data) => {
        if (data?.stream_id && data.stream_id !== activeStreamIdRef.current) {
          console.warn(`[Jarvis Stream] Dropped stale token for stream ${data.stream_id}`)
          return
        }
        clearTimeout(watchdogTimerRef.current)
        setIsStreaming(true)
        setResponseText((prev) => prev + (data?.text ?? ''))
      })

      socket.on('jarvis:response_chunk', (data) => {
        clearTimeout(watchdogTimerRef.current)
        setIsStreaming(true)
        setResponseText((prev) => prev + (data?.text ?? ''))
      })

      socket.on('jarvis:response_end', (data) => {
        if (data?.stream_id && data.stream_id !== activeStreamIdRef.current) return
        setIsStreaming(false)
      })

      socket.on('jarvis:response_clear', () => {
        setResponseText('')
        setIsStreaming(false)
      })

      socket.on('jarvis:tts', (data) => {
        if (data?.stream_id && data.stream_id !== activeStreamIdRef.current) return
        clearTimeout(watchdogTimerRef.current)
        if (data?.text) {
          updateState('speaking')
          speakText(data.text)
        }
      })
    })

    return () => {
      socketRef.current?.disconnect()
      clearTimeout(watchdogTimerRef.current)
    }
  }, [updateState])

  // ── 2. SPEECH RECOGNITION INIT ────────────────────────────────────────────────
  useEffect(() => {
    if (typeof window === 'undefined') return

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
    if (!SpeechRecognition) return

    const recognition = new SpeechRecognition()
    recognition.continuous = true
    recognition.interimResults = true
    recognition.lang = 'en-US'
    recognitionRef.current = recognition

    const commitTranscript = (text) => {
      const cleanText = text.trim()
      if (!cleanText) {
        if (stateRef.current !== 'speaking' && stateRef.current !== 'thinking') {
            updateState('idle')
        }
        return
      }

      // --- Stop / Interrupt Detection ---
      const cleanLower = cleanText.toLowerCase().replace(/[^\w\s]/g, '')
      if (['stop', 'quiet', 'shut up', 'cancel', 'nevermind', 'stop talking', 'shush'].includes(cleanLower)) {
          console.log('[Jarvis Mic] Interrupt command received. Cancelling current actions.')
          window.speechSynthesis.cancel()
          if (socketRef.current?.connected) {
              socketRef.current.emit('jarvis:cancel_task')
          }
          activeStreamIdRef.current = null // Squelch active stream
          setTranscript('')
          finalTranscriptRef.current = ''
          updateState('idle')
          return
      }

      // --- Transcript Similarity Suppression (TTS Bleed) ---
      const spokenLower = lastSpokenTextRef.current.toLowerCase().replace(/[^\w\s]/g, '')
      if (spokenLower.length > 5 && cleanLower.length > 5) {
          if (spokenLower.includes(cleanLower) || cleanLower.includes(spokenLower)) {
              console.log('[Jarvis Mic] Suppressed probable TTS bleed:', cleanText)
              setTranscript('')
              finalTranscriptRef.current = ''
              updateState('idle')
              return
          }
      }

      // With Similarity Suppression active, we can allow barge-in during 'speaking' and 'thinking'.
      // The microphone will capture user speech even while TTS is playing.
      
      // Real noise debounce: if the text is just a tiny fragment and we are still in passive/idle state, drop it to save tokens
      const wordCount = cleanText.split(' ').filter(w => w.length > 0).length
      if (wordCount < 2 && (stateRef.current === 'idle' || stateRef.current === 'passive_listening')) {
          console.log('[Jarvis Mic] Ignored ambient noise (too short):', cleanText)
          finalTranscriptRef.current = ''
          setTranscript('')
          return
      }

      console.log('[Jarvis Mic] Finalized Transcript:', cleanText)
      updateState('thinking')
      setTranscript(cleanText)
      finalTranscriptRef.current = ''

      if (socketRef.current?.connected) {
        socketRef.current.emit('jarvis:client_transcript', { text: cleanText })
      }
    }

    recognition.onresult = (event) => {
      if (stateRef.current === 'speaking' || stateRef.current === 'thinking') return

      let interim = ''
      let finalChunk = ''

      for (let i = event.resultIndex; i < event.results.length; ++i) {
        if (event.results[i].isFinal) {
          finalChunk += event.results[i][0].transcript
        } else {
          interim += event.results[i][0].transcript
        }
      }

      if (finalChunk) finalTranscriptRef.current += ' ' + finalChunk
      const fullText = (finalTranscriptRef.current + ' ' + interim).trim()
      setTranscript(fullText)

      // --- Noise Debounce & Passive Escapement ---
      if (stateRef.current === 'idle' || stateRef.current === 'passive_listening') {
        const wordCount = fullText.split(' ').filter(w => w.length > 0).length
        // Require at least 2 words or a confident final chunk to transition out of passive
        if (wordCount >= 2 || event.results[event.resultIndex].isFinal) {
          updateState('listening')
          clearTimeout(passiveTimerRef.current)
        }
      }

      clearTimeout(silenceTimerRef.current)
      if (fullText.length > 0) {
        silenceTimerRef.current = setTimeout(() => commitTranscript(fullText), 1500)
      }
    }

    recognition.onerror = (e) => {
      if (e.error === 'not-allowed') updateState('error')
    }

    recognition.onend = () => {
      console.log('[Jarvis Mic] Instance ended naturally.')
      if (stateRef.current !== 'error') {
        setTimeout(() => {
          try {
            recognition.start()
          } catch (e) {}
        }, 250)
      }
    }

    return () => {
      recognition.stop()
      clearTimeout(silenceTimerRef.current)
      clearTimeout(passiveTimerRef.current)
    }
  }, [updateState])

  // ── 3. STRICT SUPERVISOR LOOP (Single Source of Truth) ──────────────────────
  useEffect(() => {
    const recognition = recognitionRef.current
    if (!recognition || recognitionLockedRef.current) return

    const s = stateRef.current

    if (s === 'error') {
      try {
        recognitionLockedRef.current = true
        recognition.abort()
      } catch (e) {
      } finally {
        setTimeout(() => { recognitionLockedRef.current = false }, 100) // Release lock after brief delay
      }
    } else { // idle, passive_listening, thinking, speaking
      try {
        recognitionLockedRef.current = true
        recognition.start()
      } catch (e) {
        // "Already started" is fine, it means the mic is actively listening
      } finally {
        setTimeout(() => { recognitionLockedRef.current = false }, 100) // Release lock after brief delay
      }
    }

    // Handle passive listening timeout
    if (s === 'passive_listening') {
      clearTimeout(passiveTimerRef.current)
      passiveTimerRef.current = setTimeout(() => {
        if (stateRef.current === 'passive_listening') {
          console.log('[Jarvis FSM] Passive listening timeout, returning to standby.')
          updateState('idle')
        }
      }, 8000)
    }

    // Handle thinking watchdog timeout
    if (s === 'thinking') {
      clearTimeout(watchdogTimerRef.current)
      watchdogTimerRef.current = setTimeout(() => {
        if (stateRef.current === 'thinking') {
          console.error('[Jarvis FSM] Watchdog timeout: backend stalled in thinking state.')
          setResponseText('Error: Request timed out.')
          updateState('error')
          setTimeout(() => updateState('passive_listening'), 3000)
        }
      }, 10000)
    }

  }, [state])

  // ── 4. TTS ENGINE ─────────────────────────────────────────────────────────────
  const speakText = async (text) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return

    window.speechSynthesis.cancel()

    const voices = await new Promise((resolve) => {
      const v = window.speechSynthesis.getVoices()
      if (v.length > 0) return resolve(v)
      const h = () => {
        window.speechSynthesis.removeEventListener('voiceschanged', h)
        resolve(window.speechSynthesis.getVoices())
      }
      window.speechSynthesis.addEventListener('voiceschanged', h)
    })

    const voice = voices.find((v) => v.lang === 'en-GB') || voices[0]

    const utterance = new SpeechSynthesisUtterance(text)
    utterance.voice = voice
    utterance.rate = 1.0

    lastSpokenTextRef.current = text

    // Store in ref to prevent garbage collection dropping the onend event in Chrome
    utteranceRef.current = utterance

    utterance.onend = () => {
      console.log('[Jarvis TTS] Ended.')
      if (stateRef.current === 'speaking') {
        updateState('passive_listening') // Wait for follow-ups!
      }
    }

    utterance.onerror = (e) => {
      if (e.error !== 'interrupted') {
        updateState('passive_listening')
      }
    }

    // Safety fallback: if onend never fires, force transition out of speaking
    const fallbackTimeout = setTimeout(() => {
      if (stateRef.current === 'speaking') {
         console.warn('[Jarvis TTS] Safety timeout triggered. Forcing passive mode.')
         updateState('passive_listening')
      }
    }, text.length * 120 + 2000) // approx time + 2s buffer

    utterance.onstart = () => clearTimeout(fallbackTimeout)

    window.speechSynthesis.speak(utterance)
  }

  return { state, transcript, responseText, isStreaming, emit }
}
