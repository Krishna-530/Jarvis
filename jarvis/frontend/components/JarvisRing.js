/**
 * JarvisRing.js — SVG + Framer Motion mechanical ring.
 * Accepts state: 'idle' | 'listening' | 'thinking' | 'speaking' | 'error'
 *
 * SVG layer stack (outermost → innermost):
 *   L1  Gear ring          — tight dash segments, slow CW rotation
 *   L2  Measurement ring   — wide dash segments, slower CCW rotation
 *   L3  Solid thin ring    — static reference circle
 *   L4  Main glow ring     — state-colored, thick, glowing, pulsing
 *   L5  Inner dash ring    — fine dashes, rotates independently
 *   L6  Core fill          — dark disc
 *       Center text        — "JARVIS" + state label
 */

import { motion, AnimatePresence } from 'framer-motion'

// ── State configuration ──────────────────────────────────────────────────────
const STATE = {
  idle: {
    color:       '#1a6fff',
    label:       'STANDBY',
    outerSpeed:  18,    // seconds per revolution
    midSpeed:    28,    // counter-rotation (CCW)
    innerSpeed:  14,
    glow:        8,
    opacity:     0.65,
    pulseAnim:   { opacity: [0.65, 0.9, 0.65] },
    pulseTrans:  { duration: 3.5, repeat: Infinity, ease: 'easeInOut' },
    shake:       false,
  },
  listening: {
    color:       '#00e5ff',
    label:       'LISTENING',
    outerSpeed:  1.4,
    midSpeed:    1.0,
    innerSpeed:  0.9,
    glow:        22,
    opacity:     1,
    pulseAnim:   { opacity: [0.8, 1, 0.8], scale: [0.98, 1.02, 0.98] },
    pulseTrans:  { duration: 0.7, repeat: Infinity, ease: 'easeInOut' },
    shake:       false,
  },
  thinking: {
    color:       '#ff6600',
    label:       'PROCESSING',
    outerSpeed:  2.8,
    midSpeed:    2.0,
    innerSpeed:  2.2,
    glow:        16,
    opacity:     0.95,
    pulseAnim:   { opacity: [1, 0.25, 0.85, 0.15, 1], scale: [1, 0.97, 1.03, 0.98, 1] },
    pulseTrans:  { duration: 0.45, repeat: Infinity, ease: 'linear',
                   times: [0, 0.2, 0.5, 0.75, 1] },
    shake:       false,
  },
  speaking: {
    color:       '#00ff88',
    label:       'SPEAKING',
    outerSpeed:  5,
    midSpeed:    7,
    innerSpeed:  3.5,
    glow:        14,
    shake:       false,
  },
  passive_listening: {
    color:       '#aa00ff',
    label:       'AWAITING INPUT',
    outerSpeed:  5,
    midSpeed:    4,
    innerSpeed:  3,
    glow:        12,
    opacity:     0.8,
    pulseAnim:   { opacity: [0.7, 0.9, 0.7], scale: [0.99, 1.01, 0.99] },
    pulseTrans:  { duration: 2.0, repeat: Infinity, ease: 'easeInOut' },
    shake:       false,
  },
  error: {
    label:       'ERROR',
    outerSpeed:  0,
    midSpeed:    0,
    innerSpeed:  0,
    glow:        26,
    opacity:     1,
    pulseAnim:   { opacity: [1, 0.3, 1] },
    pulseTrans:  { duration: 0.3, repeat: Infinity, ease: 'linear' },
    shake:       true,
  },
}

// Shared ease for all ring rotations
const LINEAR = { ease: 'linear', repeat: Infinity }

export default function JarvisRing({ state = 'idle', size = 280 }) {
  const cfg = STATE[state] ?? STATE.idle
  const {
    color, label, outerSpeed, midSpeed, innerSpeed,
    glow, opacity, pulseAnim, pulseTrans, shake,
  } = cfg

  // SVG filter id is unique per state so React swaps it immediately
  const filterId = `jarvis-glow-${state}`

  // Error shake animation applied to root wrapper
  const shakeVariants = {
    shake: {
      x: [-12, 12, -9, 9, -6, 6, -3, 3, 0],
      transition: { duration: 0.65, repeat: Infinity, repeatDelay: 1.2 },
    },
    still: { x: 0 },
  }

  return (
    <motion.div
      variants={shakeVariants}
      animate={shake ? 'shake' : 'still'}
      style={{ width: size, height: size, position: 'relative' }}
    >
      <svg
        width={size}
        height={size}
        viewBox="-140 -140 280 280"
        style={{ overflow: 'visible' }}
        aria-label={`Jarvis ring — ${label}`}
      >
        {/* ── SVG filter for glow effect ─────────────────────────── */}
        <defs>
          <filter id={filterId} x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur in="SourceGraphic" stdDeviation={glow * 0.8} result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* ── L1: Outer gear ring (CW) ───────────────────────────── */}
        <motion.g
          key={`gear-${state}`}
          style={{ transformOrigin: '50% 50%' }}
          animate={outerSpeed > 0 ? { rotate: 360 } : { rotate: 0 }}
          transition={outerSpeed > 0
            ? { ...LINEAR, duration: outerSpeed }
            : { duration: 0.4 }
          }
        >
          {/* Outer rim */}
          <circle cx={0} cy={0} r={128}
            fill="none" stroke={color} strokeWidth="2"
            strokeDasharray="3.5 3" opacity={opacity * 0.55}
          />
          {/* Cardinal markers — small rectangles at 0/90/180/270° */}
          {[0, 90, 180, 270].map((deg) => (
            <rect
              key={deg}
              x={-1.5} y={-136}
              width={3} height={10}
              fill={color} opacity={opacity * 0.8}
              transform={`rotate(${deg})`}
            />
          ))}
        </motion.g>

        {/* ── L2: Measurement ring (CCW) ────────────────────────── */}
        <motion.g
          key={`mid-${state}`}
          style={{ transformOrigin: '50% 50%' }}
          animate={midSpeed > 0 ? { rotate: -360 } : { rotate: 0 }}
          transition={midSpeed > 0
            ? { ...LINEAR, duration: midSpeed }
            : { duration: 0.4 }
          }
        >
          <circle cx={0} cy={0} r={112}
            fill="none" stroke={color} strokeWidth="1"
            strokeDasharray="22 9" opacity={opacity * 0.38}
          />
          {/* Diagonal tick marks at 45° intervals */}
          {[45, 135, 225, 315].map((deg) => (
            <rect
              key={deg}
              x={-1} y={-118}
              width={2} height={7}
              fill={color} opacity={opacity * 0.55}
              transform={`rotate(${deg})`}
            />
          ))}
        </motion.g>

        {/* ── L3: Static solid reference ring ───────────────────── */}
        <circle cx={0} cy={0} r={100}
          fill="none" stroke={color} strokeWidth="0.7"
          opacity={opacity * 0.45}
        />

        {/* ── L4: Main glow ring (breathes/pulses) ──────────────── */}
        <motion.g
          style={{ transformOrigin: '50% 50%' }}
          animate={pulseAnim}
          transition={pulseTrans}
        >
          <circle cx={0} cy={0} r={80}
            fill="none" stroke={color} strokeWidth="3.5"
            filter={`url(#${filterId})`}
            opacity={opacity}
          />
        </motion.g>

        {/* ── L5: Inner decorative ring (CW, independent speed) ─── */}
        <motion.g
          key={`inner-${state}`}
          style={{ transformOrigin: '50% 50%' }}
          animate={innerSpeed > 0 ? { rotate: 360 } : { rotate: 0 }}
          transition={innerSpeed > 0
            ? { ...LINEAR, duration: innerSpeed }
            : { duration: 0.4 }
          }
        >
          <circle cx={0} cy={0} r={64}
            fill="none" stroke={color} strokeWidth="1"
            strokeDasharray="7 11" opacity={opacity * 0.5}
          />
        </motion.g>

        {/* ── L6: Core dark disc ───────────────────────────────── */}
        <circle cx={0} cy={0} r={52}
          fill="#040608"
          stroke={color} strokeWidth="0.8"
          opacity={opacity * 0.9}
        />

        {/* ── Center: JARVIS wordmark ───────────────────────────── */}
        <text
          x={0} y={-7}
          textAnchor="middle"
          dominantBaseline="middle"
          fontFamily="'Share Tech Mono', 'Courier New', monospace"
          fontSize="17"
          letterSpacing="7"
          fill={color}
          style={{ filter: `drop-shadow(0 0 8px ${color})` }}
        >
          JARVIS
        </text>

        {/* ── Center: State label ───────────────────────────────── */}
        <text
          x={0} y={13}
          textAnchor="middle"
          dominantBaseline="middle"
          fontFamily="'Share Tech Mono', 'Courier New', monospace"
          fontSize="7"
          letterSpacing="3.5"
          fill={color}
          opacity={0.65}
        >
          {label}
        </text>

        {/* ── Hairline cross inside core (HUD detail) ─────────── */}
        <line x1={-18} y1={0} x2={18} y2={0}
          stroke={color} strokeWidth="0.5" opacity={opacity * 0.3}
        />
        <line x1={0} y1={-18} x2={0} y2={18}
          stroke={color} strokeWidth="0.5" opacity={opacity * 0.3}
        />
      </svg>
    </motion.div>
  )
}
