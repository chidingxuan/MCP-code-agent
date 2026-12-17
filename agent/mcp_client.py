from mcp.types import REQUEST_TIMEOUT, CallToolResult, TextContent, Tool
import asyncio
import sys
from mcp import ClientSession, MCPError, StdioServerParameters
from mcp.client.stdio import stdio_client
from contextlib import AsyncExitStack

def mcp_tool_to_openai_schema(tool: Tool) ->dict:
    return{
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }

def format_tool_result(result: CallToolResult, max_chars: int = 10000) -> str:
    texts: list[str] =[]

    for block in result.content:
        if isinstance(block, TextContent):
            texts.append(block.text)

    text = "\n".join(texts)

    if result.is_error:
        text = f"工具执行失败：{text}"

    suffix = "\n...[输出已截断]"
    if len(text) > max_chars:
        if max_chars <= len(suffix):
            return text[:max_chars]
        keep = max_chars - len(suffix)
        text = text[:keep] + suffix

    return text

class MCPToolClient:
    def __init__(self, server_script: str, timeout_seconds: float = 10.0) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds 必须大于0")
        self.server_script = server_script
        self.timeout_seconds = timeout_seconds
        self.exit_stack = AsyncExitStack()
        self.session: ClientSession | None = None

    async def connect(self) -> None:
        server_params=StdioServerParameters(command=sys.executable, args=[self.server_script])
        read, write = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.session = await self.exit_stack.enter_async_context(ClientSession(read, write, read_timeout_seconds=self.timeout_seconds))
        await self.session.initialize()
        
    async def list_openai_tools(self) -> list[dict]:
        # 1. 如果 self.session is None，raise RuntimeError("MCP 客户端尚未连接")
        if self.session is None:
            raise RuntimeError("MCP 客户端尚未连接")
        tools_result = await self.session.list_tools()
        tools: list[dict] = []
        for tool in tools_result.tools:
            tools.append(mcp_tool_to_openai_schema(tool))

        return tools
    
    async def call_tool(self, name: str, arguments: dict, timeout_seconds: float | None = None,) -> str:
        if self.session is None:
            raise RuntimeError("MCP 客户端尚未连接")

        effective_timeout = (
            self.timeout_seconds if timeout_seconds is None else timeout_seconds
        )

        if effective_timeout <= 0:
            raise ValueError("timeout_seconds 必须大于0")
        try:
            result = await asyncio.wait_for(
                self.session.call_tool(
                    name,
                    arguments,
                    read_timeout_seconds=effective_timeout,
                ),
                timeout=effective_timeout,
            )

        except TimeoutError:
            return f"工具执行失败：工具 {name} 调用超时（超过 {effective_timeout} 秒）"
        except MCPError as exc:
            if exc.code == REQUEST_TIMEOUT:
                return f"工具执行失败：工具 {name} 调用超时（超过 {effective_timeout} 秒）"
            raise
        return format_tool_result(result)
        

    async def close(self) -> None:
        await self.exit_stack.aclose()
        self.session = None

async def main() -> None:
    client = MCPToolClient("servers/workspace_server.py")
    try:
        await client.connect()
        print("工具列表：", await client.list_openai_tools())
        print(
            "读取 pricing.py：\n",
            await client.call_tool("read_workspace_file", {"path": "pricing.py"}),
        )
    finally:
        await client.close()

# 启动异步事件循环运行 main()
if __name__ == "__main__":
    asyncio.run(main())