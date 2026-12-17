"""命令行交互测试，模拟用户输入和外部服务。"""

import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main as cli
from agent.loop import MaxStepsExceeded, ModelOutputTruncated, TooManyToolCalls, run_agent


@pytest.fixture
def cli_session(monkeypatch):
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "offline-test")
    monkeypatch.delenv("MAX_TOTAL_TOKENS", raising=False)
    model = AsyncMock()
    server = AsyncMock()
    server.list_openai_tools.return_value = []
    monkeypatch.setattr(cli, "AsyncOpenAI", lambda **kwargs: model)
    monkeypatch.setattr(cli, "MCPToolClient", lambda script: server)
    questions = iter(["检查整个项目", "列出文件", "/exit"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(questions))
    run = AsyncMock()
    monkeypatch.setattr(cli, "run_agent", run)
    return run, server, model


@pytest.mark.parametrize("setting, expected", [(None, 10_000), ("500", 500)])
def test_cli_passes_budget_for_each_question(cli_session, monkeypatch, setting, expected):
    run, _, _ = cli_session
    if setting is not None:
        monkeypatch.setenv("MAX_TOTAL_TOKENS", setting)
    run.return_value = "完成"
    asyncio.run(cli.main())
    assert [call.kwargs["max_total_tokens"] for call in run.await_args_list] == [expected, expected]


@pytest.mark.parametrize("setting", ["", "abc", "0", "-1"])
def test_invalid_cli_budget_stops_before_connect(cli_session, monkeypatch, setting):
    run, server, _ = cli_session
    monkeypatch.setenv("MAX_TOTAL_TOKENS", setting)
    with pytest.raises(SystemExit, match="MAX_TOTAL_TOKENS"):
        asyncio.run(cli.main())
    server.connect.assert_not_awaited()
    run.assert_not_awaited()


def test_cli_recovers_after_missing_usage(cli_session, monkeypatch, capsys):
    _, server, model = cli_session
    monkeypatch.setattr(cli, "run_agent", run_agent)

    def response(text, usage):
        message = SimpleNamespace(content=text, tool_calls=[])
        choice = SimpleNamespace(message=message, finish_reason="stop")
        return SimpleNamespace(choices=[choice], usage=usage)

    model.chat.completions.create.side_effect = [
        response("第一问回答", None),
        response("第二问回答", SimpleNamespace(prompt_tokens=100, completion_tokens=20)),
    ]
    asyncio.run(cli.main())
    output = capsys.readouterr().out
    assert "用量" in output and "第一问回答" not in output
    assert "第二问回答" in output
    server.connect.assert_awaited_once()


@pytest.mark.parametrize("error", [
    MaxStepsExceeded("达到最大步骤数，Agent 尚未完成回答"),
    ModelOutputTruncated("模型输出达到 max_tokens 上限，已被截断"),
    TooManyToolCalls("单步工具调用数 (5) 超过上限 (4)"),
], ids=["step-limit", "truncation", "tool-limit"])
def test_cli_accepts_next_question_after_limit(cli_session, capsys, error):
    run, server, model = cli_session
    run.side_effect = [error, "pricing.py"]
    asyncio.run(cli.main())

    assert [call.args[3] for call in run.await_args_list] == ["检查整个项目", "列出文件"]
    output = capsys.readouterr().out
    assert str(error) in output and "pricing.py" in output
    server.connect.assert_awaited_once()
    server.close.assert_awaited_once()
    model.close.assert_awaited_once()


def test_cli_does_not_swallow_unrelated_runtime_errors(cli_session):
    run, _, _ = cli_session
    run.side_effect = RuntimeError("其他故障")
    with pytest.raises(RuntimeError, match="其他故障"):
        asyncio.run(cli.main())


def test_cli_starts_workspace_server_from_another_directory(monkeypatch, tmp_path):
    """从空目录启动真实 MCP 服务，进入输入循环就退出，不调用在线模型。"""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "offline-test")
    monkeypatch.delenv("MAX_TOTAL_TOKENS", raising=False)
    model = AsyncMock()
    monkeypatch.setattr(cli, "AsyncOpenAI", lambda **kwargs: model)
    monkeypatch.setattr("builtins.input", lambda prompt: "/exit")

    asyncio.run(cli.main())
    model.chat.completions.create.assert_not_awaited()
    model.close.assert_awaited_once()
