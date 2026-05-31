/**
 * pages/index.js — Jarvis main dashboard.
 *
 * Layout (single non-scrolling viewport):
 *   ┌──────────────────────────┐  10vh  empty header zone
 *   │                          │
 *   │   ● JarvisRing           │  50vh  ring centered
 *   │                          │
 *   │   SpeechConfirm          │  40vh  transcript + response
 *   │   ResponseDisplay        │
 *   └──────────────────────────┘
 *
 * Behind the ring: ambient radial glow that morphs color with state.
 */

import dynamic from 'next/dynamic'
import Head from 'next/head'
import { useState, useEffect } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

import { useJarvisState } from '@/hooks/useJarvisState'
import SpeechConfirm  from '@/components/SpeechConfirm'
import ResponseDisplay from '@/components/ResponseDisplay'

// Ring uses browser APIs — load only on client
const JarvisRing = dynamic(() => import('@/components/JarvisRing'), { ssr: false })

// Ambient glow color per state
const GLOW_COLORS = {
  idle:      'rgba(26,  111, 255, 0.12)',
  listening: 'rgba(0,   229, 255, 0.18)',
  thinking:  'rgba(255, 102,   0, 0.15)',
  speaking:  'rgba(0,   255, 136, 0.14)',
  error:     'rgba(255,  34,  68, 0.20)',
}

// Ring size: responsive via clamp equivalent
function useRingSize() {
  const [size, setSize] = useState(280)
  useEffect(() => {
    const compute = () => {
      const vmin = Math.min(window.innerWidth, window.innerHeight)
      setSize(Math.min(280, Math.max(180, vmin * 0.44)))
    }
    compute()
    window.addEventListener('resize', compute)
    return () => window.removeEventListener('resize', compute)
  }, [])
  return size
}

export default function Home() {
  const { state, transcript, responseText, isStreaming } = useJarvisState()
  const ringSize = useRingSize()

  const glowColor = GLOW_COLORS[state] ?? GLOW_COLORS.idle

  return (
    <>
      <Head>
        <title>JARVIS — Interface</title>
        <meta name="description" content="Jarvis AI Voice Interface" />
      </Head>

      {/* ── Root container ──────────────────────────────────────────── */}
      <div
        style={{
          width: '100vw',
          height: '100vh',
          background: '#000000',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          overflow: 'hidden',
          position: 'relative',
        }}
      >

        {/* ── Step 7: Ambient radial glow (behind ring) ──────────────── */}
        <motion.div
          animate={{ background: `radial-gradient(circle at center, ${glowColor} 0%, transparent 68%)` }}
          transition={{ duration: 1.2, ease: 'easeInOut' }}
          style={{
            position: 'absolute',
            top: '10%',
            left: '50%',
            transform: 'translateX(-50%)',
            width: '120vmin',
            height: '120vmin',
            pointerEvents: 'none',
            zIndex: 0,
          }}
        />

        {/* ── Top spacer: 10vh ─────────────────────────────────────── */}
        <div style={{ height: '10vh', flexShrink: 0 }} />

        {/* ── Middle zone: ring 50vh ───────────────────────────────── */}
        <div
          style={{
            height: '50vh',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            position: 'relative',
            zIndex: 1,
            flexShrink: 0,
          }}
        >
          <JarvisRing state={state} size={ringSize} />
        </div>

        {/* ── Bottom zone: transcript + response 40vh ──────────────── */}
        <div
          style={{
            height: '40vh',
            width: '100%',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'flex-start',
            paddingTop: '1.5rem',
            gap: '1rem',
            position: 'relative',
            zIndex: 1,
            flexShrink: 0,
          }}
        >
          {/* Thin horizontal separator line */}
          <motion.div
            animate={{ borderColor: GLOW_COLORS[state]?.replace('0.', '0.6') ?? 'rgba(26,111,255,0.6)' }}
            transition={{ duration: 1 }}
            style={{
              width: 'min(320px, 60vw)',
              height: 0,
              borderTop: '1px solid',
              borderColor: 'rgba(26,111,255,0.4)',
              marginBottom: '0.5rem',
            }}
          />

          <SpeechConfirm transcript={transcript} state={state} />
          <ResponseDisplay
            responseText={responseText}
            isStreaming={isStreaming}
            state={state}
          />

          {/* Corner decorations — bottom left & right */}
          <CornerHUD state={state} />
        </div>

      </div>
    </>
  )
}

// ── Corner HUD decoration ─────────────────────────────────────────────────────
function CornerHUD({ state }) {
  const [timeStr, setTimeStr] = useState('')

  useEffect(() => {
    // Update time immediately on mount
    const updateTime = () => {
      const now = new Date()
      setTimeStr(now.toLocaleTimeString('en-US', { hour12: false }))
    }
    updateTime()
    // Update time every second
    const interval = setInterval(updateTime, 1000)
    return () => clearInterval(interval)
  }, [])

  const color = {
    idle:      '#1a6fff',
    listening: '#00e5ff',
    thinking:  '#ff6600',
    speaking:  '#00ff88',
    error:     '#ff2244',
  }[state] ?? '#1a6fff'

  const commonStyle = {
    position: 'fixed',
    fontFamily: "'Share Tech Mono', 'Courier New', monospace",
    fontSize: '0.58rem',
    letterSpacing: '0.12em',
    color: color,
    opacity: 0.45,
    transition: 'color 0.8s ease',
    lineHeight: 1.6,
  }

  return (
    <>
      {/* Bottom-left */}
      <div style={{ ...commonStyle, bottom: 16, left: 16 }}>
        <div>SYS &rsaquo; ONLINE</div>
        <div>NET &rsaquo; {state.toUpperCase()}</div>
      </div>
      {/* Bottom-right */}
      <div style={{ ...commonStyle, bottom: 16, right: 16, textAlign: 'right' }}>
        <div>JARVIS v4.0</div>
        <div>{timeStr || '...'}</div>
      </div>
    </>
  )
}
