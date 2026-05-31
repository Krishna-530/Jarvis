"""
memory_tool.py — Tool for storing and managing permanent user facts.
Uses rule-based classification to reject conversational noise.
"""

from langchain_core.tools import tool
from pydantic import BaseModel, Field

from app.services.sqlite_memory import save_fact
from app.config import settings

class MemoryInput(BaseModel):
    fact: str = Field(
        min_length=5,
        description="The important, permanent fact to remember about the user (e.g., 'User's name is Krishna').",
        pattern=r"^[A-Za-z0-9\s\.,'\-]+$"
    )

def _is_important_fact(fact: str) -> bool:
    """
    Rule-based classifier to reject temporary noise.
    Rejects sentences with words like 'today', 'now', 'currently'.
    Accepts long-term identifiers like 'name is', 'lives in', 'likes', 'prefers'.
    """
    fact_lower = fact.lower()
    
    # Reject temporary noise
    temporary_words = {"today", "now", "currently", "tomorrow", "yesterday", "this week"}
    if any(word in fact_lower for word in temporary_words):
        return False
        
    # Accept long term preferences and identity
    long_term_indicators = {"name is", "lives in", "works at", "likes", "prefers", "always", "favorite", "hobby", "is a"}
    if any(indicator in fact_lower for indicator in long_term_indicators):
        return True
        
    # If it's a generic short statement, reject by default to prevent pollution
    return False

@tool(args_schema=MemoryInput)
async def remember_fact(fact: str) -> str:
    """
    Store an IMPORTANT, PERMANENT fact about the user.
    Do NOT store temporary conversational details.
    Input: fact (e.g. "User's name is Krishna", "User prefers concise answers").
    """
    if not _is_important_fact(fact):
        return f"Fact '{fact}' was deemed temporary or unimportant and was not stored."
        
    user_id = settings.default_user_id
    success = save_fact(user_id, fact)
    
    if success:
        return f"Successfully remembered: {fact}"
    else:
        return f"Fact '{fact}' is already in memory or an error occurred."
