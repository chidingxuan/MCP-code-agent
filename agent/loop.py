import json
from openai import AsyncOpenAI
from agent.mcp_client import MCPToolClient

import time
from agent.hooks import ToolGuardHook

async def run_agent(
    llm_client: AsyncOpenAI,
    model: str,
    mcp_client: MCPToolClient,
    user_question: str,
    max_steps: int = 5,
    hook: ToolGuardHook | None = None,
    max_tokens: int = 1024,
    max_tool_calls_per_step: int = 4
) -> str: 
    tools = await mcp_client.list_openai_tools()
    messages: list[dict]=[
        {"role": "system", "content": "你是一个受控的代码助手，只能使用提供的工具查看工作区文件，不能编造未读取的内容。"},
        {"role": "user", "content": user_question},
    ]

    for step in range(max_steps):
        response = await llm_client.chat.completions.create(
            model= model,
            messages= messages,
            tools= tools,
            max_tokens=max_tokens
        )

        choice = response.choices[0]
        if choice.finish_reason == 'length':
            raise RuntimeError("模型输出达到 max_tokens 上限，已被截断")
        message = choice.message

        if not message.tool_calls:
            return message.content or ""

        if len(message.tool_calls)>max_tool_calls_per_step:
            raise RuntimeError(f"单步工具调用数 ({len(message.tool_calls)}) 超过上限 ({max_tool_calls_per_step})")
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
    raise RuntimeError("达到最大步骤数，Agent 尚未完成回答")
