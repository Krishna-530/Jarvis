"""
transcriber.py — Converts recorded audio files into text using OpenAI Whisper.
Uses the 'base' model for higher accuracy.
"""

import os
import logging
import whisper
import imageio_ffmpeg
from dataclasses import dataclass
from typing import Tuple

# Add ffmpeg to PATH so Whisper can find it
ffmpeg_dir = os.path.dirname(imageio_ffmpeg.get_ffmpeg_exe())
os.environ["PATH"] += os.pathsep + ffmpeg_dir

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
# 'base' offers significantly better accuracy than 'tiny' for wake words like "Hey Jarvis".
# On first run, it will download the model (~140MB) to ~/.cache/whisper
_MODEL_NAME = "base"
_model = None

@dataclass
class TranscriptionResult:
    """Container for transcription text and confidence score (0.0‑1.0)."""
    text: str
    confidence: float

def _get_model() -> whisper.Whisper:
    """Lazy load the Whisper model to save memory until needed."""
    global _model
    if _model is None:
        logger.info(f"Loading Whisper model '{_MODEL_NAME}'...")
        _model = whisper.load_model(_MODEL_NAME)
    return _model

def transcribe_voice(file_path: str) -> TranscriptionResult:
    """
    Transcribes the given audio file and returns the text with a confidence score.
    Deletes the audio file after transcription.
    """
    if not os.path.exists(file_path):
        logger.error(f"Audio file not found: {file_path}")
        return TranscriptionResult(text="", confidence=0.0)

    try:
        model = _get_model()
        logger.info("Transcribing audio...")
        result = model.transcribe(file_path, fp16=False, language="en")
        text = result.get("text", "").strip()
        # Compute confidence as the average of segment log‑probabilities transformed to [0,1]
        import math
        segments = result.get("segments", [])
        if segments:
            avg_logprob = sum(seg.get("avg_logprob", -1.0) for seg in segments) / len(segments)
            confidence = math.exp(avg_logprob)
        else:
            confidence = 0.0
        logger.info(f"Transcription complete: '{text}' (confidence: {confidence:.2f})")
        return TranscriptionResult(text=text, confidence=confidence)
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        return TranscriptionResult(text="", confidence=0.0)
    finally:
        try:
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info("Temporary audio file deleted.")
        except Exception as e:
            logger.warning(f"Failed to delete temp file: {e}")

if __name__ == "__main__":
    # Test transcription (requires a temp_audio.wav to exist)
    test_file = "temp_audio.wav"
    if os.path.exists(test_file):
        result = transcribe_voice(test_file)
        print(f"Result: {result.text} (confidence: {result.confidence:.2f})")
    else:
        print("Test file 'temp_audio.wav' not found. Run recorder.py first.")
