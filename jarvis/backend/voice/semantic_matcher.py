"""
semantic_matcher.py — Maps transcribed speech to specific system commands.
Uses Sentence-Transformers to perform semantic similarity matching.
"""

import logging
from typing import Optional
from sentence_transformers import SentenceTransformer, util

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
# 'all-MiniLM-L6-v2' is small, fast, and very accurate for short phrases.
_MODEL_NAME = "all-MiniLM-L6-v2"
_model = None

# Command phrases dictionary
# Adding more phrases to a group increases the chances of a semantic match.
COMMANDS = {
    "wake_up": ["hey jarvis", "wake up", "yo computer", "listen up", "are you there"],
    "weather": ["weather today", "how is it outside", "temperature now", "will it rain", "check the weather"],
    "news": ["latest news", "what is happening", "any updates", "top stories", "tell me the news"],
    "stocks": ["stock price", "market today", "how is bitcoin", "crypto update", "share prices"],
    "search": ["search for", "look up", "find me", "what is", "who is", "google this"]
}

# ── Globals for pre-computed data ─────────────────────────────────────────────
_command_embeddings = {}

def _initialize():
    """Load the model and pre-compute embeddings for all commands."""
    global _model, _command_embeddings
    if _model is None:
        logger.info(f"Loading Sentence-Transformer model '{_MODEL_NAME}'...")
        _model = SentenceTransformer(_MODEL_NAME)
        
        # Pre-compute embeddings for each command group
        for cmd_name, phrases in COMMANDS.items():
            _command_embeddings[cmd_name] = _model.encode(phrases, convert_to_tensor=True)
        logger.info("Semantic matcher initialized.")

def match_command(user_text: str, threshold: float = 0.75) -> Optional[str]:
    """
    Matches user text to a command name based on semantic similarity.
    Returns the command name if similarity > threshold, else None.
    """
    if not user_text:
        return None

    _initialize()
    
    user_embedding = _model.encode(user_text, convert_to_tensor=True)
    best_command = None
    highest_score = 0.0

    # Compare user input against each command group
    for cmd_name, cmd_embeddings in _command_embeddings.items():
        # Compute cosine similarity between user input and all phrases in this group
        cosine_scores = util.cos_sim(user_embedding, cmd_embeddings)
        # Take the maximum score from the group
        max_score = float(cosine_scores.max())

        if max_score > highest_score:
            highest_score = max_score
            best_command = cmd_name

    logger.info(f"Best semantic match: '{best_command}' (score: {highest_score:.4f})")

    if highest_score >= threshold:
        return best_command
    
    return None

if __name__ == "__main__":
    # Test cases
    tests = [
        "What's the weather like?",
        "Tell me the latest headlines",
        "How is Apple stock doing?",
        "Who is the president of France?",
        "Order a pizza" # Should return None
    ]
    
    for t in tests:
        match = match_command(t)
        print(f"Input: '{t}' -> Match: {match}")
