"""
wake_detector.py — Semantic wake-word detection using FAISS and SentenceTransformer.
Matches user transcription against a curated list of wake/activation intents.
"""

import os
import json
import logging
import difflib
import numpy as np
import faiss
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
_MODEL_NAME = "all-MiniLM-L6-v2"
WAKE_SIMILARITY_THRESHOLD = 0.55  # Lowered from 0.72 to catch more real speech

# Fuzzy ratio to detect phonetic approximations of "jarvis" (e.g. "Hejaris", "HJRVS")
WAKE_FUZZY_RATIO = 0.65

# Directories
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(CURRENT_DIR, "data")
INDEX_PATH = os.path.join(DATA_DIR, "wake_index.faiss")
PHRASES_PATH = os.path.join(DATA_DIR, "wake_phrases.json")

# Default curated wake-phrase dataset (40+ phrases)
DEFAULT_WAKE_PHRASES = [
    # Direct address
    "hey jarvis",
    "jarvis",
    "hello jarvis",
    "hi jarvis",
    "ok jarvis",
    "okay jarvis",
    "hey assistant",
    "hello assistant",
    "hi assistant",
    "assistant",
    "hey computer",
    "computer",
    "hello computer",
    
    # Attention
    "are you there",
    "are you listening",
    "listen up",
    "wake up",
    "start listening",
    "can you hear me",
    "wake up jarvis",
    "wake up assistant",
    "listen jarvis",
    "listening mode",
    
    # Help-seeking
    "can you help me",
    "i need help",
    "i need assistance",
    "can you assist me",
    "help me jarvis",
    "need some help",
    "could you help me",
    "i have a question",
    "can i ask you something",
    "hey i need help",
    "assist me",
    
    # Activation
    "activate",
    "begin",
    "go",
    "start",
    "system activate",
    "activate assistant",
    "activate jarvis",
    "start voice control",
    "voice activation",
    "initialize",
    
    # Interruption/Stop
    "stop",
    "cancel",
    "shut up",
    "quiet",
    "hold on",
    "wait",
    "stop talking",
    "be quiet",
    "stop jarvis",
    "cancel jarvis"
]

class WakeDetector:
    def __init__(self, threshold: float = WAKE_SIMILARITY_THRESHOLD):
        self.threshold = threshold
        self.model = None
        self.index = None
        self.phrases = []
        
        # Ensure data directory exists
        os.makedirs(DATA_DIR, exist_ok=True)
        
        # Load or build index
        self._load_or_build_index()

    def _get_model(self) -> SentenceTransformer:
        if self.model is None:
            logger.info(f"Loading Sentence-Transformer model '{_MODEL_NAME}'...")
            self.model = SentenceTransformer(_MODEL_NAME)
        return self.model

    def _load_or_build_index(self):
        """Loads FAISS index and phrases from disk, or builds them if not present."""
        if os.path.exists(INDEX_PATH) and os.path.exists(PHRASES_PATH):
            try:
                logger.info(f"Loading wake-phrase index from {INDEX_PATH}")
                self.index = faiss.read_index(INDEX_PATH)
                with open(PHRASES_PATH, "r", encoding="utf-8") as f:
                    self.phrases = json.load(f)
                return
            except Exception as e:
                logger.error(f"Failed to load FAISS index: {e}. Rebuilding...")

        # Build from scratch
        logger.info("Building new wake-phrase semantic index...")
        model = self._get_model()
        self.phrases = list(DEFAULT_WAKE_PHRASES)
        
        # Generate embeddings (L2 normalized for cosine similarity via inner product)
        embeddings = model.encode(
            self.phrases,
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        
        # Build FAISS inner product index
        dimension = embeddings.shape[1]
        self.index = faiss.IndexFlatIP(dimension)
        self.index.add(embeddings)
        
        # Save to disk
        try:
            faiss.write_index(self.index, INDEX_PATH)
            with open(PHRASES_PATH, "w", encoding="utf-8") as f:
                json.dump(self.phrases, f, indent=2)
            logger.info("Wake-phrase index built and saved successfully.")
        except Exception as e:
            logger.error(f"Failed to save built FAISS index: {e}")

    def is_wake_intent(self, text: str) -> tuple[bool, float, str]:
        """
        Check if the text matches any wake word/phrase semantically.
        Returns (activated: bool, similarity_score: float, matched_phrase: str)
        """
        if not text or not text.strip():
            return False, 0.0, ""

        cleaned_text = text.strip().lower()
        
        # ── Fast path 1: Exact substring matches ─────────────────────────────
        for word in ["jarvis", "hey jarvis", "wake up", "stop", "cancel", "shut up", "quiet"]:
            if word in cleaned_text:
                return True, 1.0, word

        # ── Fast path 2: Fuzzy phonetic match for "jarvis" ───────────────────
        # Catches Whisper approximations like "Hejaris", "HJRVS", "jarbis", etc.
        words_in_text = cleaned_text.replace('.', '').replace(',', '').replace('!', '').split()
        for word in words_in_text:
            ratio = difflib.SequenceMatcher(None, word, "jarvis").ratio()
            if ratio >= WAKE_FUZZY_RATIO:
                logger.info(f"Fuzzy match: '{word}' is {ratio:.2f} similar to 'jarvis'")
                return True, ratio, f"jarvis (fuzzy: '{word}')"
            # Also check the full cleaned text against "hey jarvis"
        full_ratio = difflib.SequenceMatcher(None, cleaned_text.strip('.').strip(), "hey jarvis").ratio()
        if full_ratio >= WAKE_FUZZY_RATIO:
            logger.info(f"Fuzzy full-phrase match: '{cleaned_text}' is {full_ratio:.2f} similar to 'hey jarvis'")
            return True, full_ratio, f"hey jarvis (fuzzy: '{cleaned_text}')"

        # Semantic match fallback
        model = self._get_model()
        query_emb = model.encode(
            [cleaned_text],
            convert_to_numpy=True,
            normalize_embeddings=True
        )
        
        scores, indices = self.index.search(query_emb, 1)
        score = float(scores[0][0])
        idx = int(indices[0][0])
        
        matched_phrase = self.phrases[idx] if idx >= 0 and idx < len(self.phrases) else ""
        activated = score >= self.threshold
        
        logger.info(f"Wake check: '{cleaned_text}' -> matched '{matched_phrase}' (score: {score:.4f})")
        return activated, score, matched_phrase

if __name__ == "__main__":
    # Self-test
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    detector = WakeDetector()
    
    test_phrases = [
        "Hey Jarvis!",
        "Can you help me with something?",
        "Wake up please",
        "Are you online right now?",
        "What is the capital of France?", # Should be below threshold
        "Order a pizza"                   # Should be below threshold
    ]
    
    print("\n--- Running Wake Detector self-test ---")
    for phrase in test_phrases:
        activated, score, matched = detector.is_wake_intent(phrase)
        status = "ACTIVATED" if activated else "IGNORED"
        print(f"Input: '{phrase}' -> {status} (score: {score:.3f}, match: '{matched}')")
