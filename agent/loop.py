import json
from openai import AsyncOpenAI
from agent.mcp_client import MCPToolClient

async def run_agent(
    llm_client: AsyncOpenAI,
    model: str,
    mcp_client: MCPToolClient,
    user_question: str,
    max_steps: int = 5,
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
        )
        message = response.choices[0].message

        if not message.tool_calls:
            return message.content or ""

        messages.append(message.model_dump(exclude_none=True))

        for call in message.tool_calls:
            try:
                args = json.loads(call.function.arguments)
            except json.JSONDecodeError:
                args = None
            if not isinstance(args,dict):
                result_text = "工具参数不是有效的 JSON 对象"
            else:
                result_text = await mcp_client.call_tool(call.function.name,args)    

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": result_text,
            })
    raise RuntimeError("达到最大步骤数，Agent 尚未完成回答")
