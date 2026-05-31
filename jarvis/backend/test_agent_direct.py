"""
Deep diagnostic test for astream_events token extraction.
Dumps all event data to understand why tokens aren't captured.
"""
import asyncio
import sys
import os
import time
import json

sys.path.insert(0, os.path.dirname(__file__))

async def main():
    print("=== astream_events Deep Diagnostic ===", flush=True)
    
    from app.agent.jarvis_agent import jarvis_agent
    from langchain_core.messages import HumanMessage
    
    # Test with simple hello — should NOT trigger tools
    state_input = {
        "messages": [HumanMessage(content="hello, how are you?")],
        "tools_used": [],
        "user_id": "default_user",
    }
    
    print("\n--- Test: 'hello, how are you?' via astream_events ---", flush=True)
    t0 = time.time()
    event_count = 0
    stream_events = []
    all_token_content = ""
    
    async for event in jarvis_agent.astream_events(state_input, version="v2"):
        event_count += 1
        kind = event["event"]
        name = event.get("name", "?")
        
        if kind == "on_chat_model_stream":
            chunk = event["data"]["chunk"]
            content = chunk.content
            tool_chunks = getattr(chunk, "tool_call_chunks", [])
            print(f"  STREAM #{event_count}: content={repr(content)} type={type(content).__name__} tool_chunks={len(tool_chunks)}", flush=True)
            if content and isinstance(content, str):
                all_token_content += content
            elif content and isinstance(content, list):
                print(f"    LIST content: {content}", flush=True)
                for item in content:
                    if isinstance(item, dict) and item.get("type") == "text":
                        all_token_content += item.get("text", "")
        else:
            print(f"  Event #{event_count}: {kind} | name={name}", flush=True)
            # Show data keys for non-stream events
            data_keys = list(event.get("data", {}).keys()) if isinstance(event.get("data"), dict) else str(type(event.get("data")))
            print(f"    data keys: {data_keys}", flush=True)
    
    elapsed = time.time() - t0
    print(f"\n--- Results ---", flush=True)
    print(f"Total events: {event_count}", flush=True)
    print(f"Elapsed: {elapsed:.2f}s", flush=True)
    print(f"Extracted tokens: '{all_token_content}'", flush=True)
    
    # Also test ainvoke for comparison
    print(f"\n--- Comparison: ainvoke ---", flush=True)
    state_input2 = {
        "messages": [HumanMessage(content="hello, how are you?")],
        "tools_used": [],
        "user_id": "default_user",
    }
    result = await jarvis_agent.ainvoke(state_input2)
    last = result["messages"][-1]
    print(f"ainvoke result: {last.content[:200]}", flush=True)
    
    print("\n=== Done ===", flush=True)

if __name__ == "__main__":
    asyncio.run(main())
