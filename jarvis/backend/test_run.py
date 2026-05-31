import asyncio
from app.agent.jarvis_agent import jarvis_agent
from langchain_core.messages import HumanMessage

async def main():
    state_input = {
        "messages": [HumanMessage(content="Hello Jarvis, what's the current gold price?")],
        "tools_used": [],
        "user_id": "default_user"
    }
    try:
        final_state = await jarvis_agent.ainvoke(state_input)
        print(final_state)
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
