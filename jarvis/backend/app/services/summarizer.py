"""
summarizer.py — Conversation summarization service for Jarvis.
Triggers after every N messages, compresses history, and stores the summary.
"""

import logging
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
# pyrefly: ignore [missing-import]
from langchain_groq import ChatGroq

from app.config import settings
from app.services.memory_service import (
    get_message_count,
    load_history,
    load_latest_summary,
    save_summary,
)

logger = logging.getLogger(__name__)

# ── Summarizer LLM (separate instance — lower temp for factual compression) ───
_summarizer_llm: ChatGroq = ChatGroq(
    api_key=settings.groq_api_key,
    model=settings.groq_model,
    temperature=0.7,       # Lower temperature → more factual, less creative
    max_tokens=300,        # Summaries should be tight — no bloat
)

_SUMMARIZER_SYSTEM = (
    "You are a conversation compressor. "
    "Given a chat history, produce a dense, factual summary in 3-5 sentences. "
    "Preserve: key facts, user preferences, open questions, decisions made. "
    "Omit: greetings, filler, repetition. "
    "Write in third-person (e.g. 'The user asked...', 'Jarvis explained...')."
)


def _format_history_for_summarization(history: list[dict[str, Any]]) -> str:
    """
    Converts a list of message dicts into a plain-text transcript.
    Used as the input body sent to the summarizer LLM.

    Args:
        history: List of {"role": ..., "content": ...} dicts.

    Returns:
        Formatted multi-line string transcript.
    """
    lines: list[str] = []
    for msg in history:
        role = msg.get("role", "unknown").capitalize()
        content = msg.get("content", "").strip()
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


async def _generate_summary(history: list[dict[str, Any]]) -> str:
    """
    Calls the LLM to produce a compressed summary of the given history.

    Args:
        history: Full message list to compress.

    Returns:
        Summary text string from the LLM.

    Raises:
        RuntimeError: If the LLM call fails.
    """
    transcript = _format_history_for_summarization(history)
    messages = [
        SystemMessage(content=_SUMMARIZER_SYSTEM),
        HumanMessage(content=f"Summarise this conversation:\n\n{transcript}"),
    ]

    response = await _summarizer_llm.ainvoke(messages)
    return response.content.strip()


async def maybe_summarize(user_id: str) -> None:
    """
    Checks whether a new summary should be generated and, if so, generates
    and stores it. Called after every successful chat exchange.

    Trigger condition: total message count is a non-zero multiple of
    `settings.summary_threshold` (default: 10).

    Args:
        user_id: The identifier for the current user.
    """
    try:
        count = await get_message_count(user_id)

        # Only summarise at exact multiples of the threshold (10, 20, 30 ...)
        if count == 0 or count % settings.summary_threshold != 0:
            return

        logger.info(
            "Summary threshold hit for user '%s' at %d messages. Summarising...",
            user_id,
            count,
        )

        history = await load_history(user_id)
        if not history:
            logger.warning("No history found for summarization — skipping.")
            return

        # Optionally prepend the previous summary so rolling context is preserved
        previous_summary = await load_latest_summary(user_id)
        if previous_summary:
            history = [
                {"role": "system", "content": f"[Previous summary]: {previous_summary}"}
            ] + history

        summary_text = await _generate_summary(history)
        await save_summary(user_id, summary_text, count)

        logger.info(
            "Summary saved for user '%s': %s...", user_id, summary_text[:60]
        )

    except Exception as exc:
        # Summarization failure must NEVER crash the chat endpoint
        logger.exception(
            "Summarization failed for user '%s' — continuing without: %s",
            user_id,
            exc,
        )
