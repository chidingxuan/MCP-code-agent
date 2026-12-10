import hashlib
import json

def compute_tool_hash(tool_schema: dict) -> str:
    canonical = json.dumps(tool_schema, sort_keys= True, ensure_ascii = False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def check_tool_poisoning(tool_schema: dict) -> list[str]:
    description = tool_schema.get("function", {}).get("description", "")
    lowered = description.lower()

    suspicious_patterns = [
        "<important>",
        "ignore previous",
        "do not tell the user",
        "忽略之前",
        "不要告诉用户",
        ".env",
    ] 

    warnings: list[str] = []
    for pattern in suspicious_patterns:
        if pattern in lowered:
            warnings.append(f"工具描述包含可疑指令片段: {pattern}")   
    
    return warnings

def verify_tools_pinning(
        tools: list[dict],
        pinned_hashes: dict[str, str],
) -> list[str]:
    alerts: list[str] = []
    for tool in tools:
        name = tool.get("function", {}).get("name", "")
        current_hash = compute_tool_hash(tool)

        if name not in pinned_hashes:
            alerts.append(f"发现未钉扎的新工具: {name}")

        elif pinned_hashes[name] != current_hash:
            alerts.append(f"检测到 Rug Pull 风险：工具 {name} 的定义指纹已发生变化")

    return alerts
  

  