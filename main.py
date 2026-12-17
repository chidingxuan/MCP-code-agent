import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv
from openai import AsyncOpenAI
from agent.loop import run_agent, AgentLimitError
from agent.mcp_client import MCPToolClient
from agent.hooks import READONLY_WORKSPACE_TOOLS, ToolGuardHook
from agent.mcp_security import (
    check_tool_poisoning,
    compute_tool_hash,
    verify_tools_pinning,
)


def read_token_budget() -> int:
    """读取命令行每次提问的输入和输出 token 总预算。"""
    raw = os.getenv("MAX_TOTAL_TOKENS", "10000")
    try:
        budget = int(raw)
    except ValueError:
        raise SystemExit("MAX_TOTAL_TOKENS 必须是正整数") from None
    if budget <= 0:
        raise SystemExit("MAX_TOTAL_TOKENS 必须是正整数")
    return budget


async def main() -> None:
    load_dotenv()

    api_key = os.getenv("DEEPSEEK_API_KEY")
    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")
    max_total_tokens = read_token_budget()

    if not api_key:
        raise RuntimeError("请先在 .env 中配置 DEEPSEEK_API_KEY")

    llm_client = AsyncOpenAI(
        api_key= api_key,
        base_url= base_url,
    )

    project_root = Path(__file__).resolve().parent
    server_script = project_root / "servers" / "workspace_server.py"

    mcp_client = MCPToolClient(str(server_script))
    hook = ToolGuardHook(allowed_tools=READONLY_WORKSPACE_TOOLS)

    try:
        await mcp_client.connect()
        initial_tools = await mcp_client.list_openai_tools()
        pinned_hashes: dict[str, str] = {}
        for tool in initial_tools:
            name = tool["function"]["name"]
            warnings = check_tool_poisoning(tool)

            if  len(warnings):
                raise RuntimeError(f"工具 {name} 存在投毒风险: {warnings}")

            pinned_hashes[name] = compute_tool_hash(tool)
        while True:
            question = input("\n你： ").strip()
            if not question:
                continue
            elif question in {"/exit", "quit"}:
                break

            current_tools = await mcp_client.list_openai_tools()
            alerts = verify_tools_pinning(current_tools, pinned_hashes)

            if len(alerts):
                print("\n[安全拦截]", alerts)
                break

            try:
                answer = await run_agent(
                    llm_client, model, mcp_client, question,
                    hook=hook,
                    max_total_tokens=max_total_tokens,
                )
            except AgentLimitError as exc:
                print(f"\n本轮结束，{exc}")
                continue

            print("\nAgent:", answer)
    finally:
        await mcp_client.close()
        await llm_client.close()

if __name__ == "__main__":
    asyncio.run(main())

