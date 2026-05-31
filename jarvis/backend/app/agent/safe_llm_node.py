"""
safe_llm_node.py — Production-grade LLM invocation wrapper for the Jarvis agent.

Provides:
- Service-specific circuit breaker (LLM breaker only — tool breakers are separate)
- Structured error classification (no generic fallbacks)
- Timeout isolation (15s hard cap via asyncio.wait_for)
- Exponential backoff with retry ceiling
- Corrective prompt injection on tool_use_failed errors
- Recursion guard via MAX_TOOL_CALLS in safe_should_continue
- Top-K memory injection into the system prompt
"""

import asyncio
import logging
import time
import uuid
from typing import Literal

from langchain_core.messages import AIMessage, BaseMessage, SystemMessage

from app.agent.agent_state import AgentState
from app.agent.circuit_breaker import breakers
from app.agent.error_types import classify_error, get_user_message, ErrorCategory
from app.prompts.agent_prompt import AGENT_SYSTEM_PROMPT
from app.services.llm_service import llm
from app.tools.tool_registry import JARVIS_TOOLS

logger = logging.getLogger(__name__)

LLM_TIMEOUT = 15.0
MAX_RETRIES = 2
MAX_TOOL_CALLS = 2

bound_llm = llm.bind_tools(JARVIS_TOOLS)


# ── Core LLM invocation with full resilience ──────────────────────────────────

async def safe_invoke_llm(messages: list[BaseMessage], request_id: str = "") -> AIMessage:
    """
    Wraps the LLM invocation with:
    1. Service-specific circuit breaker (LLM only)
    2. Timeout isolation
    3. Exponential backoff + corrective prompt injection
    4. Structured error classification on failure
    """
    llm_breaker = breakers.get("llm")

    # ── 1. Circuit breaker gate ────────────────────────────────────────────────
    if not llm_breaker.can_execute():
        logger.warning("[%s] LLM circuit OPEN. Returning structured fallback.", request_id)
        msg = get_user_message(ErrorCategory.CIRCUIT_OPEN)
        return AIMessage(content=msg)

    attempt = 0
    current_messages = list(messages)

    while attempt <= MAX_RETRIES:
        try:
            start_time = time.time()
            logger.info("[%s] LLM_ATTEMPT attempt=%d", request_id, attempt + 1)

            # ── 2. Timeout isolation ───────────────────────────────────────────
            try:
                response = await asyncio.wait_for(
                    bound_llm.ainvoke(current_messages), timeout=LLM_TIMEOUT
                )
            except asyncio.TimeoutError:
                raise RuntimeError(f"LLM request timed out after {LLM_TIMEOUT}s")

            latency_ms = (time.time() - start_time) * 1000

            if hasattr(response, "tool_calls") and response.tool_calls:
                logger.info("[%s] LLM_SUCCESS latency=%.0fms tools=%s",
                            request_id, latency_ms,
                            [tc["name"] for tc in response.tool_calls])

            llm_breaker.record_success()
            return response

        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            error_str = str(e)
            category = classify_error(error_str)

            logger.error("[%s] LLM_FAILURE attempt=%d category=%s latency=%.0fms error=%s",
                         request_id, attempt + 1, category.value, latency_ms, error_str[:200])

            llm_breaker.record_failure()

            # ── 3. Corrective retry for malformed tool calls ───────────────────
            if category in (ErrorCategory.TOOL_VALIDATION, ErrorCategory.LLM_MALFORMED):
                if attempt < MAX_RETRIES:
                    logger.info("[%s] Injecting corrective prompt for retry.", request_id)
                    current_messages.append(SystemMessage(content=(
                        "System Error: Your previous tool call failed because it did not "
                        "follow the exact required schema. Return ONLY valid structured "
                        "JSON tool calls. Do not generate XML tags. Do not explain."
                    )))
                    backoff = 1 * (2 ** attempt)
                    await asyncio.sleep(backoff)
                    attempt += 1
                    continue

            # ── 4. Rate limit — don't retry, just return immediately ───────────
            if category == ErrorCategory.RATE_LIMIT:
                msg = get_user_message(ErrorCategory.RATE_LIMIT)
                return AIMessage(content=msg)

            # ── 5. Everything else — fail fast ─────────────────────────────────
            break

        attempt += 1

    # ── Final fallback with structured error message ───────────────────────────
    msg = get_user_message(classify_error(error_str if 'error_str' in dir() else "unknown"))
    return AIMessage(content=msg)


# ── Agent node ─────────────────────────────────────────────────────────────────

async def safe_agent_node(state: AgentState) -> dict:
    """
    The main reasoning node. Injects persistent memory context into the
    system prompt before calling the LLM.
    """
    request_id = str(uuid.uuid4())[:8]
    messages = state.get("messages", [])

    if not messages or not isinstance(messages[0], SystemMessage):
        # ── Memory retrieval (Top-K, fault-tolerant) ───────────────────────────
        memory_context = "No facts known yet."
        try:
            from app.services.sqlite_memory import get_all_facts
            user_id = state.get("user_id", "default_user")
            facts = get_all_facts(user_id)
            top_facts = facts[:5]
            if top_facts:
                memory_context = "\n".join([f"- {f}" for f in top_facts])
        except Exception as e:
            logger.warning("[%s] Memory retrieval failed (non-fatal): %s", request_id, e)

        dynamic_prompt = (
            AGENT_SYSTEM_PROMPT
            + f"\n\n==================================================\n"
            f"PERMANENT MEMORY (Do not forget these):\n{memory_context}\n"
            f"==================================================\n"
        )

        messages = [SystemMessage(content=dynamic_prompt)] + messages

    response: AIMessage = await safe_invoke_llm(messages, request_id=request_id)

    current_tools: list[str] = state.get("tools_used", [])
    if hasattr(response, "tool_calls") and response.tool_calls:
        new_tools = [tc["name"] for tc in response.tool_calls]
        current_tools.extend(new_tools)

    return {
        "messages": [response],
        "tools_used": current_tools,
    }


# ── Conditional edge with recursion guard ──────────────────────────────────────

def safe_should_continue(state: AgentState) -> Literal["tools", "__end__"]:
    messages: list[BaseMessage] = state.get("messages", [])
    last_message = messages[-1]

    tools_used = state.get("tools_used", [])

    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        if len(tools_used) >= MAX_TOOL_CALLS:
            logger.warning("[Observability] MAX_TOOL_CALLS (%d) reached. Forcing __end__.", MAX_TOOL_CALLS)
            return "__end__"
        return "tools"

    return "__end__"
