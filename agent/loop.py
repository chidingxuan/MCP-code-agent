import json
import time
from dataclasses import dataclass

from openai import AsyncOpenAI

from agent.hooks import ToolGuardHook
from agent.mcp_client import MCPToolClient


@dataclass
class RunUsage:
    requests: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    usage_incomplete: bool = False

    def add(self, prompt_tokens: int | None, completion_tokens: int | None) -> None:
        self.requests += 1
        if prompt_tokens is None or completion_tokens is None:
            self.usage_incomplete = True
            return
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens


class AgentLimitError(RuntimeError):
    pass


class MaxStepsExceeded(AgentLimitError):
    pass


class ModelOutputTruncated(AgentLimitError):
    pass


class TooManyToolCalls(AgentLimitError):
    pass


class TokenBudgetExceeded(AgentLimitError):
    pass


class TokenUsageUnavailable(AgentLimitError):
    pass


async def run_agent(
    llm_client: AsyncOpenAI,
    model: str,
    mcp_client: MCPToolClient,
    user_question: str,
    max_steps: int = 5,
    hook: ToolGuardHook | None = None,
    max_tokens: int = 1024,
    max_tool_calls_per_step: int = 4,
    max_total_tokens: int | None = None,
) -> str:
    if max_total_tokens is not None and max_total_tokens <= 0:
        raise ValueError("max_total_tokens 必须大于 0")

    tools = await mcp_client.list_openai_tools()
    messages: list[dict]=[
        {"role": "system", "content": "你是一个受控的代码助手，只能使用提供的工具查看工作区文件，不能编造未读取的内容。"},
        {"role": "user", "content": user_question},
    ]

    run_usage = RunUsage()
    for step in range(max_steps):
        response = await llm_client.chat.completions.create(
            model= model,
            messages= messages,
            tools= tools,
            max_tokens=max_tokens
        )
        usage = getattr(response, "usage", None)
        run_usage.add(
            prompt_tokens=getattr(usage, "prompt_tokens", None),
            completion_tokens=getattr(usage, "completion_tokens", None),
        )

        if max_total_tokens is not None and run_usage.usage_incomplete:
            raise TokenUsageUnavailable("模型未返回完整的 token 用量，无法确认剩余预算")

        total_tokens = run_usage.prompt_tokens + run_usage.completion_tokens
        if max_total_tokens is not None and total_tokens > max_total_tokens:
            raise TokenBudgetExceeded(
                f"本次提问已用 {total_tokens} 个 token，超过上限 {max_total_tokens}"
            )

        choice = response.choices[0]
        if choice.finish_reason == 'length':
            raise ModelOutputTruncated("模型输出达到 max_tokens 上限，已被截断")
        message = choice.message

        if not message.tool_calls:
            return message.content or ""

        # 恰好用完预算时可以交付最终回答，执行工具后则还需要再请求模型。
        if max_total_tokens is not None and total_tokens == max_total_tokens:
            raise TokenBudgetExceeded(f"已用完本轮 {max_total_tokens} 个 token，未执行后续工具")

        if len(message.tool_calls) > max_tool_calls_per_step:
            raise TooManyToolCalls(
                f"单步工具调用数 ({len(message.tool_calls)}) "
                f"超过上限 ({max_tool_calls_per_step})"
            )
        messages.append(message.model_dump(exclude_none=True))

        for call in message.tool_calls:
            try:
                args = json.loads(call.function.arguments)
            except json.JSONDecodeError:
                args = None
            if not isinstance(args,dict):
                result_text = "工具参数不是有效的 JSON 对象"
            else:
                blocked = False
                elapsed_ms = 0.0

                if hook is not None:
                    decision = hook.on_pre_tool(call.function.name, args)
                    if not decision.allowed:
                        blocked = True
                        result_text = decision.reason

                if not blocked:
                    start = time.perf_counter()
                    result_text = await mcp_client.call_tool(call.function.name, args)
                    elapsed_ms = (time.perf_counter()- start) * 1000

                if hook is not None:
                    hook.on_post_tool(
                        name=call.function.name,
                        arguments=args,
                        result_text=result_text,
                        elapsed_ms=elapsed_ms,
                        blocked=blocked,
                    )   

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": result_text,
            })
    raise MaxStepsExceeded("达到最大步骤数，Agent 尚未完成回答")
