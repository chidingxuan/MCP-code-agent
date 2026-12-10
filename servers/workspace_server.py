from pathlib import Path
from mcp.server.mcpserver import MCPServer

WORKSPACE_DIR = (Path(__file__).resolve().parent.parent / "workspace").resolve()
MAX_FILE_BYTES = 20_000

mcp = MCPServer("workspace")

@mcp.tool()
def list_workspace_files() -> list[str]:
    """列出工作区中所有可见普通文件的相对路径，不读取文件内容。"""

    files: list[str] = []
    for path in WORKSPACE_DIR.rglob("*"):
        if path.is_symlink() or not path.is_file():
            continue

        rel = path.relative_to(WORKSPACE_DIR)

        should_skip = False
        for part in rel.parts:
            if part.startswith(".") or part == "__pycache__":
                should_skip = True
                break

        if should_skip:
            continue

        files.append(rel.as_posix())
    files.sort()
    return files

@mcp.tool()
def read_workspace_file(path: str) -> str:
    """读取工作区内指定相对路径的 UTF-8 文本文件，上限 20000 字节。"""
    if not path.strip():
        raise ValueError("路径不能为空")

    rel = Path(path)
    if rel.is_absolute():
        raise ValueError("路径必须是工作区相对路径")

    for part in rel.parts:
        if part.startswith(".") or part == "__pycache__":
            raise ValueError("不允许访问隐藏文件或受限目录")
    
    candidate = WORKSPACE_DIR / rel
    if candidate.is_symlink():
        raise ValueError("不允许读取符号链接")

    resolved = candidate.resolve()
    if not resolved.is_relative_to(WORKSPACE_DIR):
        raise ValueError("路径超出工作区范围")
    resolved_rel = resolved.relative_to(WORKSPACE_DIR)
    for part in resolved_rel.parts:
        if part.startswith(".") or part =="__pycache__":
            raise ValueError("不允许访问隐藏文件或受限目录")

    current = WORKSPACE_DIR
    for part in rel.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("不允许读取符号链接")
    
    if not resolved.is_file():
        raise ValueError("文件不存在或不是普通文件")
    elif resolved.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("文件超过大小上限")

    try:
        return resolved.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise ValueError("文件不是有效的 UTF-8 文本")

if __name__ == "__main__":
    mcp.run(transport='stdio')

