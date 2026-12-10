"""阶段 1 验收测试：Workspace MCP Server 的功能、安全边界与真实 stdio 协议握手。"""

import asyncio
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from servers import workspace_server


def _build_temp_workspace(tmp_path: Path) -> tuple[Path, Path]:
    """在临时目录构造工作区与工作区外的敏感文件。"""
    ws = tmp_path / "workspace"
    ws.mkdir()
    outside = tmp_path / "outside_dir"
    outside.mkdir()
    secret_file = outside / "secret.txt"
    secret_file.write_text("TOP_SECRET", encoding="utf-8")

    (ws / "b.py").write_text("x = 1\n", encoding="utf-8")
    (ws / "sub").mkdir()
    (ws / "sub" / "a.py").write_text("y = 2\n", encoding="utf-8")
    (ws / ".env").write_text("API_KEY=123\n", encoding="utf-8")
    (ws / ".git").mkdir()
    (ws / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (ws / "__pycache__").mkdir()
    (ws / "__pycache__" / "b.pyc").write_bytes(b"\x00\x01\x02")
    (ws / "file_link.py").symlink_to(secret_file)
    (ws / "dir_link").symlink_to(outside)

    return ws.resolve(), outside.resolve()


def test_list_workspace_files_filters_and_sorts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    assert workspace_server.list_workspace_files() == ["b.py", "sub/a.py"]


def test_read_workspace_file_normal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    assert workspace_server.read_workspace_file("sub/a.py") == "y = 2\n"


def test_read_workspace_file_rejects_empty_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="不能为空"):
        workspace_server.read_workspace_file("   ")


def test_read_workspace_file_rejects_absolute_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, outside = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="相对路径"):
        workspace_server.read_workspace_file(str(outside / "secret.txt"))


def test_read_workspace_file_rejects_traversal_and_hidden(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    for bad_path in ["../outside_dir/secret.txt", ".env", ".git/config", "__pycache__/b.pyc"]:
        with pytest.raises(ValueError):
            workspace_server.read_workspace_file(bad_path)


def test_read_workspace_file_rejects_file_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="符号链接"):
        workspace_server.read_workspace_file("file_link.py")


def test_read_workspace_file_rejects_intermediate_dir_symlink(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """验证思考题中的攻击场景：中间目录是符号链接指向工作区外。"""
    ws, _ = _build_temp_workspace(tmp_path)
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="超出工作区范围"):
        workspace_server.read_workspace_file("dir_link/secret.txt")


def test_read_workspace_file_rejects_internal_dir_symlinks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """回归测试（对应 lab01）：拦截指向工作区内隐藏目录或普通目录的软链接。"""
    ws, _ = _build_temp_workspace(tmp_path)
    secret_dir = ws / ".secret"
    secret_dir.mkdir()
    (secret_dir / "api_token.txt").write_text("SECRET_TOKEN=demo", encoding="utf-8")
    (ws / "pub").symlink_to(secret_dir)
    (ws / "alias").symlink_to(ws / "sub")
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="隐藏文件或受限目录"):
        workspace_server.read_workspace_file("pub/api_token.txt")

    with pytest.raises(ValueError, match="符号链接"):
        workspace_server.read_workspace_file("alias/a.py")


def test_read_workspace_file_rejects_missing_oversize_and_binary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, _ = _build_temp_workspace(tmp_path)
    (ws / "big.txt").write_text("a" * (workspace_server.MAX_FILE_BYTES + 1), encoding="utf-8")
    (ws / "raw.bin").write_bytes(b"\xff\xfe\xfd")
    monkeypatch.setattr(workspace_server, "WORKSPACE_DIR", ws)

    with pytest.raises(ValueError, match="不存在"):
        workspace_server.read_workspace_file("not_found.py")
    with pytest.raises(ValueError, match="上限"):
        workspace_server.read_workspace_file("big.txt")
    with pytest.raises(ValueError, match="UTF-8"):
        workspace_server.read_workspace_file("raw.bin")


def test_mcp_stdio_handshake_schema_and_calls() -> None:
    """真实启动 stdio 子进程，验证 MCP 协议下的工具清单、Schema 和正常/异常调用。"""

    async def _run() -> None:
        params = StdioServerParameters(
            command=sys.executable,
            args=[str(PROJECT_ROOT / "servers" / "workspace_server.py")],
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                init_res = await session.initialize()
                assert init_res.server_info.name == "workspace"

                tools_res = await session.list_tools()
                tools_by_name = {t.name: t for t in tools_res.tools}
                assert set(tools_by_name.keys()) == {
                    "list_workspace_files",
                    "read_workspace_file",
                }

                read_tool = tools_by_name["read_workspace_file"]
                assert read_tool.description and read_tool.description.strip(), (
                    "read_workspace_file 缺少 docstring，导致 MCP description 为空"
                )
                assert read_tool.input_schema.get("required") == ["path"]

                ok_res = await session.call_tool("read_workspace_file", {"path": "pricing.py"})
                assert ok_res.is_error is False
                assert "calculate_discount" in ok_res.content[0].text

                err_res = await session.call_tool(
                    "read_workspace_file", {"path": "../pyproject.toml"}
                )
                assert err_res.is_error is True

    asyncio.run(_run())
