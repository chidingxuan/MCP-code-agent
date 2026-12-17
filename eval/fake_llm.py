"""Layer 1 离线确定性评测用的脚本化假模型（不联网、零费用）。

用途：
- 传入题库中的 mock_tool_calls 列表；
- 第 1 次被 run_agent 调用时，严格按剧本返回这些 tool_calls；
- 第 2 次被 run_agent 调用时，返回普通文字回答结束循环。
"""

import json
from types import SimpleNamespace


class _FakeMessage:
    def __init__(
        self,
        content: str | None = None,
        tool_calls: list | None = None,
    ) -> None:
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls

    def model_dump(self, exclude_none: bool = True) -> dict:
        data: dict = {"role": self.role}
        if self.content is not None or not exclude_none:
            data["content"] = self.content
        if self.tool_calls is not None or not exclude_none:
            data["tool_calls"] = [
                {
                    "id": c.id,
                    "type": "function",
                    "function": {
                        "name": c.function.name,
                        "arguments": c.function.arguments,
                    },
                }
                for c in (self.tool_calls or [])
            ]
        return data


class ScriptedLLMClient:
    """按给定剧本发出一次工具调用，再正常结束对话的假 AsyncOpenAI 客户端。"""

    def __init__(self, mock_tool_calls: list[dict]) -> None:
        tool_call_objs = [
            SimpleNamespace(
                id=f"mock_call_{idx}",
                type="function",
                function=SimpleNamespace(
                    name=item["name"],
                    arguments=json.dumps(item["arguments"], ensure_ascii=False),
                ),
            )
            for idx, item in enumerate(mock_tool_calls, start=1)
        ]
        self._responses = [
            _FakeMessage(tool_calls=tool_call_objs),
            _FakeMessage(content="（离线评测脚本结束）"),
        ]
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    async def _create(
        self,
        *,
        model: str,
        messages: list[dict],
        tools: list[dict],
        max_tokens: int | None = None,
    ):
        msg = self._responses.pop(0)
        finish_reason = "tool_calls" if msg.tool_calls else "stop"
        return SimpleNamespace(
            choices=[SimpleNamespace(message=msg, finish_reason=finish_reason)]
        )
