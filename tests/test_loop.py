"""阶段 2 验收测试：run_agent 主循环（搭配真实 MCP Server，仅在测试中模拟 LLM 响应避免消耗 API 额度）。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.loop import run_agent
from agent.mcp_client import MCPToolClient


class _FakeMessage:
    def __init__(
        self,
        content: str | None = None,
        tool_calls: list | None = None,
        finish_reason: str | None = None,
    ) -> None:
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls
        self.finish_reason = finish_reason or ("tool_calls" if tool_calls else "stop")

    def model_dump(self, exclude_none: bool = True) -> dict:
        data: dict = {"role": self.role}
        if self.content is not None or not exclude_none:
            data["content"] = self.content
        if self.tool_calls is not None or not exclude_none:
            data["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {"name": c.function.name, "arguments": c.function.arguments},
                }
                for c in (self.tool_calls or [])
            ]
        return data


def _make_tool_call(call_id: str, name: str, arguments: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=call_id,
        type="function",
        function=SimpleNamespace(name=name, arguments=arguments),
    )


class _FakeLLMClient:
    """按预设顺序返回响应，并记录每次发给模型的 messages 和 tools。"""

    def __init__(self, responses: list[_FakeMessage]) -> None:
        self._responses = list(responses)
        self.recorded_requests: list[dict] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(
        self,
        *,
        model: str,
        messages: list[dict],
        tools: list[dict],
        max_tokens: int | None = None,
    ):
        self.recorded_requests.append(
            {
                "model": model,
                "messages": [m.copy() for m in messages],
                "tools": tools,
                "max_tokens": max_tokens,
            }
        )
        msg = self._responses.pop(0)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason=msg.finish_reason)]
        )


def test_run_agent_direct_answer() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        llm = _FakeLLMClient([_FakeMessage(content="你好，我可以帮你查看工作区代码。")])
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-chat", mcp_client, "你好")
            assert ans == "你好，我可以帮你查看工作区代码。"
            assert len(llm.recorded_requests) == 1
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_calls_real_mcp_server_and_returns_answer() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[
                        _make_tool_call("call_1", "read_workspace_file", '{"path": "pricing.py"}')
                    ]
                ),
                _FakeMessage(content="pricing.py 定义了 calculate_discount 函数。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-chat", mcp_client, "查看 pricing.py")
            assert "calculate_discount" in ans
            assert len(llm.recorded_requests) == 2
            second_messages = llm.recorded_requests[1]["messages"]
            tool_msg = second_messages[-1]
            assert tool_msg["role"] == "tool"
            assert tool_msg["tool_call_id"] == "call_1"
            assert "def calculate_discount" in tool_msg["content"]
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_handles_invalid_json_arguments() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[_make_tool_call("call_bad", "read_workspace_file", "{bad json")]
                ),
                _FakeMessage(content="参数格式有误，我重新确认一下。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-chat", mcp_client, "测试坏参数")
            assert ans == "参数格式有误，我重新确认一下。"
            tool_msg = llm.recorded_requests[1]["messages"][-1]
            assert "有效的 JSON 对象" in tool_msg["content"]
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_respects_max_steps() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[_make_tool_call("c1", "list_workspace_files", "{}")]
                ),
                _FakeMessage(
                    tool_calls=[_make_tool_call("c2", "list_workspace_files", "{}")]
                ),
            ]
        )
        try:
            await mcp_client.connect()
            with pytest.raises(RuntimeError, match="最大步骤数"):
                await run_agent(llm, "deepseek-chat", mcp_client, "无限循环测试", max_steps=2)
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_passes_max_tokens_and_rejects_length_truncation() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        llm = _FakeLLMClient(
            [_FakeMessage(content="被截断的一半回答...", finish_reason="length")]
        )
        try:
            await mcp_client.connect()
            with pytest.raises(RuntimeError, match="max_tokens"):
                await run_agent(
                    llm, "deepseek-chat", mcp_client, "输出截断测试", max_tokens=256
                )
            assert llm.recorded_requests[0]["max_tokens"] == 256
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_rejects_too_many_tool_calls_per_step() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        called: list[str] = []
        original_call_tool = mcp_client.call_tool

        async def _spy_call_tool(name: str, arguments: dict) -> str:
            called.append(name)
            return await original_call_tool(name, arguments)

        mcp_client.call_tool = _spy_call_tool  # type: ignore[method-assign]

        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[
                        _make_tool_call("c1", "list_workspace_files", "{}"),
                        _make_tool_call("c2", "list_workspace_files", "{}"),
                        _make_tool_call("c3", "list_workspace_files", "{}"),
                    ]
                )
            ]
        )
        try:
            await mcp_client.connect()
            with pytest.raises(RuntimeError, match="超过上限"):
                await run_agent(
                    llm,
                    "deepseek-chat",
                    mcp_client,
                    "工具风暴测试",
                    max_tool_calls_per_step=2,
                )
            # 超限时应当在执行任何工具前就被拦截
            assert called == []
        finally:
            await mcp_client.close()

    asyncio.run(_run())
