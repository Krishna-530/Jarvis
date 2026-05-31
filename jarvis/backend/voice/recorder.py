"""
recorder.py — Captures audio from the microphone after wake word detection.
Features auto-stop on silence and a maximum recording duration of 6 seconds.
"""

import os
import time
import logging
import wave
import numpy as np
import sounddevice as sd
from scipy.io import wavfile

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────
_SAMPLE_RATE = 16000      # 16kHz is standard for Whisper and Porcupine
_CHANNELS = 1             # Mono
_MAX_DURATION = 6         # Max 6 seconds
_SILENCE_THRESHOLD = 0.01 # Amplitude threshold for silence detection
_SILENCE_DURATION = 1.5   # Stop after 1.5 seconds of silence
_TEMP_FILE = "temp_audio.wav"

def record_voice() -> str:
    """
    Records audio from the microphone until silence is detected or max duration is hit.
    Returns the path to the saved .wav file.
    """
    import uuid
    temp_file = f"temp_audio_{uuid.uuid4().hex}.wav"
    
    logger.info("Recording...")

    recording = []
    start_time = time.time()
    last_sound_time = time.time()
    
    # Define the callback for the stream
    def callback(indata, frames, time_info, status):
        if status:
            logger.warning(f"Stream status: {status}")
        recording.append(indata.copy())

    # Start the stream
    with sd.InputStream(samplerate=_SAMPLE_RATE, channels=_CHANNELS, callback=callback):
        while True:
            elapsed = time.time() - start_time
            
            # Check for max duration
            if elapsed >= _MAX_DURATION:
                logger.info("Max recording duration reached.")
                break
            
            # Check for silence
            if len(recording) > 0:
                current_chunk = recording[-1]
                amplitude = np.linalg.norm(current_chunk) / np.sqrt(len(current_chunk))
                
                if amplitude > _SILENCE_THRESHOLD:
                    last_sound_time = time.time()
                
                if (time.time() - last_sound_time) > _SILENCE_DURATION:
                    logger.info("Silence detected. Stopping recording.")
                    break
            
            time.sleep(0.1)

    # Concatenate all recorded chunks
    audio_data = np.concatenate(recording, axis=0)
    
    # Save as WAV file
    # We use scipy.io.wavfile for simplicity or wave module
    # Using wave module to ensure compatibility and correct formatting
    try:
        # Convert float32 to int16 for WAV compatibility
        audio_int16 = (audio_data * 32767).astype(np.int16)
        
        with wave.open(temp_file, 'wb') as wf:
            wf.setnchannels(_CHANNELS)
            wf.setsampwidth(2) # 16-bit
            wf.setframerate(_SAMPLE_RATE)
            wf.writeframes(audio_int16.tobytes())
            
        logger.info(f"Recording saved to {temp_file}")
        return os.path.abspath(temp_file)
    
    except Exception as e:
        logger.error(f"Failed to save recording: {e}")
        return ""

if __name__ == "__main__":
    # Test recording
    path = record_voice()
    print(f"File saved at: {path}")
