import logging
from typing import Any, Dict
from pydantic import ValidationError

from app.tools.tool_registry import JARVIS_TOOLS

logger = logging.getLogger(__name__)

# Map tool names to their actual Pydantic schema class
TOOL_SCHEMAS = {tool.name: tool.args_schema for tool in JARVIS_TOOLS if hasattr(tool, "args_schema") and tool.args_schema}

def validate_tool_call(name: str, args: Dict[str, Any]) -> str | None:
    """
    Validates a tool call strictly before execution.
    Returns None if valid, or an error string if invalid.
    """
    logger.info("[Observability] Validating tool call: %s", name)

    # 1. Tool Exists
    tool = next((t for t in JARVIS_TOOLS if t.name == name), None)
    if not tool:
        logger.error("[Observability] TOOL_VALIDATION_FAILED: Unknown tool '%s'", name)
        return f"Tool '{name}' does not exist."

    schema = TOOL_SCHEMAS.get(name)
    if not schema:
        # If a tool has no Pydantic schema, we allow it to proceed, but warn.
        logger.warning("[Observability] Tool '%s' has no strict Pydantic args_schema defined.", name)
        return None

    # 2. Type Validation & Required Args (via Pydantic)
    try:
        validated_args = schema(**args)
    except ValidationError as e:
        logger.error("[Observability] TOOL_VALIDATION_FAILED: Schema error for '%s': %s", name, e)
        return f"Invalid arguments for {name}. Error: {e}"

    # 3. Sanitization & Range Checks
    # Example: If get_news is called with an empty topic, we catch it here before executing HTTP requests.
    if name == "get_news":
        topic = validated_args.topic.strip()
        if not topic:
            return "The 'topic' argument cannot be empty."
        if len(topic) > 100:
            return "The 'topic' argument is too long. Please summarize."
            
    if name == "get_weather":
        city = validated_args.city.strip()
        if not city:
            return "The 'city' argument cannot be empty."

    logger.info("[Observability] Tool '%s' validated successfully.", name)
    return None
