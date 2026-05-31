"""
speaker.py — Emits raw text for browser‑side SpeechSynthesis.
"""

import logging
from app.main import sio  # shared Socket.IO server instance

logger = logging.getLogger(__name__)

async def speak_text(text: str) -> None:
    """Emit text to the frontend for immediate speech synthesis.

    The frontend listens for the ``jarvis:tts`` event and uses the
    Web Speech API (SpeechSynthesis) to speak the provided ``text``.
    """
    if not text:
        return
    try:
        await sio.emit('jarvis:tts', {'text': text})
        logger.info("Emitted TTS text via socket: %s", text)
    except Exception as exc:
        logger.error("Failed to emit TTS text: %s", exc)

# Retain CLI test capability for quick manual verification.
if __name__ == "__main__":
    import asyncio
    asyncio.run(speak_text("Hello, I am Jarvis. How can I help you today?"))
