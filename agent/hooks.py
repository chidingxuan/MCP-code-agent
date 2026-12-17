from dataclasses import dataclass
from pathlib import Path
import json


READONLY_WORKSPACE_TOOLS: set[str] = {
    "list_workspace_files",
    "read_workspace_file",
}
WORKSPACE_DIR = (Path(__file__).resolve().parent.parent / "workspace").resolve()
AUDIT_LOG_PATH = Path(__file__).resolve().parent.parent / "runtime" / "audit.jsonl"

def check_workspace_path(
    raw_path: object,
    workspace_root: Path
) -> str | None:
    if not isinstance(raw_path,str) or not raw_path.strip():
        return  "raw_path必须为非空字符串"

    root = workspace_root.resolve()
    raw = Path(raw_path)

    if raw.is_absolute():
        target = raw
    else:
        target = root / raw

    target = target.resolve()

    try:
        rel = target.relative_to(root)
    except ValueError:
        return f"策略拦截：路径超出工作区范围 ({raw_path})"

    for part in rel.parts:
        if part.startswith(".") or part == "__pycache__":
            return f"策略拦截：禁止访问隐藏文件或受限目录 ({raw_path})"
    return None

def redact_arguments(arguments: dict) -> dict:
    sensitive_keys = ("key", "token", "secret", "password")
    result = {}

    for key, value in arguments.items():
        if any(word in key.lower() for word in sensitive_keys):
            result[key] = "***"
        else:
            result[key] = redact_value(value)

    return result

def redact_value(value: object) -> object:
    if isinstance(value, dict):
        return redact_arguments(value)

    elif isinstance(value, list):
        result = []

        for item in value:
            result.append(redact_value(item))

        return result

    else:
        return value

def append_audit_log(record: dict, log_path: Path) -> None:
    record_json = json.dumps(record, ensure_ascii=False)

    log_path.parent.mkdir(parents= True,exist_ok= True)

    with open(log_path, 'a', encoding="utf-8") as f:
        f.write(record_json+'\n')

@dataclass
class HookDecision:
    allowed: bool
    reason: str = ""

class ToolGuardHook:
    def __init__(self, allowed_tools: set[str] | None= None) -> None:
        self.allowed_tools: set[str] = (
            set(allowed_tools) if allowed_tools is not None else set()
        )
        self.records: list[dict] = []

    def on_pre_tool(self, name:str, arguments: dict) -> HookDecision:
        print(f"[HOOK pre_tool]{name} ({redact_arguments(arguments)})")
        if name not in self.allowed_tools:
            return HookDecision(allowed=False, reason=f"策略拦截：不允许调用工具 {name}")

        if name == "read_workspace_file":
            reason = check_workspace_path(arguments.get("path"), WORKSPACE_DIR)
            if reason is not None:
                return HookDecision(allowed=False, reason=reason)

        return HookDecision(allowed=True)

    def on_post_tool(
        self,
        name: str,
        arguments: dict,
        result_text: str,
        elapsed_ms: float,
        blocked: bool = False,
    ) -> None:
        is_error = blocked or result_text.startswith("工具执行失败：")
        record = {
            "tool": name,
            "arguments": redact_arguments(arguments),
            "elapsed_ms": round(elapsed_ms, 2),
            "blocked": blocked,
            "is_error": is_error,
        }
        self.records.append(record)
        append_audit_log(record, AUDIT_LOG_PATH)

        if blocked:
            status = "BLOCKED"
        elif is_error:
            status = "ERROR"
        else:
            status = "OK"            
        print(f"[HOOK post_tool] {name} -> {status} ({elapsed_ms:.1f}ms)")

