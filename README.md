# MCP Code Agent（从 0 构建版）

一个以 **MCP（Model Context Protocol）** 为核心解耦架构、由学习者逐步亲手实现的 Coding Agent 项目。

核心目标：
- 用清晰的分层替代早期把工具定义、权限校验、业务逻辑揉在一起的扁平结构；
- 每一层能力均严格对照 GitHub 真实开源项目与官方 SDK 实践，不凭空造轮子；
- 兼顾 **AI Agent 开发 / AI Infra / FDE** 通用工程能力与 **AI / 智能体安全** 防御视角。

---

## 一、架构总览（对照真实 GitHub 开源项目）

```text
用户 (CLI)
   │
   ▼
[Agent Core Loop]          ← 对照 shareAI-lab/learn-claude-code (s01 极简循环)
   │  ├── [Hooks / Policy] ← 对照 learn-claude-code (s03 权限边界, s04 pre/post 钩子)
   │  └── [MCP Host/Client]← 对照 modelcontextprotocol/quickstart-resources (mcp-client-python)
   │           │
   │           │  标准 MCP 协议 (stdio JSON-RPC)
   │           ▼
   │   [MCP Servers]       ← 对照 modelcontextprotocol/python-sdk (MCPServer，原 v1 叫 FastMCP)
   │      ├── workspace_server.py  （阶段 1 & 3.3：只读工作区检索、路径与符号链接安全边界）
   │      └── sandbox_server.py    （阶段 4：对照 docker/docker-py 隔离运行 pytest）
   │
   └── [安全审计与外部观测（不侵入主循环）]
          ├── agent/mcp_security.py（阶段 3.2：对照 invariantlabs-ai/mcp-scan，扫描 Tool Poisoning 与 SHA-256 防 Rug Pull）
          ├── Arize-ai/phoenix     （阶段 4：OpenTelemetry 全链路追踪）
          └── promptfoo/promptfoo  （阶段 4：功能回归 + 间接提示词注入红队评测）
```

### 为什么这套架构不会越写越乱？
1. **大脑与手脚彻底分离**：Agent 主循环不再硬编码 `tool_schemas.py` 和 `tool.py` 里的具体工具逻辑，而是通过 MCP Client 动态发现并调用任意 MCP Server。
2. **安全边界各自收口**：
   - Server 侧管**资源边界**（例如只允许访问 `workspace/`、拒绝路径穿越和符号链接）；
   - Host 侧管**调用策略**（例如工具白名单、调用次数上限、危险操作人工确认 Hook）。
3. **新增能力零侵入**：以后要加 Docker 沙箱跑测、Git 工具或第三方开源 MCP Server，只需新增一个 Server 配置，不必重写 Agent 主循环。

---

## 二、当前目录结构

```text
mcp-code-agent/
├── pyproject.toml                  # 依赖与 Python>=3.10 约束（uv 管理）
├── .env.example                    # 本地环境变量模板（真实密钥放 .env，已忽略）
├── .gitignore
├── README.md
├── main.py                         # 交互式 CLI（接入 MCP 投毒扫描、防 Rug Pull、Hook 与 Agent 循环）
├── workspace/                      # 受控演练工作区（供 MCP Server 读取与测试）
│   ├── pricing.py
│   └── test_pricing.py
├── servers/
│   └── workspace_server.py         # 只读工作区 MCP Server（路径穿越 / 隐藏目录 / 逐层软链接拦截）
├── agent/
│   ├── mcp_client.py               # MCP stdio 客户端与 OpenAI Tool Schema 转换
│   ├── loop.py                     # DeepSeek Agent 主循环（max_steps / max_tokens / finish_reason / 单步工具上限）
│   ├── hooks.py                    # ToolGuardHook（白名单事前拦截 + 执行耗时/结果事后审计）
│   └── mcp_security.py             # MCP Tool Poisoning 静态扫描与 SHA-256 Tool Pinning
└── tests/                          # 28 条离线验收测试（功能 + 安全边界 + 真实 stdio 握手）
    ├── test_workspace_server.py
    ├── test_mcp_client.py
    ├── test_loop.py
    ├── test_hooks.py
    └── test_mcp_security.py
```

### 快速运行

```bash
uv sync --python 3.12
cp .env.example .env   # 填入你的 DEEPSEEK_API_KEY
uv run pytest -v       # 运行全部 28 条离线测试
uv run python main.py  # 启动交互式 Agent CLI
```

---

## 三、阶段学习路线（全部由你亲手逐步实现）

- **阶段 1：写出第一个标准 MCP Server**（对照 `modelcontextprotocol/python-sdk`）✅
  - Step 1.1：用 `uv` 初始化 Python ≥3.10 虚拟环境并安装依赖
  - Step 1.2：编写最小 `servers/workspace_server.py`（实现 `list_workspace_files`、`read_workspace_file` 并守住 `workspace/` 路径边界）
  - Step 1.3：用 `pytest` 验证路径穿越/符号链接拦截，并验证真实 `stdio` 握手与工具清单
- **阶段 2：写出最小 MCP Client 并接通 DeepSeek Agent 循环**（对照 `quickstart-resources` + `learn-claude-code`）✅
  - Step 2.1：编写 `agent/mcp_client.py`（`stdio_client` + `ClientSession`：`initialize → list_tools → call_tool`）
  - Step 2.2：把 MCP 的 `input_schema` 转换为 DeepSeek/OpenAI `tools` 格式
  - Step 2.3：编写极简 `agent/loop.py`（有限轮数 + 工具分发），在 `main.py` 跑通真实提问
- **阶段 3：加上安全视角（Hooks + MCP 安全审计 + 蓝队修复 + Host 护栏）** ✅
  - Step 3.1：对照 `learn-claude-code` `s04` 实现 `agent/hooks.py`（`ToolGuardHook` 白名单拦截 + 执行审计）
  - Step 3.2：对照 `invariantlabs-ai/mcp-scan` 实现 `agent/mcp_security.py` 并接入 `main.py`（Tool Poisoning 扫描 + SHA-256 Tool Pinning 防 Rug Pull）
  - Step 3.3：蓝队修复 `servers/workspace_server.py` 内部目录软链接绕过隐藏目录漏洞，补齐回归测试
  - Step 3.4：对照 OWASP `LLM10` / `ASI02` 加固 `agent/loop.py`（`max_tokens`、`finish_reason == "length"` 拦截、单步工具调用数上限）
- **阶段 4（后续可选扩展）**：
  - 多 MCP Server 接入 + Docker 沙箱测试 MCP Server（`docker/docker-py` / `vndee/llm-sandbox`）
  - OpenTelemetry 全链路追踪（`Arize-ai/phoenix`）
  - 回归与红队自动化评测（`promptfoo/promptfoo`）

---

## 四、协作与教学约定

- **先讲清，再动手**：每一步先讲清原理、对应 GitHub 开源项目的写法、要改的文件及输入输出，由学习者亲手编写，助手负责检查、提问和跑测试验收。
- **小步迭代**：每次只做一个可独立验证的最小功能，不跨步堆砌代码。
- **真实模型与隔离测试**：业务逻辑用真实 DeepSeek API，单元测试用隔离数据和临时目录，不把密钥写进代码或提交 Git。
