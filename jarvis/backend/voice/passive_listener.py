"""
passive_listener.py — Post-response persistent listening with a countdown timer.
Allows the user to speak consecutive commands without repeating the wake word.
"""

import logging
import threading
import time
from typing import Callable, Optional
from voice.vad_listener import VADListener

logger = logging.getLogger(__name__)

class PassiveListener:
    def __init__(self, 
                 vad_listener: VADListener, 
                 on_speech_detected: Callable[[bytes], None],
                 on_timeout: Callable[[], None]):
        """
        :param vad_listener: Existing VADListener instance.
        :param on_speech_detected: Callback fired when speech is detected (receives audio bytes).
        :param on_timeout: Callback fired when the idle timeout expires without speech.
        """
        self.vad = vad_listener
        self.on_speech_detected = on_speech_detected
        self.on_timeout = on_timeout
        
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._timeout_seconds = 20

    def start_session(self, timeout_seconds: int = 20):
        """Starts the passive listening session in a background daemon thread."""
        self.stop_session()  # Ensure any existing session is stopped
        
        self._timeout_seconds = timeout_seconds
        self._stop_event.clear()
        
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="PassiveListener")
        self._thread.start()
        logger.info(f"Passive listening session started (timeout: {self._timeout_seconds}s)")

    def stop_session(self):
        """Stops the current passive listening session."""
        if self._thread and self._thread.is_alive():
            self._stop_event.set()
            if self._thread is not threading.current_thread():
                self._thread.join(timeout=2.0)
            logger.info("Passive listening session stopped.")

    def _run_loop(self):
        """Background loop that waits for speech or timeout."""
        start_time = time.time()
        
        while not self._stop_event.is_set():
            remaining_time = self._timeout_seconds - (time.time() - start_time)
            
            if remaining_time <= 0:
                logger.info("Passive listening timeout expired.")
                self.on_timeout()
                break

            # Block on VAD for up to remaining_time or 1 second (so we can check stop_event)
            wait_time = min(remaining_time, 1.0)
            
            # get_speech_segment blocks until speech is found, or returns None on timeout
            audio_bytes = self.vad.get_speech_segment(timeout=wait_time)
            
            if self._stop_event.is_set():
                break
                
            if audio_bytes:
                logger.info("Speech detected during passive session!")
                # Reset the countdown for the next iteration (if the session isn't stopped)
                start_time = time.time()
                
                # Fire callback
                try:
                    self.on_speech_detected(audio_bytes)
                except Exception as e:
                    logger.error(f"Error in on_speech_detected callback: {e}")
                
                # If the callback hasn't stopped the session, the loop will restart with a fresh timer
