"""阶段 3 验收测试：ToolGuardHook 与 run_agent 的 Hook 集成。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.hooks import HookDecision, ToolGuardHook
from agent.loop import run_agent
from agent.mcp_client import MCPToolClient


class _FakeMessage:
    def __init__(self, content: str | None = None, tool_calls: list | None = None) -> None:
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls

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
        finish_reason = "tool_calls" if msg.tool_calls else "stop"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason=finish_reason)]
        )


def test_hook_allowlist_and_default_behavior() -> None:
    open_hook = ToolGuardHook()
    assert open_hook.on_pre_tool("anything", {}) == HookDecision(allowed=True)

    empty_hook = ToolGuardHook(allowed_tools=set())
    empty_decision = empty_hook.on_pre_tool("list_workspace_files", {})
    assert empty_decision.allowed is False
    assert "策略拦截" in empty_decision.reason

    strict_hook = ToolGuardHook(allowed_tools={"list_workspace_files"})
    assert strict_hook.on_pre_tool("list_workspace_files", {}).allowed is True
    assert strict_hook.on_pre_tool("read_workspace_file", {"path": "pricing.py"}).allowed is False


def test_run_agent_with_hook_records_ok_and_server_error() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        hook = ToolGuardHook()
        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[
                        _make_tool_call("c1", "read_workspace_file", '{"path": "pricing.py"}'),
                        _make_tool_call("c2", "read_workspace_file", '{"path": "../pyproject.toml"}'),
                    ]
                ),
                _FakeMessage(content="已检查。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-chat", mcp_client, "测试记录", hook=hook)
            assert ans == "已检查。"
            assert len(hook.records) == 2

            assert hook.records[0]["tool"] == "read_workspace_file"
            assert hook.records[0]["blocked"] is False
            assert hook.records[0]["is_error"] is False
            assert hook.records[0]["elapsed_ms"] >= 0

            assert hook.records[1]["tool"] == "read_workspace_file"
            assert hook.records[1]["blocked"] is False
            assert hook.records[1]["is_error"] is True
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_run_agent_with_hook_blocks_disallowed_tool_before_calling_server() -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        hook = ToolGuardHook(allowed_tools={"list_workspace_files"})
        called_on_server: list[str] = []

        original_call_tool = mcp_client.call_tool

        async def _spy_call_tool(name: str, arguments: dict) -> str:
            called_on_server.append(name)
            return await original_call_tool(name, arguments)

        mcp_client.call_tool = _spy_call_tool  # type: ignore[method-assign]

        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[
                        _make_tool_call("c1", "read_workspace_file", '{"path": "pricing.py"}')
                    ]
                ),
                _FakeMessage(content="该工具已被策略拦截。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-chat", mcp_client, "读 pricing.py", hook=hook)
            assert ans == "该工具已被策略拦截。"
            # 确认请求压根没有发给 MCP Server
            assert called_on_server == []
            assert len(hook.records) == 1
            assert hook.records[0]["blocked"] is True
            assert hook.records[0]["is_error"] is True
            assert hook.records[0]["elapsed_ms"] == 0.0
            tool_msg = llm.recorded_requests[1]["messages"][-1]
            assert "策略拦截" in tool_msg["content"]
        finally:
            await mcp_client.close()

    asyncio.run(_run())
