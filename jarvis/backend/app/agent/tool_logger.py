"""
tool_logger.py — Phase 2 background worker that logs LangGraph tool calls to Supabase.

This is fire-and-forget. We don't want to block the user's /chat response waiting
for a database write, so chat.py runs this asynchronously after the graph finishes.
"""

import json
import logging
from typing import Any
from supabase import Client

from app.config import settings

# Attempt to load the global supabase client created in Phase 1
try:
    from app.services.memory_service import supabase_client
except ImportError:
    supabase_client = None

logger = logging.getLogger(__name__)


async def log_tools_used(user_id: str, tools_used: list[str]) -> None:
    """
    Given the list of tool names invoked during a graph run, write them to
    the 'tool_logs' Supabase table.
    """
    if not tools_used:
        return

    # In Phase 1 we mocked memory_service if keys were missing.
    # We do the same check here so local dev without Supabase doesn't crash.
    if supabase_client is None or getattr(supabase_client, "_is_mock", False):
        logger.info(f"[MOCK Supabase] Tool logs skipped for: {tools_used}")
        return

    # For now, we only have tool *names* in state. If you want full inputs/outputs,
    # you would parse the ToolMessages out of state["messages"].
    # For Phase 2 baseline, we just log the name and empty json.
    
    records = [
        {
            "user_id": user_id,
            "tool_name": tool_name,
            "tool_input": {},     # Optional: could extract from AIMessage tool_calls
            "tool_output": ""     # Optional: could extract from ToolMessage content
        }
        for tool_name in tools_used
    ]

    try:
        # Supabase Python client v2 uses sync calls natively via httpx,
        # but we wrap in a try-except to handle network blips gracefully.
        response = supabase_client.table("tool_logs").insert(records).execute()
        
        if hasattr(response, "data") and response.data:
            logger.info(f"Logged {len(tools_used)} tool calls to Supabase for user {user_id}")
            
    except Exception as exc:
        logger.error(f"Failed to write tool logs to Supabase: {exc}")
