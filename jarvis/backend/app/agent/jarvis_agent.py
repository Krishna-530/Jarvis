"""
jarvis_agent.py — The core LangGraph StateGraph that powers Phase 2.

Design:
1. agent_node: LLM generates a response or a tool call request. Uses SafeLLMNode for retries.
2. tool_node: Executes the requested tool and returns the data.
3. edges: START → agent_node → (tool called?)
                         ├── YES → tool_node → agent_node → END
                         └── NO  → END
"""

import logging
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode

from app.agent.agent_state import AgentState
from app.agent.safe_llm_node import safe_agent_node, safe_should_continue
from app.tools.tool_registry import JARVIS_TOOLS

logger = logging.getLogger(__name__)

from langchain_core.messages import ToolMessage, AIMessage
from app.agent.tool_validator import validate_tool_call

# ── 1. The Tool Node (with validation interceptor built-in) ────────────────────
# langgraph.prebuilt.ToolNode handles executing the tool.
base_tool_node = ToolNode(JARVIS_TOOLS)

async def safe_tool_node(state: AgentState) -> dict:
    """
    Middleware that intercepts tool calls before execution.
    It validates schemas, ranges, and sanitizes input.
    If a tool is invalid, it returns an error ToolMessage to the LLM.
    If valid, it passes execution to the standard ToolNode.
    """
    messages = state.get("messages", [])
    last_message = messages[-1]
    
    if not hasattr(last_message, "tool_calls") or not last_message.tool_calls:
        return {"messages": []}

    tool_messages = []
    valid_tool_calls = []
    
    for tc in last_message.tool_calls:
        name = tc["name"]
        args = tc["args"]
        tc_id = tc["id"]
        
        # 1. Validation Middleware
        error_msg = validate_tool_call(name, args)
        if error_msg:
            # If invalid, immediately return a ToolMessage with the error
            logger.warning("[Observability] Tool call '%s' intercepted by validator: %s", name, error_msg)
            tool_messages.append(ToolMessage(
                content=f"System Error: Validation failed. {error_msg}. Please generate a correct tool call.",
                tool_call_id=tc_id,
                name=name
            ))
        else:
            valid_tool_calls.append(tc)
            
    # If all were invalid, return the errors directly to the LLM to self-correct
    if not valid_tool_calls:
        return {"messages": tool_messages}
        
    # If there are valid tool calls, we execute them using the standard ToolNode
    # We construct a temporary AIMessage containing ONLY the valid tool calls
    temp_msg = AIMessage(content="", tool_calls=valid_tool_calls)
    temp_state = {"messages": [temp_msg]}
    
    try:
        tool_result = await base_tool_node.ainvoke(temp_state)
        # Combine validation errors with successful executions
        tool_messages.extend(tool_result.get("messages", []))
    except Exception as e:
        logger.error("[Observability] Error executing tools in base_tool_node: %s", e)
        # If the whole node crashes, return a generic error for the first valid tool to keep the graph moving
        if valid_tool_calls:
            tool_messages.append(ToolMessage(
                content=f"Execution error: {e}",
                tool_call_id=valid_tool_calls[0]["id"],
                name=valid_tool_calls[0]["name"]
            ))

    return {"messages": tool_messages}

# ── 2. Build and Compile the Graph ─────────────────────────────────────────────
workflow = StateGraph(AgentState)

# Add safe nodes
workflow.add_node("agent", safe_agent_node)
workflow.add_node("tools", safe_tool_node)

# Add edges
workflow.add_edge(START, "agent")
workflow.add_conditional_edges(
    "agent",
    safe_should_continue,
    {
        "tools": "tools",  
        END: END,          
    }
)
# After tools execute, they MUST go back to the agent so it can read the data and reply
workflow.add_edge("tools", "agent")

# Compile graph into a runnable instance
jarvis_agent = workflow.compile()
