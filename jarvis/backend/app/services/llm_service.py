"""
llm_service.py — LLM wrapper for Jarvis using LangChain + Groq.
Sends a full message list to LLaMA 3.3 70B and returns the AI reply text.
"""

import logging
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
# pyrefly: ignore [missing-import]
from langchain_groq import ChatGroq

from app.config import settings
from app.prompts.system_prompt import get_system_prompt

logger = logging.getLogger(__name__)


def _build_llm() -> ChatGroq:
    """
    Instantiates and returns a ChatGroq client using settings from config.
    Called once at module load — reused for every request (no reconnect cost).
    """
    return ChatGroq(
        api_key=settings.groq_api_key,
        model=settings.groq_model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        max_retries=0, # Disable internal retries to enforce fast fail
    )


# Module-level singleton — created once, shared across all requests
llm: ChatGroq = _build_llm()


def _to_langchain_messages(
    history: list[dict[str, Any]],
    summary: str | None = None,
) -> list[BaseMessage]:
    """
    Converts raw message dicts from Supabase into LangChain message objects.
    Prepends the Jarvis system prompt (with optional summary) at position 0.

    Args:
        history: List of {"role": "user"|"assistant", "content": "..."} dicts.
        summary: Optional past-conversation summary from the summaries table.

    Returns:
        List of LangChain BaseMessage objects ready for the LLM.
    """
    messages: list[BaseMessage] = [
        SystemMessage(content=get_system_prompt(summary))
    ]

    for msg in history:
        role: str = msg.get("role", "user")
        content: str = msg.get("content", "")

        if role == "user":
            messages.append(HumanMessage(content=content))
        elif role == "assistant":
            messages.append(AIMessage(content=content))
        else:
            logger.warning("Unknown message role '%s' — skipping.", role)

    return messages


async def get_ai_reply(
    user_message: str,
    history: list[dict[str, Any]],
    summary: str | None = None,
) -> str:
    """
    Sends the full conversation to Groq LLaMA 3.3 and returns the AI reply.

    Args:
        user_message: The latest message from the user (not yet in history).
        history:      Previous messages loaded from Supabase.
        summary:      Optional rolling summary of older compressed messages.

    Returns:
        The assistant's reply as a plain string.

    Raises:
        RuntimeError: If the LLM call fails after exhausting retries.
    """
    try:
        # Build message list: [SystemMsg, ...history..., latest HumanMsg]
        messages = _to_langchain_messages(history, summary)
        messages.append(HumanMessage(content=user_message))

        logger.debug(
            "Sending %d messages to %s (summary=%s)",
            len(messages),
            settings.groq_model,
            "yes" if summary else "no",
        )

        response: AIMessage = await llm.ainvoke(messages)
        reply: str = response.content.strip()

        logger.debug("Groq reply (%d chars): %s", len(reply), reply[:80])
        return reply

    except Exception as exc:
        logger.exception("LLM call failed: %s", exc)
        raise RuntimeError(f"Failed to get AI reply: {exc}") from exc
