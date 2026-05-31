"""
voice_pipeline.py — The central orchestrator for Jarvis's voice capabilities.
Connects recording, transcription, semantic matching, and execution.
"""

import logging
from typing import Optional
from langchain_core.messages import HumanMessage, AIMessage
from app.main import sio

from voice.recorder import record_voice
from voice.transcriber import transcribe_voice
from voice.semantic_matcher import match_command
from voice.speaker import speak_text

# Import tools directly for fast-path matching
from app.tools.weather_tool import get_weather
from app.tools.news_tool import get_news
from app.tools.stocks_tool import get_stock_price
from app.tools.search_tool import web_search

# Import the main agent for the fallback path
from app.agent.jarvis_agent import jarvis_agent
from app.config import settings

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def run_voice_pipeline(user_text: Optional[str] = None, state_machine = None):
    """
    Executes the full voice interaction lifecycle:
    Record -> Transcribe -> Match -> Execute -> Speak
    """
    if not user_text:
        # 1. Record Audio
        audio_path = record_voice()
        if not audio_path:
            return

        # 2. Transcribe Audio
        result = transcribe_voice(audio_path)
        if not result.text:
            logger.warning("Transcription returned empty result; aborting pipeline.")
            return
        if result.confidence < 0.4:
            # Low confidence, request clarification via UI event
            logger.warning(f"Low confidence transcription ({result.confidence:.2f}); asking user to repeat.")
            await sio.emit('jarvis:clarify', {'prompt': 'I didn\'t catch that, could you repeat?'})
            return
        user_text = result.text

    # 3. Semantic Command Matching
    command = match_command(user_text)
    response_text = ""

    # 4. Execution Logic
    if command:
        logger.info(f"Fast-path execution for command: {command}")
        
        # Mapping commands to their tool functions
        # For fast-path, we pass the transcribed text as the primary query/topic
        if command == "weather":
            response_text = await get_weather.ainvoke(user_text)
        elif command == "news":
            response_text = await get_news.ainvoke(user_text)
        elif command == "stocks":
            response_text = await get_stock_price.ainvoke(user_text)
        elif command == "search":
            response_text = await web_search.ainvoke(user_text)
        elif command == "wake_up":
            response_text = "I am here, Sir. How can I help?"
    
    # 5. Fallback to LLM Agent if no command matched or tool returned nothing
    if not response_text:
        logger.info("No semantic match found or tool failed. Routing to LLM Agent...")
        
        state_input = {
            "messages": [HumanMessage(content=user_text)],
            "tools_used": [],
            "user_id": settings.default_user_id
        }
        
        try:
            final_state = await jarvis_agent.ainvoke(state_input)
            final_messages = final_state.get("messages", [])
            if final_messages and isinstance(final_messages[-1], AIMessage):
                response_text = final_messages[-1].content
            else:
                response_text = "I'm sorry, I couldn't process that request."
        except Exception as e:
            logger.error(f"Agent fallback failed: {e}")
            response_text = "There was an error connecting to my intelligence layer."

    # 6. Speak the Response
    if response_text:
        from app.main import sio
        import asyncio
        
        if state_machine:
            from voice.state_machine import VoiceState
            state_machine.set_state(VoiceState.RESPONDING)
            
        await sio.emit('jarvis:speaking')
        
        # Simulate streaming text to the UI concurrently with TTS audio
        async def stream_ui():
            await sio.emit('jarvis:response_clear')
            for word in response_text.split(" "):
                await sio.emit('jarvis:response_chunk', {'text': word + " "})
                await asyncio.sleep(0.1)  # stream speed
            await sio.emit('jarvis:response_end')
            
        asyncio.create_task(stream_ui())
        await speak_text(response_text)


