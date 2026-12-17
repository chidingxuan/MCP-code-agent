"""阶段 2 验收测试：MCPToolClient 与格式转换函数。"""

import asyncio
import sys
from pathlib import Path

import pytest
from mcp import MCPError
from mcp.types import REQUEST_TIMEOUT, CallToolResult, TextContent, Tool

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from agent.mcp_client import (
    MCPToolClient,
    format_tool_result,
    mcp_tool_to_openai_schema,
)


def test_mcp_tool_to_openai_schema_basic_and_none_description() -> None:
    tool = Tool(
        name="demo_tool",
        description=None,
        input_schema={"type": "object", "properties": {"x": {"type": "string"}}},
    )
    converted = mcp_tool_to_openai_schema(tool)
    assert converted == {
        "type": "function",
        "function": {
            "name": "demo_tool",
            "description": "",
            "parameters": {"type": "object", "properties": {"x": {"type": "string"}}},
        },
    }


def test_format_tool_result_normal_and_error() -> None:
    ok_res = CallToolResult(
        content=[
            TextContent(type="text", text="pricing.py"),
            TextContent(type="text", text="test_pricing.py"),
        ],
        is_error=False,
    )
    assert format_tool_result(ok_res) == "pricing.py\ntest_pricing.py"

    err_res = CallToolResult(
        content=[TextContent(type="text", text="路径超出工作区范围")],
        is_error=True,
    )
    assert format_tool_result(err_res) == "工具执行失败：路径超出工作区范围"


def test_format_tool_result_truncates_oversize_output() -> None:
    huge = CallToolResult(
        content=[TextContent(type="text", text="A" * 50_000)],
        is_error=False,
    )
    formatted = format_tool_result(huge)
    assert len(formatted) <= 10_000
    assert "输出已截断" in formatted

    huge_err = CallToolResult(
        content=[TextContent(type="text", text="E" * 20_000)],
        is_error=True,
    )
    formatted_err = format_tool_result(huge_err)
    assert formatted_err.startswith("工具执行失败：")
    assert len(formatted_err) <= 10_000
    assert "输出已截断" in formatted_err


def test_format_tool_result_respects_tiny_max_chars() -> None:
    sample = CallToolResult(
        content=[TextContent(type="text", text="A" * 50)],
        is_error=False,
    )
    assert len(format_tool_result(sample, max_chars=5)) <= 5
    assert format_tool_result(sample, max_chars=0) == ""


def test_mcp_tool_client_raises_before_connect() -> None:
    async def _run() -> None:
        client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        with pytest.raises(RuntimeError):
            await client.list_openai_tools()
        with pytest.raises(RuntimeError):
            await client.call_tool("list_workspace_files", {})

    asyncio.run(_run())


def test_mcp_tool_client_end_to_end() -> None:
    async def _run() -> None:
        client = MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"))
        try:
            await client.connect()
            tools = await client.list_openai_tools()
            assert isinstance(tools, list)
            names = {item["function"]["name"] for item in tools}
            assert names == {"list_workspace_files", "read_workspace_file"}

            content = await client.call_tool("read_workspace_file", {"path": "pricing.py"})
            assert "calculate_discount" in content

            blocked = await client.call_tool(
                "read_workspace_file", {"path": "../pyproject.toml"}
            )
            assert blocked.startswith("工具执行失败：")
        finally:
            await client.close()

        assert client.session is None

    asyncio.run(_run())


def test_mcp_tool_client_rejects_invalid_timeout() -> None:
    with pytest.raises(ValueError):
        MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"), timeout_seconds=0)
    with pytest.raises(ValueError):
        MCPToolClient(str(PROJECT_ROOT / "servers" / "workspace_server.py"), timeout_seconds=-1.0)


def test_mcp_tool_client_call_tool_times_out() -> None:
    class _SlowSession:
        async def call_tool(self, name: str, arguments: dict, read_timeout_seconds: float | None = None):
            await asyncio.sleep(5)

    class _ReadTimeoutSession:
        async def call_tool(self, name: str, arguments: dict, read_timeout_seconds: float | None = None):
            raise MCPError(REQUEST_TIMEOUT, "Timed out while waiting for response")

    async def _run() -> None:
        client = MCPToolClient(
            str(PROJECT_ROOT / "servers" / "workspace_server.py"),
            timeout_seconds=0.05,
        )

        # 场景 1：外层 asyncio.wait_for 命中整次调用超时
        client.session = _SlowSession()  # type: ignore[assignment]
        res1 = await client.call_tool("slow_tool", {})
        assert res1.startswith("工具执行失败：")
        assert "超时" in res1

        # 场景 2：MCP SDK 底层 read_timeout_seconds 命中抛出 MCPError(-32001)
        client.session = _ReadTimeoutSession()  # type: ignore[assignment]
        res2 = await client.call_tool("slow_tool", {})
        assert res2.startswith("工具执行失败：")
        assert "超时" in res2

    asyncio.run(_run())
