/**
 * ResponseDisplay.js — Streams Jarvis responses word-by-word.
 * Shows a blinking cursor while streaming, max 3 visible lines,
 * older content fades upward as new content arrives.
 */

import { useEffect, useRef } from 'react'
import { motion, AnimatePresence } from 'framer-motion'

export default function ResponseDisplay({ responseText, isStreaming, state }) {
  const containerRef = useRef(null)

  // Auto-scroll to bottom as text streams in
  useEffect(() => {
    if (containerRef.current) {
      containerRef.current.scrollTop = containerRef.current.scrollHeight
    }
  }, [responseText])

  const hasContent = responseText && responseText.trim().length > 0

  const lineHeight   = '1.6rem'  // ~1 line
  const maxLines     = 3
  const containerH   = `calc(${maxLines} * ${lineHeight})`

  return (
    <div
      style={{
        width: 'min(680px, 90vw)',
        minHeight: containerH,
        maxHeight: containerH,
        overflow: 'hidden',
        position: 'relative',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-end',
      }}
    >
      {/* Fade-out mask at the top so overflowing text disappears upward */}
      <div style={{
        position: 'absolute', top: 0, left: 0, right: 0, height: '40%',
        background: 'linear-gradient(to bottom, #000000, transparent)',
        zIndex: 2, pointerEvents: 'none',
      }} />

      <AnimatePresence mode="wait">
        {hasContent && (
          <motion.div
            key="response"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.3 }}
            ref={containerRef}
            style={{
              overflowY: 'auto',
              maxHeight: containerH,
              scrollbarWidth: 'none',
              fontFamily: "'Share Tech Mono', 'Courier New', monospace",
              fontSize: 'clamp(0.7rem, 2vw, 0.88rem)',
              color: '#ffffff',
              lineHeight,
              letterSpacing: '0.04em',
              textAlign: 'center',
              wordBreak: 'break-word',
              whiteSpace: 'pre-wrap',
              paddingTop: '0.5rem',
            }}
          >
            {responseText}
            {isStreaming && <span className="cursor-blink" aria-hidden="true" />}
          </motion.div>
        )}
      </AnimatePresence>

      {/* Prompt line shown when idle and no response yet */}
      {!hasContent && !isStreaming && (
        <motion.p
          initial={{ opacity: 0 }}
          animate={{ opacity: [0.2, 0.5, 0.2] }}
          transition={{ duration: 3, repeat: Infinity, ease: 'easeInOut' }}
          style={{
            fontFamily: "'Share Tech Mono', 'Courier New', monospace",
            fontSize: '0.68rem',
            color: '#1a6fff',
            letterSpacing: '0.18em',
            textAlign: 'center',
          }}
        >
          AWAITING INPUT
        </motion.p>
      )}
    </div>
  )
}
