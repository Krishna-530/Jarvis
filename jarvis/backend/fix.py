with open("app/main.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

new_lines = []
skip = False
for line in lines:
    if "logger.info(\"[Socket] Agent response: %s\", response_text[:120])" in line:
        new_lines.append(line)
        new_lines.append("\n            # --- Stream response text to UI ---\n")
        new_lines.append("            await sio.emit('jarvis:response_clear', to=sid)\n")
        new_lines.append("            for word in response_text.split(\" \"):\n")
        new_lines.append("                await sio.emit('jarvis:response_chunk', {'text': word + \" \"}, to=sid)\n")
        new_lines.append("                await asyncio.sleep(0.08)\n")
        new_lines.append("            await sio.emit('jarvis:response_end', to=sid)\n")
        new_lines.append("\n            # --- Emit TTS event so frontend speaks it ---\n")
        new_lines.append("            await sio.emit('jarvis:tts', {'text': response_text}, to=sid)\n")
        new_lines.append("\n        except Exception as exc:\n")
        new_lines.append("            logger.error(\"[Socket] Error processing transcript: %s\", exc)\n")
        new_lines.append("            fallback = \"I ran into an issue connecting to my tools. Please try again.\"\n")
        new_lines.append("            await sio.emit('jarvis:error', to=sid)\n")
        new_lines.append("            await sio.emit('jarvis:response_clear', to=sid)\n")
        new_lines.append("            await sio.emit('jarvis:response_chunk', {'text': fallback}, to=sid)\n")
        new_lines.append("            await sio.emit('jarvis:response_end', to=sid)\n")
        new_lines.append("            await sio.emit('jarvis:tts', {'text': fallback}, to=sid)\n")
        new_lines.append("\n    asyncio.create_task(_process())\n")
        skip = True
    elif skip and "# ── CORS Middleware" in line:
        skip = False
        new_lines.append("\n\n" + line)
    elif not skip:
        new_lines.append(line)

with open("app/main.py", "w", encoding="utf-8") as f:
    f.writelines(new_lines)
