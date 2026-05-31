# Project Jarvis

## Overview
Project Jarvis is an advanced, AI-powered assistant featuring a robust backend with integrated memory, voice processing, and custom tools. It connects to a sleek Next.js frontend for real-time interaction, allowing users to seamlessly engage through voice and text commands while tracking state.

## Current Status: **PENDING**

## What Has Been Completed So Far:
- **Project Structure**: Set up the main repository separating frontend and backend directories.
- **Backend Infrastructure**: 
  - Set up an agent (`safe_llm_node.py`, `circuit_breaker.py`, `tool_registry.py`).
  - Added specific tools for the agent (`memory_tool.py`, `weather_tool.py`).
  - Set up SQLite memory storage (`sqlite_memory.py`).
  - Created voice processing modules (`passive_listener.py`, `transcriber.py`, `state_machine.py`).
- **Frontend Infrastructure**: 
  - Next.js application framework (`_app.js`, `next.config.mjs`).
  - React components to display interactions (`ResponseDisplay.js`, `SpeechConfirm.js`).
- **Workspace Cleanup**:
  - Automatically cleaned up all unnecessary cache, log, and temp files (`__pycache__`, `.pyc`, etc.) so the project only contains functional source code.

## Pending Tasks:
- *To be determined based on user requirements.*
