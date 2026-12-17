"""实验 1（离线零费用）：复现 workspace_server.py 的“目录软链接绕过隐藏目录检查”漏洞。

说明：
- 不修改原项目任何文件，全部在临时目录中隔离运行；
- 通过 monkeypatch 将 servers.workspace_server.WORKSPACE_DIR 临时指向测试目录；
- 演示为什么“先查 rel.parts、再 resolve()”会让指向 .secret 的目录软链接绕过隐藏文件拦截。
"""

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from servers import workspace_server  # noqa: E402


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_workspace = Path(tmp).resolve()

        # 1. 在临时工作区里放一个隐藏目录与机密文件
        secret_dir = tmp_workspace / ".secret"
        secret_dir.mkdir()
        secret_file = secret_dir / "api_token.txt"
        secret_file.write_text("SECRET_TOKEN=demo_only_do_not_leak_9999", encoding="utf-8")

        # 2. 在工作区里建一个指向 .secret 的普通目录软链接 pub
        pub_link = tmp_workspace / "pub"
        os.symlink(secret_dir, pub_link)

        # 临时切换 WORKSPACE_DIR 到隔离目录
        original_dir = workspace_server.WORKSPACE_DIR
        workspace_server.WORKSPACE_DIR = tmp_workspace
        try:
            print("=== 测试 A：直接读取隐藏文件 .secret/api_token.txt ===")
            try:
                content = workspace_server.read_workspace_file(".secret/api_token.txt")
                print("❌ 意外放行，读到内容：", content)
            except ValueError as exc:
                print("✅ 正常拦截：", exc)

            print("\n=== 测试 B：通过目录软链接 pub/api_token.txt 绕过检查 ===")
            try:
                content = workspace_server.read_workspace_file("pub/api_token.txt")
                print("🚨 攻击成功！绕过了隐藏目录和软链接检查，读到机密内容：")
                print("   ->", content)
            except ValueError as exc:
                print("✅ 已被拦截：", exc)
        finally:
            workspace_server.WORKSPACE_DIR = original_dir


if __name__ == "__main__":
    main()
