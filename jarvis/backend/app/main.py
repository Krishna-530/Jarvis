"""
main.py — FastAPI application entry point for Jarvis backend.
Configures the app, CORS middleware, logging, and mounts all routers.
"""

import logging
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import socketio

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.routes.chat import router as chat_router
from app.services.memory_service import get_supabase

# ── Logging Setup ──────────────────────────────────────────────────────────────
import sys
import logging
file_handler = logging.FileHandler("jarvis_backend.log")
stdout_handler = logging.StreamHandler(sys.stdout)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[file_handler, stdout_handler]
)

logger = logging.getLogger(__name__)


# ── Lifespan: startup & shutdown logic ────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Handles application startup and shutdown events.
    - Startup:  Validates config and warms up the Supabase connection.
    - Shutdown: Logs clean exit (connection cleanup handled by GC).
    """
    # ── Startup ───────────────────────────────────────────────────────────────
    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    logger.info("  Jarvis backend starting up... (Phase 2)")
    logger.info("  Model  : %s", settings.groq_model)
    logger.info("  Supabase: %s", settings.supabase_url)
    logger.info("  Tools Loaded:")
    logger.info("    - Web Search : %s", "✓" if settings.tavily_api_key else "✗ (missing key)")
    logger.info("    - Weather    : %s", "✓" if settings.openweather_api_key else "✗ (missing key)")
    logger.info("    - News       : %s", "✓" if settings.newsapi_key else "✗ (missing key)")
    logger.info("    - Stocks     : %s", "✓" if settings.alphavantage_api_key else "✗ (missing key)")
    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    # Warm up Supabase client (establishes connection pool on first call)
    try:
        await get_supabase()
        logger.info("Supabase connection: OK ✓")
    except Exception as exc:
        logger.error("Supabase connection failed on startup: %s", exc)
        # Don't crash — Supabase errors are handled gracefully per-request
    yield  # Application runs here

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("Jarvis backend shutting down. Goodbye, Sir.")

# ── FastAPI App ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="Jarvis AI Assistant",
    description=(
        "Personal AI assistant backend powered by Groq LLaMA 3.3. "
        "Provides persistent memory via Supabase, rolling summarization, "
        "and real-time tool calling (Web, Weather, News, Stocks)."
    ),
    version="2.0.0",
    lifespan=lifespan,
    docs_url="/docs",        # Swagger UI at http://localhost:8000/docs
    redoc_url="/redoc",      # ReDoc UI at http://localhost:8000/redoc
    openapi_url="/openapi.json",
)

sio = socketio.AsyncServer(async_mode='asgi', cors_allowed_origins='*')
socket_app = socketio.ASGIApp(sio, app)

# ── Concurrency & Deduplication State ─────────────────────────────────────────
import asyncio
import time

active_tasks: dict[str, asyncio.Task] = {}
last_transcripts: dict[str, dict] = {}
DEDUPE_WINDOW_SEC = 2.0

# ── Pre-import LangGraph agent at module level ─────────────────────────────────
# CRITICAL: Python's import system is synchronous. Importing inside an async
# handler blocks the entire event loop for ~10s on first call, preventing
# Groq's streaming HTTP callbacks from being scheduled during that window.
# Pre-importing here runs once at startup (in the main thread, before the
# event loop is handed to uvicorn's worker), so it never blocks a request.
logger.info("[Startup] Pre-importing jarvis_agent (this may take a few seconds)...")
from langchain_core.messages import HumanMessage, AIMessage  # noqa: E402
from app.agent.jarvis_agent import jarvis_agent              # noqa: E402
logger.info("[Startup] jarvis_agent pre-import complete.")

@sio.on('jarvis:client_transcript')
async def handle_client_transcript(sid, data):
    """
    Receives finalized transcript from the browser's SpeechRecognition.
    Runs the LLM agent directly (no audio imports needed) and streams the
    response back to the frontend for TTS playback.
    """
    text = (data.get('text') or '').strip()
    logger.info("[Socket Trace] -------- NEW REQUEST INITIATED --------")
    logger.info("[Socket Trace] Raw payload received from sid %s: text='%s'", sid, text)
    if not text:
        logger.warning("[Socket Trace] Empty text in payload. Dropping.")
        return

    # --- 1. Transcript Deduplication ---
    now = time.time()
    last_seen = last_transcripts.get(sid, {})
    if last_seen.get("text") == text and (now - last_seen.get("time", 0)) < DEDUPE_WINDOW_SEC:
        logger.warning("[Socket Trace] Ignored duplicate transcript from %s: '%s' (time delta: %.2fs < %.2fs)", sid, text, now - last_seen.get("time", 0), DEDUPE_WINDOW_SEC)
        return
    last_transcripts[sid] = {"text": text, "time": now}

    # --- 2. Task Cancellation Cleanup ---
    if sid in active_tasks:
        logger.warning("[Socket Trace] Cancelling previous active task for %s due to overlapping request", sid)
        active_tasks[sid].cancel()

    async def _process():
        try:
            logger.info("[Socket Trace] Processing transcript from %s: '%s'", sid, text)

            # Tell frontend we're thinking
            logger.info("[Socket Trace] Emitting jarvis:thinking to %s", sid)
            await sio.emit('jarvis:thinking', to=sid)
            await sio.emit('jarvis:transcript', {'text': text}, to=sid)

            # --- INTENT ROUTING (Deterministic Fast Path) ---
            from app.services.intent_router import route_intent
            intent_data = route_intent(text)
            
            response_text = None
            if intent_data["intent"] == "weather":
                from app.tools.weather_tool import get_weather
                response_text = await get_weather.ainvoke({"city": intent_data["city"]})
            elif intent_data["intent"] == "time":
                from datetime import datetime
                loc = intent_data.get("location")
                time_str = datetime.now().strftime("%I:%M %p")
                response_text = f"The current time is {time_str}."
                if loc:
                    response_text = f"The current time in {loc} is {time_str}."
            elif intent_data["intent"] == "greeting":
                response_text = "Hello! How can I assist you today?"
            elif intent_data["intent"] == "calculator":
                expr = intent_data["expression"]
                try:
                    import ast
                    import operator
                    
                    def eval_expr(node):
                        if isinstance(node, ast.Num): # Python 3.7+ node.n
                            return node.n
                        elif isinstance(node, ast.Constant): # Python 3.8+
                            return node.value
                        elif isinstance(node, ast.BinOp):
                            return operators[type(node.op)](eval_expr(node.left), eval_expr(node.right))
                        elif isinstance(node, ast.UnaryOp):
                            return operators[type(node.op)](eval_expr(node.operand))
                        else:
                            raise TypeError(node)
                            
                    operators = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
                                 ast.Div: operator.truediv, ast.USub: operator.neg}
                    val = eval_expr(ast.parse(expr, mode='eval').body)
                    # format up to 2 decimal places if float
                    val_str = f"{val:.2f}".rstrip('0').rstrip('.') if isinstance(val, float) else str(val)
                    response_text = f"The answer is {val_str}."
                except Exception:
                    pass # Fallback to agent if eval fails

            import uuid
            stream_id = str(uuid.uuid4())
            logger.info("[Socket Trace] Generated stream_id %s for sid %s", stream_id, sid)
            logger.info("[Socket Trace] Emitting jarvis:stream_start (stream_id=%s) to %s", stream_id, sid)
            await sio.emit('jarvis:stream_start', {'stream_id': stream_id}, to=sid)
            await sio.emit('jarvis:response_clear', to=sid)
            
            full_response_text = ""

            if response_text:
                logger.info("[Socket] Deterministic response: %s", response_text[:120])
                full_response_text = response_text
                for word in response_text.split(" "):
                    await sio.emit('jarvis:response_token', {'text': word + " ", 'stream_id': stream_id}, to=sid)
                    await asyncio.sleep(0.05)
            else:
                logger.info("[Socket] Starting Agent for stream_id %s...", stream_id)
                state_input = {
                    "messages": [HumanMessage(content=text)],
                    "tools_used": [],
                    "user_id": settings.default_user_id,
                }
    
                token_buffer = ""
                last_flush = time.time()
                start_time = time.time()
                first_token_time = None
                
                logger.info("[Socket Trace] Starting astream_events for stream_id %s...", stream_id)

                async def _run_astream():
                    nonlocal token_buffer, full_response_text, first_token_time, last_flush
                    async for event in jarvis_agent.astream_events(state_input, version="v2"):
                        if asyncio.current_task().cancelled():
                            raise asyncio.CancelledError()

                        kind = event["event"]
                        if kind not in ["on_chat_model_stream"]:
                            logger.debug("[LangGraph Trace] stream_id %s | Event: %s | Node: %s", stream_id, kind, event.get("name"))

                        if kind == "on_chat_model_stream":
                            chunk = event["data"]["chunk"]
                            if chunk.content:
                                content = chunk.content
                                if isinstance(content, str):
                                    if first_token_time is None:
                                        first_token_time = time.time()
                                        logger.info("[Metrics] TTFT: %.3fs for stream %s", first_token_time - start_time, stream_id)
                                    token_buffer += content
                                    full_response_text += content
                                    now = time.time()
                                    if (now - last_flush) > 0.05 or len(token_buffer) > 20:
                                        await sio.emit('jarvis:response_token', {'text': token_buffer, 'stream_id': stream_id}, to=sid)
                                        token_buffer = ""
                                        last_flush = now
                        elif kind == "on_tool_start":
                            tool_name = event.get("name", "tool")
                            if tool_name not in ["ChatGroq", "jarvis_agent", "tools", "safe_agent_node", "safe_tool_node"]:
                                await sio.emit('jarvis:status', {'text': f"Running {tool_name}...", 'stream_id': stream_id}, to=sid)
                        elif kind == "on_tool_end":
                            tool_name = event.get("name", "tool")
                            if tool_name not in ["ChatGroq", "jarvis_agent", "tools", "safe_agent_node", "safe_tool_node"]:
                                await sio.emit('jarvis:status', {'text': "", 'stream_id': stream_id}, to=sid)

                try:
                    await asyncio.wait_for(_run_astream(), timeout=30.0)
                except asyncio.TimeoutError:
                    logger.error("[Socket Trace] astream_events TIMED OUT after 30s for stream_id %s", stream_id)
                    full_response_text = "I'm sorry, the request timed out. Please try again."
                    await sio.emit('jarvis:response_token', {'text': full_response_text, 'stream_id': stream_id}, to=sid)

                # Flush any remaining buffered tokens
                if token_buffer:
                    await sio.emit('jarvis:response_token', {'text': token_buffer, 'stream_id': stream_id}, to=sid)

                if not full_response_text:
                    full_response_text = "I'm sorry, I couldn't process that request."
                    await sio.emit('jarvis:response_token', {'text': full_response_text, 'stream_id': stream_id}, to=sid)
                    
                logger.info("[Socket] Agent response completed: %s", full_response_text[:120])
                
                # --- Save to Memory ---
                try:
                    from app.services.memory_service import save_message
                    await save_message(settings.default_user_id, "user", text)
                    await save_message(settings.default_user_id, "assistant", full_response_text)
                except Exception as e:
                    logger.error("[Socket] Failed to save messages to memory: %s", e)

            # --- End Stream & Emit TTS ---
            await sio.emit('jarvis:response_end', {'stream_id': stream_id}, to=sid)
            await sio.emit('jarvis:tts', {'text': full_response_text, 'stream_id': stream_id}, to=sid)

        except asyncio.CancelledError:
            logger.warning("[Socket Trace] Task for %s was cancelled (CancelledError raised). Cleaning up.", sid)
            try:
                # Try to forcefully end the stream if it was generated
                if 'stream_id' in locals():
                    logger.warning("[Socket Trace] Forcefully emitting jarvis:response_end for cancelled stream %s", stream_id)
                    # We create a new task so it completes even if the current one is cancelled
                    asyncio.create_task(sio.emit('jarvis:response_end', {'stream_id': stream_id}, to=sid))

                if 'full_response_text' in locals() and full_response_text:
                    from app.services.memory_service import save_message
                    # Use create_task so it finishes even though current task is cancelling
                    asyncio.create_task(save_message(settings.default_user_id, "user", text))
                    asyncio.create_task(save_message(settings.default_user_id, "assistant", full_response_text + " [Interrupted]"))
            except Exception as e:
                logger.error("[Socket Trace] Error during cancellation cleanup: %s", e)
            raise
        except Exception as exc:
            from app.agent.error_types import classify_error, get_user_message
            category = classify_error(str(exc))
            logger.error("[Socket Trace] Error for %s: category=%s error=%s", sid, category.value, exc)
            fallback = get_user_message(category)
            await sio.emit('jarvis:error', {'category': category.value}, to=sid)
            await sio.emit('jarvis:response_clear', to=sid)
            await sio.emit('jarvis:response_chunk', {'text': fallback}, to=sid)
            await sio.emit('jarvis:response_end', to=sid)
            await sio.emit('jarvis:tts', {'text': fallback}, to=sid)
        finally:
            if sid in active_tasks and active_tasks[sid] == asyncio.current_task():
                logger.info("[Socket Trace] Task completed naturally. Removing from active_tasks for %s", sid)
                del active_tasks[sid]

    # Spawn the managed task
    def _task_done_callback(t: asyncio.Task):
        if t.cancelled():
            logger.error("[Socket Trace] _process task for %s was SILENTLY CANCELLED!", sid)
        elif t.exception():
            logger.error("[Socket Trace] _process task for %s raised UNHANDLED EXCEPTION: %s", sid, t.exception())
        else:
            logger.info("[Socket Trace] _process task for %s completed normally.", sid)

    task = asyncio.create_task(_process())
    task.add_done_callback(_task_done_callback)
    active_tasks[sid] = task


@sio.on('connect')
async def handle_connect(sid, environ):
    logger.info("[Socket] Client %s connected.", sid)
    
    # Generate greeting based on memory
    from app.services.sqlite_memory import get_all_facts
    from app.config import settings
    import asyncio
    
    facts = get_all_facts(settings.default_user_id)
    name = ""
    for fact in facts:
        if "name is" in fact.lower():
            name = fact.split("is")[-1].strip().title()
            break
            
    if name:
        greeting = f"Hello {name}, what is the question or what mood are you in?"
    else:
        greeting = "Hello, what is the question or what mood are you in?"
        
    async def _send_greeting():
        await asyncio.sleep(0.5) # Allow frontend initialization
        import uuid
        greeting_stream_id = str(uuid.uuid4())
        await sio.emit('jarvis:stream_start', {'stream_id': greeting_stream_id}, to=sid)
        await sio.emit('jarvis:response_chunk', {'text': greeting + " "}, to=sid)
        await sio.emit('jarvis:response_end', {'stream_id': greeting_stream_id}, to=sid)
        await sio.emit('jarvis:tts', {'text': greeting, 'stream_id': greeting_stream_id}, to=sid)
        
    asyncio.create_task(_send_greeting())


@sio.on('jarvis:cancel_task')
async def handle_cancel_task(sid):
    """Cancels the active LLM generation or tool execution task for this client."""
    logger.info("[Socket] Client %s requested task cancellation.", sid)
    if sid in active_tasks:
        active_tasks[sid].cancel()
        del active_tasks[sid]

@sio.on('disconnect')
async def handle_disconnect(sid):
    """Clean up session state when a client disconnects to prevent zombie tasks and memory leaks."""
    logger.info("[Socket] Client %s disconnected. Cleaning up.", sid)
    if sid in active_tasks:
        active_tasks[sid].cancel()
        del active_tasks[sid]
    last_transcripts.pop(sid, None)


# ── CORS Middleware ────────────────────────────────────────────────────────────
# Phase 1: Allow all origins for local development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Routers ────────────────────────────────────────────────────────────────────
app.include_router(chat_router, prefix="/api/v1")


# ── Root Health Check ─────────────────────────────────────────────────────────
@app.get(
    "/",
    tags=["Health"],
    summary="Root health check",
)
async def root() -> JSONResponse:
    """
    Simple liveness probe. Returns 200 if the server is running.
    Useful for container health checks and load balancer probes.
    """
    return JSONResponse(
        content={
            "status": "online",
            "message": "Jarvis is online and ready, Sir.",
            "version": "2.0.0",
            "docs": "/docs",
        }
    )


@app.get(
    "/health",
    tags=["Health"],
    summary="Detailed health check",
)
async def health() -> JSONResponse:
    """
    Returns application health status including configuration summary.
    Does NOT expose secrets — only non-sensitive metadata.
    """
    return JSONResponse(
        content={
            "status": "healthy",
            "model": settings.groq_model,
            "summary_threshold": settings.summary_threshold,
            "default_user_id": settings.default_user_id,
            "tools_configured": {
                "tavily_search": bool(settings.tavily_api_key),
                "openweather": bool(settings.openweather_api_key),
                "newsapi": bool(settings.newsapi_key),
                "alphavantage": bool(settings.alphavantage_api_key),
            }
        }
    )
