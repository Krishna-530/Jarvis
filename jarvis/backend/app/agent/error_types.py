"""
error_types.py — Structured error taxonomy for Jarvis.

Every error the system can produce is classified into a category with
a user-friendly message template. No more generic "I encountered a
technical issue" responses.
"""

from enum import Enum


class ErrorCategory(str, Enum):
    RATE_LIMIT       = "RATE_LIMIT_ERROR"
    TOOL_VALIDATION  = "TOOL_VALIDATION_ERROR"
    NETWORK          = "NETWORK_ERROR"
    TIMEOUT          = "TIMEOUT_ERROR"
    SPEECH           = "SPEECH_RECOGNITION_ERROR"
    TOOL_EXECUTION   = "TOOL_EXECUTION_ERROR"
    MEMORY           = "MEMORY_ERROR"
    CIRCUIT_OPEN     = "CIRCUIT_BREAKER_OPEN"
    LLM_MALFORMED    = "LLM_MALFORMED_OUTPUT"
    UNKNOWN          = "UNKNOWN_ERROR"


# User-facing natural language messages per category
USER_MESSAGES: dict[ErrorCategory, str] = {
    ErrorCategory.RATE_LIMIT: (
        "I'm temporarily hitting API usage limits. "
        "Please wait a couple of minutes before requesting heavy searches again."
    ),
    ErrorCategory.TOOL_VALIDATION: (
        "I generated an invalid tool request internally and safely recovered. "
        "Could you rephrase your question?"
    ),
    ErrorCategory.NETWORK: (
        "I'm having trouble reaching external services right now. "
        "Please check your internet connection or try again shortly."
    ),
    ErrorCategory.TIMEOUT: (
        "The external service took too long to respond. "
        "Please try again in a moment."
    ),
    ErrorCategory.SPEECH: (
        "I couldn't clearly understand the speech input. "
        "Could you repeat that?"
    ),
    ErrorCategory.TOOL_EXECUTION: (
        "The requested external tool failed while processing data. "
        "I'll try a different approach if possible."
    ),
    ErrorCategory.MEMORY: (
        "I had trouble accessing stored memory context, "
        "but I can still help you with your current question."
    ),
    ErrorCategory.CIRCUIT_OPEN: (
        "Some services are temporarily paused to prevent system instability. "
        "They'll recover automatically in a minute or two."
    ),
    ErrorCategory.LLM_MALFORMED: (
        "I had an internal formatting issue but recovered safely. "
        "Let me try answering that again."
    ),
    ErrorCategory.UNKNOWN: (
        "I ran into an unexpected issue. Please try again."
    ),
}


def classify_error(error_str: str) -> ErrorCategory:
    """
    Classifies a raw exception string into a structured ErrorCategory.
    Uses keyword matching — fast, deterministic, no LLM needed.
    """
    e = error_str.lower()

    if "rate_limit" in e or "429" in e or "too many requests" in e or "tpd" in e:
        return ErrorCategory.RATE_LIMIT

    if "tool_use_failed" in e or "tool_validation" in e:
        return ErrorCategory.TOOL_VALIDATION

    if "400" in e and ("tool" in e or "schema" in e or "failed_generation" in e):
        return ErrorCategory.LLM_MALFORMED

    if "timed out" in e or "timeout" in e:
        return ErrorCategory.TIMEOUT

    if "network" in e or "connection" in e or "dns" in e or "unreachable" in e:
        return ErrorCategory.NETWORK

    if "circuit" in e or "breaker" in e:
        return ErrorCategory.CIRCUIT_OPEN

    if "memory" in e or "sqlite" in e or "supabase" in e:
        return ErrorCategory.MEMORY

    return ErrorCategory.UNKNOWN


def get_user_message(category: ErrorCategory) -> str:
    return USER_MESSAGES.get(category, USER_MESSAGES[ErrorCategory.UNKNOWN])
