"""阶段 2 验收测试：MCPToolClient 与格式转换函数。"""

import asyncio
import sys
from pathlib import Path

import pytest
from mcp.types import CallToolResult, TextContent, Tool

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
