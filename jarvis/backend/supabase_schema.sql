-- ============================================================
-- Jarvis Phase 1 + Phase 2 — Supabase Schema
-- Run this once in your Supabase SQL Editor to initialize DB.
-- Phase 1: messages, summaries
-- Phase 2: tool_logs
-- ============================================================

-- ── Table: messages ─────────────────────────────────────────
-- Stores every user and assistant message in chronological order.
CREATE TABLE IF NOT EXISTS messages (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     TEXT        NOT NULL DEFAULT 'default_user',
    role        TEXT        NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast history retrieval per user, ordered by time
CREATE INDEX IF NOT EXISTS idx_messages_user_created
    ON messages (user_id, created_at ASC);

-- ── Table: summaries ────────────────────────────────────────
-- Stores rolling conversation summaries generated every 10 messages.
CREATE TABLE IF NOT EXISTS summaries (
    id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id       TEXT        NOT NULL DEFAULT 'default_user',
    summary       TEXT        NOT NULL,
    message_count INT         NOT NULL DEFAULT 0,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast latest-summary lookup per user
CREATE INDEX IF NOT EXISTS idx_summaries_user_created
    ON summaries (user_id, created_at DESC);

-- ── Table: tool_logs ────────────────────────────────────────
-- Phase 2: Records every tool call made by the LangGraph agent.
-- Used in Phase 4 dashboard for "Tool Activity Log" panel.
CREATE TABLE IF NOT EXISTS tool_logs (
    id          UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     TEXT        NOT NULL DEFAULT 'default_user',
    tool_name   TEXT        NOT NULL,
    -- JSONB stores tool inputs schema-free (city, query, symbol, etc.)
    tool_input  JSONB       NOT NULL DEFAULT '{}',
    tool_output TEXT        NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for fast per-user tool activity queries (Phase 4 dashboard)
CREATE INDEX IF NOT EXISTS idx_tool_logs_user_created
    ON tool_logs (user_id, created_at DESC);

-- Index for filtering by tool name (e.g. "show all weather calls")
CREATE INDEX IF NOT EXISTS idx_tool_logs_tool_name
    ON tool_logs (tool_name);
