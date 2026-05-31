"""
wake_word.py — Background listener for the "Hey Jarvis" wake word.
Uses SpeechRecognition with Google's free, keyless Web Speech API.
"""

import logging
import speech_recognition as sr
import asyncio
from voice.voice_pipeline import run_voice_pipeline

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def listen_for_wake_word():
    """
    Main loop that listens to the microphone and waits for the "Hey Jarvis" wake word.
    When detected, it triggers the voice recorder.
    """
    r = sr.Recognizer()
    m = sr.Microphone()
    
    # Adjust for ambient noise
    try:
        with m as source:
            logger.info("Adjusting for ambient noise... Please remain silent for a moment.")
            r.adjust_for_ambient_noise(source, duration=1.0)
    except Exception as e:
        logger.error(f"Failed to initialize microphone or adjust for noise: {e}")
        logger.info("Make sure your microphone is plugged in and set as the default recording device.")
        return

    logger.info("Listening for 'Hey Jarvis'... (Press Ctrl+C to stop)")

    while True:
        try:
            with m as source:
                # Listen for speech with a 3-second phrase limit to keep responsiveness snappy
                audio = r.listen(source, phrase_time_limit=3.0)
            
            try:
                # Transcribe using free Google Web Speech
                text = r.recognize_google(audio).lower()
                logger.info(f"Heard: '{text}'")
                
                # Check for wake word trigger
                if "jarvis" in text:
                    logger.info("Wake word detected: 'Jarvis'!")
                    
                    # Trigger the voice pipeline
                    try:
                        asyncio.run(run_voice_pipeline())
                    except Exception as e:
                        logger.error(f"Failed to run voice pipeline: {e}")
                    
                    # Small sleep to prevent immediate self-triggering
                    asyncio.run(asyncio.sleep(0.5))
                    logger.info("Listening for 'Hey Jarvis' again...")
            except sr.UnknownValueError:
                # Speech was unintelligible (normal background noise)
                pass
            except sr.RequestError as e:
                logger.error(f"Could not request results from Speech service; {e}")
                
        except KeyboardInterrupt:
            logger.info("Stopping wake word listener...")
            break
        except Exception as e:
            logger.error(f"Error in wake word loop: {e}")

if __name__ == "__main__":
    listen_for_wake_word()

