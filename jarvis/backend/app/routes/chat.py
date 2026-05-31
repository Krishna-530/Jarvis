"""
chat.py — POST /chat route for Jarvis.
Phase 2: Orchestrates the full request lifecycle: load memory → run Agent → save → log → summarize.
"""

import logging

from fastapi import APIRouter, HTTPException, status, BackgroundTasks
from langchain_core.messages import HumanMessage, AIMessage, BaseMessage

from app.models.schemas import ChatRequest, ChatResponse, ErrorResponse
from app.services.memory_service import (
    get_message_count,
    load_history,
    load_latest_summary,
    save_message,
)
from app.services.summarizer import maybe_summarize
from app.agent.jarvis_agent import jarvis_agent
from app.agent.tool_logger import log_tools_used
from app.services.llm_service import get_ai_reply
from app.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/chat",
    tags=["Chat"],
)


@router.post(
    "",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message to Jarvis",
    description=(
        "Accepts a user message, loads conversation history from Supabase, "
        "runs the LangGraph Agent (Phase 2), saves messages, and logs tools used. "
        "Auto-summarizes history after every 10 exchanges."
    ),
    responses={
        200: {"model": ChatResponse, "description": "Jarvis replied successfully."},
        422: {"description": "Validation error — check request body."},
        500: {"model": ErrorResponse, "description": "Internal server error."},
    },
)
async def chat(request: ChatRequest, background_tasks: BackgroundTasks) -> ChatResponse:
    """
    Full chat lifecycle for a single user turn:

    1. Load chat history from Supabase.
    2. Convert history to LangChain messages.
    3. Run the LangGraph agent (which handles tool usage dynamically).
    4. Save the user message & AI reply to Supabase.
    5. Trigger tool logging (Phase 2) and summarization check in the background.
    6. Return the AI reply.
    """
    user_id: str = request.user_id
    user_message: str = request.message

    logger.info("Chat request from user '%s': %.80s", user_id, user_message)

    # ── Step 1: Load history ──────────────────────────────────────────────────
    history = await load_history(user_id)

    # Convert Supabase raw dicts into LangChain message objects
    lc_messages: list[BaseMessage] = []
    for msg in history:
        if msg["role"] == "user":
            lc_messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            lc_messages.append(AIMessage(content=msg["content"]))

    # Append current user prompt
    lc_messages.append(HumanMessage(content=user_message))

    # ── Step 2: Prepare State and Run Agent ──────────────────────────────────
    state_input = {
        "messages": lc_messages,
        "tools_used": [],   # reset for this run
        "user_id": user_id
    }

    ai_reply: str = ""
    tools_used: list[str] = []

    try:
        final_state = await jarvis_agent.ainvoke(state_input)
        
        # Extract final answer & tools used
        final_messages: list[BaseMessage] = final_state["messages"]
        if final_messages and isinstance(final_messages[-1], AIMessage):
            ai_reply = final_messages[-1].content
            tools_used = final_state.get("tools_used", [])
        else:
            logger.error("Agent returned invalid format: %s", type(final_messages[-1]) if final_messages else "None")
            raise ValueError("Agent returned an invalid message format.")

    except Exception as exc:
        logger.warning("Agent run failed (falling back to plain LLM) for user '%s': %s", user_id, exc)
        
        # Fallback: Call plain LLM without tools
        try:
            # We use the raw history from Step 1 since get_ai_reply handles conversion
            ai_reply = await get_ai_reply(
                user_message=user_message,
                history=history,
                summary=None  # We could load summary if needed, but keeping it simple for fallback
            )
            logger.info("Fallback successful for user '%s'.", user_id)
        except Exception as fallback_exc:
            logger.error("Fallback also failed for user '%s': %s", user_id, fallback_exc)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Jarvis is currently unavailable. Please try again later."
            ) from fallback_exc

    # ── Step 4: Save messages ─────────────────────────────────────────────────
    await save_message(user_id=user_id, role="user", content=user_message)
    await save_message(user_id=user_id, role="assistant", content=ai_reply)

    # ── Step 5: Background tasks (Logging & Summarization) ────────────────────
    
    # 5a. Log tool usage
    if tools_used:
        # Deduplicate names if same tool was called twice
        unique_tools = list(dict.fromkeys(tools_used))
        background_tasks.add_task(log_tools_used, user_id=user_id, tools_used=unique_tools)

    # 5b. Summarization check
    message_count = await get_message_count(user_id)
    summarized: bool = False

    if message_count > 0 and message_count % settings.summary_threshold == 0:
        logger.info(
            "Summarization threshold reached (%d messages) for user '%s'.",
            message_count,
            user_id,
        )
        background_tasks.add_task(maybe_summarize, user_id)
        summarized = True

    # ── Step 6: Return response ───────────────────────────────────────────────
    logger.info(
        "Reply sent to user '%s' (tools: %d, summarized: %s): %.80s",
        user_id,
        len(tools_used),
        summarized,
        ai_reply,
    )
    return ChatResponse(
        reply=ai_reply,
        user_id=user_id,
        summarized=summarized,
    )


@router.get(
    "/history",
    status_code=status.HTTP_200_OK,
    summary="Retrieve chat history",
    description="Returns all stored messages for the given user_id.",
)
async def get_history(user_id: str = "default_user") -> dict:
    """
    Utility endpoint to inspect stored messages for a user.
    Useful for debugging and verifying Supabase writes during Phase 1 testing.

    Args:
        user_id: Query parameter identifying the user. Defaults to 'default_user'.

    Returns:
        Dict with user_id, message count, and the full message list.
    """
    history = await load_history(user_id)
    return {
        "user_id": user_id,
        "message_count": len(history),
        "messages": history,
    }
