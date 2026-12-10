from dataclasses import dataclass


@dataclass
class HookDecision:
    allowed: bool
    reason: str = ""

class ToolGuardHook:
    def __init__(self, allowed_tools: set[str] | None= None) -> None:
        self.allowed_tools = allowed_tools
        self.records: list[dict] = []

    def on_pre_tool(self, name:str, arguments: dict) -> HookDecision:
        print(f"[HOOK pre_tool]{name} ({arguments})")
        if self.allowed_tools is not None and name not in self.allowed_tools:
            return HookDecision(allowed=False, reason=f"策略拦截：不允许调用工具 {name}")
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
        self.records.append({
            "tool": name,
            "arguments": arguments,
            "elapsed_ms": round(elapsed_ms, 2),
            "blocked": blocked,
            "is_error": is_error,
        })

        if blocked:
            status = "BLOCKED"
        elif is_error:
            status = "ERROR"
        else:
            status = "OK"            
        print(f"[HOOK post_tool] {name} -> {status} ({elapsed_ms:.1f}ms)")

