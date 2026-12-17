"""阶段 2 验收测试：run_agent 主循环（搭配真实 MCP Server，仅在测试中模拟 LLM 响应避免消耗 API 额度）。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.loop import (
    MaxStepsExceeded,
    ModelOutputTruncated,
    RunUsage,
    TokenBudgetExceeded,
    TokenUsageUnavailable,
    TooManyToolCalls,
    run_agent,
)
from agent.mcp_client import MCPToolClient


def test_run_usage_accumulates_two_responses_for_one_question():
    usage = RunUsage()
    usage.add(prompt_tokens=120, completion_tokens=30)
    usage.add(prompt_tokens=350, completion_tokens=50)

    assert usage.requests == 2
    assert usage.prompt_tokens == 470
    assert usage.completion_tokens == 80
    assert usage.prompt_tokens + usage.completion_tokens == 550

    next_question = RunUsage()
    assert (next_question.requests, next_question.prompt_tokens, next_question.completion_tokens) == (0, 0, 0)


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


@pytest.fixture
def observed_usage(monkeypatch):
    """记录主循环新建的统计对象，不改变 run_agent 的返回值。"""
    instances = []

    class ObservedUsage(RunUsage):
        def __init__(self):
            super().__init__()
            instances.append(self)

    monkeypatch.setattr("agent.loop.RunUsage", ObservedUsage)
    return instances


def _reply_with_usage(message, counts):
    usage = None
    if counts is not None:
        usage = SimpleNamespace(prompt_tokens=counts[0], completion_tokens=counts[1])
    choice = SimpleNamespace(message=message, finish_reason=message.finish_reason)
    return SimpleNamespace(choices=[choice], usage=usage)


@pytest.mark.parametrize("first_counts, expected", [
    ((120, 30), RunUsage(2, 470, 80)),
    ((0, 0), RunUsage(2, 350, 50)),
    (None, RunUsage(2, 350, 50, usage_incomplete=True)),
])
def test_run_agent_usage_per_question(observed_usage, first_counts, expected):
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    server.call_tool.return_value = "pricing.py"
    request = _FakeMessage(tool_calls=[_make_tool_call("c1", "list_workspace_files", "{}")])
    answer = _FakeMessage(content="pricing.py")
    model.chat.completions.create.side_effect = [
        _reply_with_usage(request, first_counts),
        _reply_with_usage(answer, (350, 50)),
        _reply_with_usage(answer, (10, 5)),
    ]

    async def ask_twice():
        await run_agent(model, "deepseek-flash", server, "有哪些文件？")
        await run_agent(model, "deepseek-flash", server, "再说一遍文件名")

    asyncio.run(ask_twice())
    first, second = observed_usage
    assert vars(first) == vars(expected)
    assert vars(second) == vars(RunUsage(1, 10, 5))


def test_run_agent_usage_before_truncation(observed_usage):
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    model.chat.completions.create.return_value = _reply_with_usage(
        _FakeMessage(finish_reason="length"), (120, 30)
    )
    with pytest.raises(ModelOutputTruncated):
        asyncio.run(run_agent(model, "deepseek-flash", server, "查看文件"))
    assert vars(observed_usage[0]) == vars(RunUsage(1, 120, 30))


@pytest.mark.parametrize("counts", [None, (None, 5), (10, None)])
def test_budget_stops_before_tool_when_usage_is_incomplete(counts):
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    request = _FakeMessage(tool_calls=[_make_tool_call("c1", "list_workspace_files", "{}")])
    model.chat.completions.create.side_effect = [
        _reply_with_usage(request, counts),
        _reply_with_usage(_FakeMessage(content="不应继续"), (10, 5)),
    ]

    with pytest.raises(TokenUsageUnavailable, match="用量"):
        asyncio.run(run_agent(model, "deepseek-flash", server, "列出文件", max_total_tokens=500))
    server.call_tool.assert_not_awaited()
    model.chat.completions.create.assert_awaited_once()


def test_budget_accepts_explicit_zero_usage():
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    model.chat.completions.create.return_value = _reply_with_usage(
        _FakeMessage(content="完成"), (0, 0)
    )
    answer = asyncio.run(run_agent(model, "deepseek-flash", server, "你好", max_total_tokens=500))
    assert answer == "完成"


@pytest.mark.parametrize("limit", [0, -1])
def test_invalid_budget_rejected_before_any_request(limit):
    model, server = AsyncMock(), AsyncMock()
    with pytest.raises(ValueError, match="max_total_tokens"):
        asyncio.run(run_agent(model, "deepseek-flash", server, "你好", max_total_tokens=limit))
    server.list_openai_tools.assert_not_awaited()
    model.chat.completions.create.assert_not_awaited()


@pytest.mark.parametrize("limit", [500, 550])
def test_token_budget_stops_before_second_tool(limit):
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    server.call_tool.return_value = "pricing.py"
    first = _FakeMessage(tool_calls=[_make_tool_call("c1", "list_workspace_files", "{}")])
    second = _FakeMessage(tool_calls=[
        _make_tool_call("c2", "read_workspace_file", '{"path": "pricing.py"}')
    ])
    model.chat.completions.create.side_effect = [
        _reply_with_usage(first, (120, 30)),
        _reply_with_usage(second, (350, 50)),
    ]

    with pytest.raises(TokenBudgetExceeded):
        asyncio.run(run_agent(model, "deepseek-flash", server, "查看项目", max_total_tokens=limit))
    assert model.chat.completions.create.await_count == 2
    server.call_tool.assert_awaited_once_with("list_workspace_files", {})


@pytest.mark.parametrize("limit", [150, 151, None])
def test_token_budget_allows_answer_at_or_below_limit(limit):
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    model.chat.completions.create.return_value = _reply_with_usage(
        _FakeMessage(content="完成"), (120, 30)
    )
    answer = asyncio.run(run_agent(model, "deepseek-flash", server, "你好", max_total_tokens=limit))
    assert answer == "完成"


def test_token_budget_rejects_over_limit_final_answer():
    model, server = AsyncMock(), AsyncMock()
    server.list_openai_tools.return_value = []
    model.chat.completions.create.return_value = _reply_with_usage(
        _FakeMessage(content="已超限"), (120, 30)
    )
    with pytest.raises(TokenBudgetExceeded):
        asyncio.run(run_agent(model, "deepseek-flash", server, "你好", max_total_tokens=149))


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
            ans = await run_agent(llm, "deepseek-flash", mcp_client, "你好")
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
            ans = await run_agent(llm, "deepseek-flash", mcp_client, "查看 pricing.py")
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
            ans = await run_agent(llm, "deepseek-flash", mcp_client, "测试坏参数")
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
            with pytest.raises(MaxStepsExceeded, match="最大步骤数"):
                await run_agent(llm, "deepseek-flash", mcp_client, "无限循环测试", max_steps=2)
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
            with pytest.raises(ModelOutputTruncated, match="max_tokens"):
                await run_agent(
                    llm, "deepseek-flash", mcp_client, "输出截断测试", max_tokens=256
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
            with pytest.raises(TooManyToolCalls, match="超过上限"):
                await run_agent(
                    llm,
                    "deepseek-flash",
                    mcp_client,
                    "工具风暴测试",
                    max_tool_calls_per_step=2,
                )
            # 超限时应当在执行任何工具前就被拦截
            assert called == []
        finally:
            await mcp_client.close()

    asyncio.run(_run())
