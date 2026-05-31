"""
schemas.py — Pydantic v2 request and response models for Jarvis API.
Defines strict input validation and clean output shapes for all endpoints.
"""

from pydantic import BaseModel, Field, field_validator


# ── Request Models ─────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """
    Payload accepted by POST /chat.

    Attributes:
        message: The user's input text. Must be non-empty after stripping.
        user_id: Optional user identifier. Defaults to 'default_user'.
    """

    message: str = Field(
        ...,
        min_length=1,
        max_length=4000,
        description="The user's message to Jarvis.",
        examples=["Hello Jarvis, what's the weather like?"],
    )
    user_id: str = Field(
        default="default_user",
        min_length=1,
        max_length=128,
        description="Unique identifier for the user (used for memory isolation).",
        examples=["default_user", "user_abc123"],
    )

    @field_validator("message", mode="before")
    @classmethod
    def strip_message(cls, v: str) -> str:
        """Strip leading/trailing whitespace; reject blank-only inputs."""
        stripped = v.strip()
        if not stripped:
            raise ValueError("Message cannot be empty or whitespace only.")
        return stripped

    @field_validator("user_id", mode="before")
    @classmethod
    def strip_user_id(cls, v: str) -> str:
        """Strip whitespace from user_id."""
        return v.strip()


# ── Response Models ────────────────────────────────────────────────────────────

class ChatResponse(BaseModel):
    """
    Payload returned by POST /chat on success.

    Attributes:
        reply:      Jarvis's response text.
        user_id:    Echo of the user_id from the request.
        summarized: Whether a new summary was generated this turn.
    """

    reply: str = Field(
        ...,
        description="Jarvis's response to the user's message.",
        examples=["Of course, Sir. It's 22°C and clear skies — ideal for flying."],
    )
    user_id: str = Field(
        ...,
        description="The user identifier this message was stored under.",
    )
    summarized: bool = Field(
        default=False,
        description="True if a conversation summary was generated this turn.",
    )


class ErrorResponse(BaseModel):
    """
    Standard error payload returned on HTTP 4xx / 5xx responses.

    Attributes:
        detail: Human-readable description of what went wrong.
    """

    detail: str = Field(
        ...,
        description="Description of the error.",
        examples=["Failed to reach the LLM. Please try again."],
    )
