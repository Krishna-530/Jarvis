import httpx
import asyncio

async def test_chat():
    url = "http://127.0.0.1:8000/api/v1/chat"
    payload = {
        "user_id": "test_user",
        "message": "Hello Jarvis, what's the gold price?"
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.post(url, json=payload)
            print(f"Status Code: {response.status_code}")
            print(f"Response: {response.json()}")
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_chat())
