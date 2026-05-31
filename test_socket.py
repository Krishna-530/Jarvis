import socketio
import asyncio

sio = socketio.AsyncClient()
received_events = []

@sio.on('connect')
async def on_connect():
    print("Connected", flush=True)

@sio.on('jarvis:thinking')
async def on_thinking():
    print("jarvis:thinking", flush=True)

@sio.on('jarvis:stream_start')
async def on_stream_start(*args):
    print(f"jarvis:stream_start {args}", flush=True)
    received_events.append(('stream_start', args))

@sio.on('jarvis:response_token')
async def on_token(*args):
    print(f"TOKEN: {args}", flush=True)
    received_events.append(('token', args))

@sio.on('jarvis:response_chunk')
async def on_chunk(*args):
    print(f"CHUNK: {args}", flush=True)

@sio.on('jarvis:response_end')
async def on_end(*args):
    print(f"jarvis:response_end {args}", flush=True)
    received_events.append(('end', args))

@sio.on('jarvis:tts')
async def on_tts(*args):
    print(f"TTS: {args}", flush=True)

@sio.on('jarvis:error')
async def on_error(*args):
    print(f"ERROR: {args}", flush=True)

@sio.on('jarvis:status')
async def on_status(*args):
    print(f"STATUS: {args}", flush=True)

@sio.on('jarvis:transcript')
async def on_transcript(*args):
    print(f"TRANSCRIPT: {args}", flush=True)

async def main():
    # Connect to the ISOLATED server on port 8001 (no Tauri interference)
    await sio.connect('http://localhost:8001')
    await asyncio.sleep(1)  # Wait for greeting
    
    print("\n=== Sending: 'tell me a joke' ===", flush=True)
    received_events.clear()
    await sio.emit('jarvis:client_transcript', {'text': 'tell me a joke'})

    for i in range(35):
        await asyncio.sleep(1)
        tokens = [e for e in received_events if e[0] == 'token']
        ends = [e for e in received_events if e[0] == 'end']
        print(f"  [{i+1}s] tokens={len(tokens)} ends={len(ends)}", flush=True)
        if ends and tokens:
            print("SUCCESS - got response!", flush=True)
            break

    print(f"\nFinal events: {received_events}", flush=True)
    await sio.disconnect()

if __name__ == '__main__':
    asyncio.run(main())
