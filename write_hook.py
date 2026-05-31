content = """import { useEffect, useRef, useState, useCallback } from 'react'

export function useJarvisState() {
  const [state, setState]               = useState('idle')
  const [transcript, setTranscript]     = useState('')
  const [responseText, setResponseText] = useState('')
  const [isStreaming, setIsStreaming]   = useState(false)

  const socketRef                       = useRef(null)
  const recognitionRef                  = useRef(null)
  const silenceTimerRef                 = useRef(null)
  const passiveTimerRef                 = useRef(null)
  const finalTranscriptRef              = useRef('')
  const utteranceRef                    = useRef(null) // Prevents TTS garbage collection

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

      socket.on('jarvis:response_chunk', (data) => {
        setIsStreaming(true)
        setResponseText((prev) => prev + (data?.text ?? ''))
      })

      socket.on('jarvis:response_end', () => setIsStreaming(false))
      socket.on('jarvis:response_clear', () => {
        setResponseText('')
        setIsStreaming(false)
      })

      socket.on('jarvis:tts', (data) => {
        if (data?.text) {
          updateState('speaking')
          speakText(data.text)
        }
      })
    })

    return () => socketRef.current?.disconnect()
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
        updateState('idle')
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

      if ((stateRef.current === 'idle' || stateRef.current === 'passive_listening') && fullText.length > 0) {
        updateState('listening')
        clearTimeout(passiveTimerRef.current)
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
      // Do NOT forcefully restart here. Let the supervisor loop handle it!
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
    if (!recognition) return

    const s = stateRef.current

    if (s === 'thinking' || s === 'speaking' || s === 'error') {
      try {
        recognition.abort()
      } catch (e) {}
    } else if (s === 'idle' || s === 'passive_listening') {
      try {
        recognition.start()
      } catch (e) {
        // "Already started" is fine, it means the mic is actively listening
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
"""

with open("jarvis/frontend/hooks/useJarvisState.js", "w", encoding="utf-8") as f:
    f.write(content)
