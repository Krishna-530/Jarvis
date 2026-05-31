"""
start_listener.py — Entry point for the Jarvis voice assistant.
Starts the background wake-word listener and keeps it running.
"""

import os
import sys
import logging

# Add the backend directory to sys.path so 'voice' and 'app' modules can be found
# regardless of where the script is started from.
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.dirname(current_dir)
if backend_dir not in sys.path:
    sys.path.append(backend_dir)

from voice.voice_controller import VoiceController

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("JarvisVoice")

def main():
    """Starts the voice listener."""
    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    logger.info("  Jarvis Voice Listener Starting... (Phase 3)")
    logger.info("  Press Ctrl+C to stop the background listener.")
    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    
    try:
        controller = VoiceController()
        controller.run()
    except Exception as e:
        logger.error(f"Critical error in voice listener: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
