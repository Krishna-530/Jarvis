"""
vad_listener.py — Continuous Voice Activity Detection using WebRTC.
Lightweight background stream that captures only segments containing speech.
"""

import time
import logging
import collections
import queue
import threading
import webrtcvad
import sounddevice as sd
import numpy as np

logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
SAMPLE_RATE = 16000
CHANNELS = 1
FRAME_DURATION_MS = 30
FRAME_SAMPLES = int(SAMPLE_RATE * FRAME_DURATION_MS / 1000)
FRAME_BYTES = FRAME_SAMPLES * 2  # 16-bit audio = 2 bytes per sample

VAD_MODE = 2                     # 0=Normal, 1=Low Bitrate, 2=Aggressive, 3=Very Aggressive
RING_BUFFER_FRAMES = 15          # 15 frames * 30ms = 450ms window
SPEECH_START_RATIO = 0.8         # 80% of window must be speech to trigger
SPEECH_END_RATIO = 0.75          # 75% of window must be silence to end speech
MAX_RECORDING_SECONDS = 8        # Hard cap to prevent infinite recording


class Frame:
    """Represents a chunk of audio data and its speech status."""
    def __init__(self, bytes_data, timestamp, duration):
        self.bytes = bytes_data
        self.timestamp = timestamp
        self.duration = duration

class VADListener:
    def __init__(self):
        self.vad = webrtcvad.Vad(VAD_MODE)
        self.audio_queue = queue.Queue()
        self.stream = None
        self._stop_event = threading.Event()
        self._is_running = False

    def start(self):
        """Starts the background audio stream."""
        if self._is_running:
            return
            
        self._stop_event.clear()
        self.audio_queue = queue.Queue()  # clear queue
        
        def callback(indata, frames, time_info, status):
            if status:
                logger.warning(f"Audio stream status: {status}")
            if self._stop_event.is_set():
                raise sd.CallbackStop()
            
            # indata is (frames, channels) float32 by default unless specified
            # We need 16-bit PCM for WebRTC VAD
            # But it's better to configure sounddevice to give us int16 directly
            # The callback puts raw bytes in the queue
            self.audio_queue.put(indata.copy())

        # Start stream requesting int16 directly
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=CHANNELS,
            dtype='int16',
            blocksize=FRAME_SAMPLES,
            callback=callback
        )
        self.stream.start()
        self._is_running = True
        logger.info("VAD Listener started.")

    def stop(self):
        """Stops the audio stream."""
        if not self._is_running:
            return
            
        self._stop_event.set()
        if self.stream:
            self.stream.stop()
            self.stream.close()
            self.stream = None
            
        self._is_running = False
        logger.info("VAD Listener stopped.")

    def get_speech_segment(self, timeout=None) -> bytes | None:
        """
        Blocks and waits until a full speech segment is captured.
        Returns the raw PCM bytes of the spoken segment, or None on timeout/stop.
        """
        if not self._is_running:
            logger.warning("VADListener is not running.")
            return None

        ring_buffer = collections.deque(maxlen=RING_BUFFER_FRAMES)
        triggered = False
        voiced_frames = []
        
        start_time = time.time()
        recording_start = 0

        while not self._stop_event.is_set():
            try:
                # Get block from sounddevice queue
                chunk = self.audio_queue.get(timeout=0.1)
                chunk_bytes = chunk.tobytes()
                
                # Check if it's the right size
                if len(chunk_bytes) != FRAME_BYTES:
                    continue
                    
                # WebRTC VAD classification
                is_speech = self.vad.is_speech(chunk_bytes, SAMPLE_RATE)
                frame = Frame(chunk_bytes, time.time(), FRAME_DURATION_MS)
                ring_buffer.append((frame, is_speech))

                if not triggered:
                    # Check for speech START
                    num_voiced = len([f for f, speech in ring_buffer if speech])
                    if num_voiced > SPEECH_START_RATIO * ring_buffer.maxlen:
                        triggered = True
                        recording_start = time.time()
                        # Include the buffered frames
                        for f, s in ring_buffer:
                            voiced_frames.append(f)
                        ring_buffer.clear()
                else:
                    # We are in recording mode
                    voiced_frames.append(frame)
                    
                    # Check for speech END (silence)
                    num_unvoiced = len([f for f, speech in ring_buffer if not speech])
                    if num_unvoiced > SPEECH_END_RATIO * ring_buffer.maxlen:
                        # Reached end of speech
                        break
                        
                    # Check max duration
                    if (time.time() - recording_start) > MAX_RECORDING_SECONDS:
                        logger.info("Max utterance duration reached.")
                        break
                        
            except queue.Empty:
                if timeout and (time.time() - start_time) > timeout:
                    return None

        if voiced_frames:
            # Reconstruct byte string
            audio_data = b"".join([f.bytes for f in voiced_frames])
            return audio_data
            
        return None

if __name__ == "__main__":
    # Smoke test
    logging.basicConfig(level=logging.INFO)
    listener = VADListener()
    print("--- VAD Listener Smoke Test ---")
    print("Speak into your microphone...")
    listener.start()
    
    try:
        for i in range(3):
            print(f"Waiting for speech {i+1}/3...")
            segment = listener.get_speech_segment()
            if segment:
                print(f"Captured speech segment of size {len(segment)} bytes ({(len(segment)/2)/SAMPLE_RATE:.2f} seconds)")
    except KeyboardInterrupt:
        pass
    finally:
        listener.stop()
