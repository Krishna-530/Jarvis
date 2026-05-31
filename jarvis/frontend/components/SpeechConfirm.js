/**
 * SpeechConfirm.js — Shows what Jarvis heard, fades out after 5 seconds.
 * Sits directly below the ring.
 */

import { useEffect, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

export default function SpeechConfirm({ transcript, state }) {
  const [visible, setVisible] = useState(false)
  const [displayed, setDisplayed] = useState('')

  useEffect(() => {
    if (!transcript) return

    setDisplayed(transcript)
    setVisible(true)

    // Auto-hide after 5 seconds
    const timer = setTimeout(() => setVisible(false), 5000)
    return () => clearTimeout(timer)
  }, [transcript])

  // Color follows ring state
  const color = {
    idle:      '#1a6fff',
    listening: '#00e5ff',
    thinking:  '#ff6600',
    speaking:  '#00ff88',
    error:     '#ff2244',
  }[state] ?? '#00e5ff'

  return (
    <div style={{ height: '2.8rem', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <AnimatePresence mode="wait">
        {visible && (
          <motion.p
            key={displayed}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.35, ease: 'easeOut' }}
            style={{
              fontFamily: "'Share Tech Mono', 'Courier New', monospace",
              fontSize: 'clamp(0.65rem, 1.8vw, 0.78rem)',
              color: color,
              letterSpacing: '0.08em',
              textAlign: 'center',
              filter: `drop-shadow(0 0 6px ${color})`,
              maxWidth: '80vw',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            <span style={{ opacity: 0.55 }}>YOU SAID &rsaquo;&rsaquo;</span>
            &nbsp;&ldquo;{displayed}&rdquo;
          </motion.p>
        )}
      </AnimatePresence>
    </div>
  )
}
