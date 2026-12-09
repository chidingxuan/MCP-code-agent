import asyncio
import os
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agent.loop import run_agent
from agent.mcp_client import MCPToolClient

async def main() -> None:
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")

    if not api_key:
        raise RuntimeError("请先在 .env 中配置 DEEPSEEK_API_KEY")

    llm_client = AsyncOpenAI(
        api_key= api_key,
        base_url= base_url,
    )

    mcp_client = MCPToolClient("servers/workspace_server.py")

    try:
        await mcp_client.connect()
        while True:
            question = input("\n你： ").strip()
            if not question:
                continue
            elif question in {"/exit", "quit"}:
                break
            answer = await run_agent(llm_client, model, mcp_client, question)
            print("\nAgent:",answer)
    finally:
        await mcp_client.close()
        await llm_client.close()

if __name__ == "__main__":
    asyncio.run(main())

