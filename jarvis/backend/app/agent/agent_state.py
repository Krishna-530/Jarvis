"""
agent_state.py — LangGraph state schema for the Jarvis agent.

AgentState is the single shared mutable object that flows through every node
in the StateGraph. LangGraph merges state updates automatically using the
reducer annotations (Annotated[list, add_messages] appends; plain fields overwrite).
"""

from typing import Annotated
from langgraph.graph.message import add_messages
from langchain_core.messages import BaseMessage
from typing_extensions import TypedDict


class AgentState(TypedDict):
    """
    Shared state object passed between every node in the Jarvis LangGraph agent.

    Fields
    ------
    messages : list[BaseMessage]
        Full conversation thread for this turn (system + history + user message).
        The `add_messages` reducer APPENDS new messages rather than overwriting,
        so every node just returns {"messages": [new_msg]} and LangGraph handles merging.

    tools_used : list[str]
        Names of every tool called during this turn (e.g. ["get_weather"]).
        Populated by the agent node after each tool call, used by tool_logger.py.

    user_id : str
        Identifier of the user making the request. Passed through from the
        /chat endpoint so tool_logger can write to the correct Supabase row.
    """

    # LangGraph's add_messages reducer: appends new messages instead of replacing the list.
    messages: Annotated[list[BaseMessage], add_messages]

    # Accumulates tool names called during this agent turn (reset per request).
    tools_used: list[str]

    # User identifier forwarded from the HTTP request.
    user_id: str
