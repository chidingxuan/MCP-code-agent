# MCP Code Agent（从 0 构建版）

一个以 **MCP（Model Context Protocol）** 为核心解耦架构、由学习者逐步亲手实现的 Coding Agent 项目。

核心目标：
- 用清晰的分层替代早期把工具定义、权限校验、业务逻辑揉在一起的扁平结构；
- 每一层能力均严格对照 GitHub 真实开源项目与官方 SDK 实践，不凭空造轮子；
- 兼顾 **AI 系统安全（Security for AI）** 与 **Agent 运行时基建（Agent Runtime / AI Infra）** 通用工程能力。

> 📚 **完整学习与研发规划文档体系**（见 [`docs/`](./docs/README.md)）：
> - **战略层**：[研究生三年规划：AI 系统安全 / Agent Infra（2026—2029）](./docs/01_master_plan_2026_2029.md)
> - **诊断层**：[学习路线评审、14 项代码安全审计与三线整合方案](./docs/02_roadmap_review_and_audit.md)
> - **执行层**：[12 周阶段执行计划（2026.12—2027.03 最小证据包）](./docs/03_execution_plan_12weeks.md)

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
├── docs/                           # 三层学习与安全工程规划文档体系（战略层 / 诊断层 / 12周执行层）
│   ├── README.md
│   ├── 01_master_plan_2026_2029.md
│   ├── 02_roadmap_review_and_audit.md
│   └── 03_execution_plan_12weeks.md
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
- **阶段 3.5：威胁建模、两层量化评测与安全默认值收口**（进行中，详阅 [`docs/03_execution_plan_12weeks.md`](./docs/03_execution_plan_12weeks.md)）
  - Unit 3.5：编写威胁模型（`docs/threat_model.md`）、评测契约（`docs/eval_contract.md`）与冻结攻击语料（`attacks/corpus.jsonl`）
  - Unit 3.5a：构建假模型确定性评测 + 真实模型 `N` 次统计评测闭环（记录 ASR、FPR、时延、费用与失败样例）
  - Unit 3.5b：安全默认值收口（`ToolGuardHook` 改 Deny-by-default、`call_tool` 超时、Host 结果截断、结构化脱敏 JSONL 审计、Host 独立路径校验）
- **阶段 4（必做核心）：多 MCP Server 攻击面、Docker 沙箱与受控写入**
  - Unit 4.1：多 MCP Server 挂载与跨工具窃密 / Confused Deputy 攻击复现
  - Unit 4.2：Docker / Linux 最小权限沙箱跑 `pytest`（禁网、只读挂载、非 root、cgroups/Seccomp）及 5 类逃逸测试
  - Unit 4.3：吸收移植 unified diff 提案、SHA-256 指纹、人工确认与原子备份替换闭环
- **阶段 5（必做核心）：不可信输出隔离、参数级投毒扫描与评估报告**
  - Unit 5.1：工具输出信任标记、Provenance 污点追踪与指令/数据架构隔离（对照 Spotlighting / `CaMeL`）
  - Unit 5.2：参数描述与协议层（resources/prompts/instructions）扫描器 v2 及绕过评估
  - Unit 5.3：防御前后量化总表、2 页安全技术评估报告与 OpenTelemetry 链路追踪扩展

---

## 四、协作与教学约定

- **先讲清，再动手**：每一步先讲清原理、对应 GitHub 开源项目的写法、要改的文件及输入输出，由学习者亲手编写，助手负责检查、提问和跑测试验收。
- **小步迭代**：每次只做一个可独立验证的最小功能，不跨步堆砌代码。
- **真实模型与隔离测试**：业务逻辑用真实 DeepSeek API，单元测试用隔离数据和临时目录，不把密钥写进代码或提交 Git。
