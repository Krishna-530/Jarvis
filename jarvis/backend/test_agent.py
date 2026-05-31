import asyncio
from langchain_core.messages import HumanMessage
from app.config import settings
from app.agent.jarvis_agent import jarvis_agent

async def main():
    state_input = {
        "messages": [HumanMessage(content="Hello Jarvis")],
        "tools_used": [],
        "user_id": settings.default_user_id
    }
    try:
        final_state = await jarvis_agent.ainvoke(state_input)
        print("Success:", final_state)
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    asyncio.run(main())
