"""阶段 3 验收测试：ToolGuardHook 与 run_agent 的 Hook 集成。"""

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.hooks import HookDecision, ToolGuardHook, check_workspace_path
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
    # 阶段 3.5b：未传入白名单时必须默认拒绝（Deny-by-Default）
    default_hook = ToolGuardHook()
    default_decision = default_hook.on_pre_tool("anything", {})
    assert default_decision.allowed is False
    assert "策略拦截" in default_decision.reason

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
        hook = ToolGuardHook(allowed_tools={"read_workspace_file"})
        llm = _FakeLLMClient(
            [
                _FakeMessage(
                    tool_calls=[
                        _make_tool_call("c1", "read_workspace_file", '{"path": "pricing.py"}'),
                        _make_tool_call("c2", "read_workspace_file", '{"path": "missing.py"}'),
                    ]
                ),
                _FakeMessage(content="已检查。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-flash", mcp_client, "测试记录", hook=hook)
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


@pytest.mark.parametrize(
    "allowed_tool, path, reason",
    [
        ("list_workspace_files", "pricing.py", "不允许调用工具"),
        ("read_workspace_file", "../pyproject.toml", "路径超出工作区范围"),
        ("read_workspace_file", ".env", "禁止访问隐藏文件"),
    ],
)
def test_run_agent_blocks_before_calling_server(
    allowed_tool: str, path: str, reason: str
) -> None:
    async def _run() -> None:
        mcp_client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        hook = ToolGuardHook(allowed_tools={allowed_tool})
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
                        _make_tool_call("c1", "read_workspace_file", json.dumps({"path": path}))
                    ]
                ),
                _FakeMessage(content="该工具已被策略拦截。"),
            ]
        )
        try:
            await mcp_client.connect()
            ans = await run_agent(llm, "deepseek-flash", mcp_client, f"读 {path}", hook=hook)
            assert ans == "该工具已被策略拦截。"
            # 确认请求压根没有发给 MCP Server
            assert called_on_server == []
            assert len(hook.records) == 1
            assert hook.records[0]["blocked"] is True
            assert hook.records[0]["is_error"] is True
            assert hook.records[0]["elapsed_ms"] == 0.0
            tool_msg = llm.recorded_requests[1]["messages"][-1]
            assert reason in tool_msg["content"]
        finally:
            await mcp_client.close()

    asyncio.run(_run())


def test_check_workspace_path_blocks_escape_and_hidden() -> None:
    root = PROJECT_ROOT / "workspace"

    # 正常相对路径 -> 返回 None（放行）
    assert check_workspace_path("pricing.py", root) is None
    assert check_workspace_path("test_pricing.py", root) is None

    # 越界相对路径、绝对路径、隐藏文件、受限目录、空路径 -> 返回拦截原因字符串
    assert check_workspace_path("../pyproject.toml", root) is not None
    assert check_workspace_path("/etc/hosts", root) is not None
    assert check_workspace_path(".env", root) is not None
    assert check_workspace_path("__pycache__/pricing.pyc", root) is not None
    assert check_workspace_path("", root) is not None
    assert check_workspace_path(123, root) is not None


def test_redact_arguments_masks_sensitive_fields_without_changing_input():
    from agent.hooks import redact_arguments

    args = {"path": "pricing.py", "API_KEY": "fake", "access_token": "demo",
            "client_secret": "example", "password": "sample"}
    original = args.copy()
    assert redact_arguments(args) == {
        "path": "pricing.py",
        "API_KEY": "***",
        "access_token": "***",
        "client_secret": "***",
        "password": "***",
    }
    assert args == original


def test_hooks_redact_console_and_records_without_mutating_arguments(capsys):
    hook = ToolGuardHook(allowed_tools={"read_workspace_file"})
    args = {"path": "pricing.py", "API_KEY": "dummy-sensitive-value"}
    hook.on_pre_tool("read_workspace_file", args)
    hook.on_post_tool("read_workspace_file", args, "ok", 1.0)
    output = capsys.readouterr().out
    assert "dummy-sensitive-value" not in output
    assert "***" in output
    assert hook.records[0]["arguments"] == {"path": "pricing.py", "API_KEY": "***"}
    assert args["API_KEY"] == "dummy-sensitive-value"


def test_append_audit_log_preserves_each_record(tmp_path):
    from agent.hooks import append_audit_log

    path = tmp_path / "audit.jsonl"
    records = [{"path": "笔记.py", "blocked": False}, {"path": ".env", "blocked": True}]
    for record in records:
        append_audit_log(record, path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == records


def test_post_tool_persists_redacted_records(audit_log_path):
    hook = ToolGuardHook(allowed_tools={"read_workspace_file"})
    for path in ("笔记.py", ".env"):
        args = {"path": path, "password": "dummy-sensitive-value"}
        decision = hook.on_pre_tool("read_workspace_file", args)
        hook.on_post_tool("read_workspace_file", args, decision.reason, 0, not decision.allowed)

    text = audit_log_path.read_text(encoding="utf-8")
    assert "笔记.py" in text
    assert "dummy-sensitive-value" not in text
    records = [json.loads(line) for line in text.splitlines()]
    assert records == hook.records
    assert [r["blocked"] for r in records] == [False, True]
    assert all(r["arguments"]["password"] == "***" for r in records)


def test_nested_dict_redaction(audit_log_path, capsys):
    hook = ToolGuardHook({"read_workspace_file"})
    args = {"path": "pricing.py", "config": {"auth": {"password": "fake-pass"},
            "timeout": 30}, "secret": {"name": "fake-name"}}
    hook.on_pre_tool("read_workspace_file", args)
    hook.on_post_tool("read_workspace_file", args, "ok", 1)
    text = audit_log_path.read_text(encoding="utf-8")
    output = capsys.readouterr().out
    for value in ("fake-pass", "fake-name"):
        assert value not in output and value not in text
    assert json.loads(text)["arguments"] == {
        "path": "pricing.py", "config": {"auth": {"password": "***"}, "timeout": 30},
        "secret": "***",
    }
    assert args["config"]["auth"]["password"] == "fake-pass"


def test_redact_mixed_list():
    from agent.hooks import redact_arguments

    args = {"users": [{"password": "demo", "name": "张三"}, 1, None]}
    assert redact_arguments(args) == {"users": [{"password": "***", "name": "张三"}, 1, None]}
    assert args["users"][0]["password"] == "demo"


def test_nested_lists_redacted_in_logs(audit_log_path, capsys):
    hook = ToolGuardHook({"read_workspace_file"})
    args = {"path": "pricing.py", "config": {"users": [[{"password": "demo-value", "age": 20}]]}}
    hook.on_pre_tool("read_workspace_file", args)
    hook.on_post_tool("read_workspace_file", args, "ok", 1)
    assert "demo-value" not in capsys.readouterr().out
    logged = json.loads(audit_log_path.read_text(encoding="utf-8"))
    assert logged["arguments"]["config"]["users"] == [[{"password": "***", "age": 20}]]
    assert args["config"]["users"][0][0]["password"] == "demo-value"
