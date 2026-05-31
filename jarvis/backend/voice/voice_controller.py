"""
voice_controller.py — Main orchestrator for the Jarvis voice assistant.
Manages the lifecycle across 6 states, coordinates background listening threads,
and integrates with the execution pipeline.
"""

import os
import wave
import uuid
import time
import logging
import threading
import asyncio

from app.main import sio
from voice.state_machine import StateMachine, VoiceState
from voice.vad_listener import VADListener, SAMPLE_RATE
from voice.wake_detector import WakeDetector
from voice.passive_listener import PassiveListener
from voice.transcriber import transcribe_voice
from voice.voice_pipeline import run_voice_pipeline

logger = logging.getLogger("JarvisVoiceController")

def save_temp_wav(audio_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> str:
    """Helper to convert raw PCM bytes to a WAV file for Whisper."""
    filename = f"temp_vad_{uuid.uuid4().hex}.wav"
    with wave.open(filename, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(audio_bytes)
    return os.path.abspath(filename)


class VoiceController:
    def __init__(self, loop=None):
        self.state_machine = StateMachine(VoiceState.STANDBY)
        self.vad = VADListener()
        self.wake_detector = WakeDetector()
        
        self.passive_listener = PassiveListener(
            vad_listener=self.vad,
            on_speech_detected=self.on_passive_speech,
            on_timeout=self.on_passive_timeout
        )
        
        if loop:
            self.loop = loop
            self.owns_loop = False
        else:
            self.loop = asyncio.new_event_loop()
            self.owns_loop = True
            
        self.is_running = False
        self.wake_thread = None
        self.current_task = None

    def on_passive_speech(self, audio_bytes: bytes):
        """Callback fired by PassiveListener when speech is detected during the timeout window."""
        if self.state_machine.get_state() != VoiceState.PASSIVE_LISTENING:
            return
            
        logger.info("Processing passive speech...")
        self.state_machine.set_state(VoiceState.ACTIVE_LISTENING)
        asyncio.run_coroutine_threadsafe(sio.emit('jarvis:listening'), self.loop)
        
        wav_path = save_temp_wav(audio_bytes)
        result = transcribe_voice(wav_path)
        
        if result.text and result.confidence >= 0.4:
            logger.info(f"Passive speech transcribed: '{result.text}' (confidence: {result.confidence:.2f})")
            self.start_command_task(result.text)
        else:
            logger.warning(f"Low confidence transcription in passive speech ({result.confidence:.2f}). Requesting clarification.")
            asyncio.run_coroutine_threadsafe(sio.emit('jarvis:clarify', {'prompt': 'Could you repeat that?'}), self.loop)
            self.state_machine.set_state(VoiceState.PASSIVE_LISTENING)

    def on_passive_timeout(self):
        """Callback fired by PassiveListener when the timeout window expires."""
        logger.info("Passive window expired. Returning to STANDBY.")
        self.state_machine.set_state(VoiceState.STANDBY)
        asyncio.run_coroutine_threadsafe(sio.emit('jarvis:idle'), self.loop)

    async def process_command(self, text: str):
        """Executes the voice pipeline and manages post-response transitions."""
        cleaned = text.strip().lower()
        if cleaned in ["stop", "cancel", "shut up", "quiet", "be quiet", "stop talking", "stop jarvis", "cancel jarvis"]:
            logger.info("Stop/cancel command received. Transitioning to STANDBY.")
            self.state_machine.set_state(VoiceState.STANDBY)
            await sio.emit('jarvis:idle')
            return

        try:
            self.state_machine.set_state(VoiceState.PROCESSING)
            await sio.emit('jarvis:thinking')
            await sio.emit('jarvis:transcript', {'text': text})
            
            # The pipeline executes tool calling / agent interaction, and then plays TTS
            await run_voice_pipeline(user_text=text, state_machine=self.state_machine)
            
        except asyncio.CancelledError:
            logger.info("Command task was cancelled.")
            raise
        except Exception as e:
            logger.error(f"Error during command execution: {e}")
            await sio.emit('jarvis:error')
        finally:
            try:
                # 1. Cooldown sleep to ensure mic doesn't catch echo from TTS
                await asyncio.sleep(0.5)
                
                # 2. Flush the VAD buffer which might have recorded the system's own TTS output
                while not self.vad.audio_queue.empty():
                    try:
                        self.vad.audio_queue.get_nowait()
                    except:
                        break
                
                # 3. Transition to passive listening for follow-up questions
                self.state_machine.set_state(VoiceState.PASSIVE_LISTENING)
                self.passive_listener.start_session(timeout_seconds=20)
            except asyncio.CancelledError:
                pass

    def start_command_task(self, text: str):
        """Starts the process_command coroutine as a cancelable Task in the main event loop."""
        def run_in_loop():
            self.cancel_active_task_in_loop()
            self.current_task = asyncio.create_task(self.process_command(text))
        self.loop.call_soon_threadsafe(run_in_loop)

    def cancel_active_task(self):
        """Thread-safe method to cancel the active command task."""
        self.loop.call_soon_threadsafe(self.cancel_active_task_in_loop)

    def cancel_active_task_in_loop(self):
        """Cancels the active task. Must be called from the event loop thread."""
        if self.current_task and not self.current_task.done():
            logger.info("Canceling active command task...")
            self.current_task.cancel()
            self.current_task = None

    def wake_loop(self):
        """Daemon thread loop that constantly listens for the wake intent."""
        while self.is_running:
            current_state = self.state_machine.get_state()
            if current_state in (VoiceState.STANDBY, VoiceState.PROCESSING, VoiceState.RESPONDING):
                # Block for a short time to catch speech
                audio_bytes = self.vad.get_speech_segment(timeout=0.5)
                
                # Check if we are still in a valid state (might have been changed)
                check_state = self.state_machine.get_state()
                if audio_bytes and check_state in (VoiceState.STANDBY, VoiceState.PROCESSING, VoiceState.RESPONDING):
                    wav_path = save_temp_wav(audio_bytes)
                    result = transcribe_voice(wav_path)
                    
                    if result.text and result.confidence >= 0.4:
                        activated, score, matched = self.wake_detector.is_wake_intent(result.text)
                        if activated:
                            logger.info(f"Wake/Interruption intent confirmed: '{matched}' (score: {score:.3f}, confidence {result.confidence:.2f})")
                            
                            # If we were in PROCESSING or RESPONDING, we eliminate the progress/interrupt
                            if check_state in (VoiceState.PROCESSING, VoiceState.RESPONDING):
                                logger.info("Interruption triggered by wake word! Canceling active process...")
                                self.cancel_active_task()
                                
                            self.state_machine.set_state(VoiceState.ACTIVE_LISTENING)
                            asyncio.run_coroutine_threadsafe(sio.emit('jarvis:listening'), self.loop)
                            self.start_command_task(result.text)
                        else:
                            # Not a wake intent. Only return to standby if we started in standby
                            if check_state == VoiceState.STANDBY:
                                self.state_machine.set_state(VoiceState.STANDBY)
                                asyncio.run_coroutine_threadsafe(sio.emit('jarvis:idle'), self.loop)
                    else:
                        # Low confidence or empty transcription.
                        logger.warning(f"Low confidence transcription in wake loop ({result.confidence:.2f}). Requesting clarification.")
                        asyncio.run_coroutine_threadsafe(sio.emit('jarvis:clarify', {'prompt': 'Could you repeat that?'}), self.loop)
                        self.state_machine.set_state(VoiceState.STANDBY)
                        asyncio.run_coroutine_threadsafe(sio.emit('jarvis:idle'), self.loop)
            else:
                # If in PASSIVE_LISTENING or OFF, yield CPU time.
                time.sleep(0.1)

    def run(self, block=True):
        """Main entry point. Starts VAD, background threads, and the asyncio event loop."""
        self.is_running = True
        
        # Start sounddevice continuous streaming
        self.vad.start()
        
        # Start background wake-word watcher
        self.wake_thread = threading.Thread(target=self.wake_loop, daemon=True, name="WakeLoop")
        self.wake_thread.start()
        
        logger.info("=========================================================")
        logger.info(" Jarvis Advanced Voice Controller Started (Phase 3)")
        logger.info(" Say 'Hey Jarvis' or 'Can you help me' to begin.")
        logger.info("=========================================================")
        
        if block:
            try:
                # Block the main thread with the asyncio event loop
                asyncio.set_event_loop(self.loop)
                self.loop.run_forever()
            except KeyboardInterrupt:
                logger.info("KeyboardInterrupt received. Shutting down...")
            finally:
                self.stop()

    def stop(self):
        """Cleanly shuts down all components."""
        self.is_running = False
        self.passive_listener.stop_session()
        self.vad.stop()
        
        if self.owns_loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(self.loop.stop)
            
        logger.info("Voice Controller shutdown complete.")

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%H:%M:%S"
    )
    controller = VoiceController()
    controller.run()
