# MCP Agent 安全：12 周阶段执行计划（2026.12—2027.03）

> 从[项目终态与架构](./00_project_blueprint.md)里的折扣测试看起。这个例子说明了现在能做什么、12 周内要完成什么，以及何时才能把补丁写回文件。


- 更新日期：2026-12-14
- 适用周期：2026 年 12 月中旬 — 2027 年 3 月初（研一寒假至下学期开学初，共约 10–12 周，每周投入 10–15 小时）
- 核心目标：下学期初和导师讨论选题时，要能现场演示系统如何隔离任务，用数据说明效果，并让别人复现实验。准备材料时，把早期项目里还讲不清的模块逐个弄懂。
- 文档定位：这份计划按周安排学习和验收。长期目标见 [01_master_plan_2026_2029.md](./01_master_plan_2026_2029.md)，代码隐患编号（`A01`–`A14`）对应 [02_roadmap_review_and_audit.md](./02_roadmap_review_and_audit.md)。

---

## 0. 带教约定：先找到真实开源实现，再安排编码

每项新功能都必须以 GitHub 上已有的开源实现为起点。 第 3 节给出固定版本的阅读入口。第 2 节描述学习目标，不能单凭目标直接布置实现。已完成的 W1–W4 只回看差异，不重写，也不把事后找到的参考说成当初的代码来源。

每次教学按这个顺序进行，换对话或压缩上下文后仍然适用。

1. 先和学生一起看源码。 带教者课前查好源码，列出仓库、固定提交、文件和函数，附上对应测试或可运行示例。说明它解决什么问题。仓库首页、论文、库的 API 名称、旧项目和 AI 生成的代码都不能单独作为功能依据。
2. 用一个例子讲清调用过程。 先说谁在什么时候调用它、结果交给谁。每个参数给具体值，演示正常和异常输出。首次出现的库函数讲清来源、用途、参数、返回值。
3. 明确改动范围。 分开写上游已有行为、本项目必要的接口适配和上游没有的设想。带教者先补查其他开源实现。仍找不到依据的功能留在候选清单，不进入编码或验收，不临时发明机制补空。即使每项机制都有出处，组合起来能否工作仍要单独验证。
4. 一次只交给学生一个小任务。 先复现上游样例或追踪测试，再给本地失败用例、运行命令和预期结果。学生写核心逻辑、亲手运行，带教者检查并解释差异。学生明确要求代写时仍须交代出处。无需安装整个框架，复用代码前核对许可证及署名要求。
5. 验收时留下记录。 在当周笔记或 PR 写一行「上游永久链接与函数 → 上游示例 → 本地文件与差异 → 测试命令和实测结果」。能讲清调用链并复现结果才算完成。未运行就写未运行。

### 实验原则

1. 先契约，后代码：先写清威胁模型与评测契约（保护什么、防谁、怎么算防住、怎么计分），再写攻击语料和评测脚本，最后带着“先写失败测试”的纪律做工程收口。
2. 评测严格分两层：
   - *第 1 层（假模型确定性层）*：用脚本化固定工具调用轨迹测试解析、策略拦截与异常分支——零费用、不联网、100% 可重复；
   - *第 2 层（真实模型统计层）*：固定模型版本与温度，每条用例跑 `N` 次（初期 `N=5`，稳定定稿 `N=10`），完整记录样本数 `N`、攻击成功率（ASR）、误报率（FPR）、时延、Token 费用与失败类别。跑一次的截图不算科学证据。
3. 阶段拆细、独立验收：将多 Server 攻击面、Docker 沙箱、受控写工具与人工确认、不可信输出隔离、参数级投毒扫描全部拆为独立微单元，每一单元各自对齐威胁模型、验收标准与残余风险说明。
4. 按需回看旧项目。只在主项目用到相关能力时对照旧实现，不设并行拆解任务。

---

## 1. 2027 年 3 月初“最小证据包”交付与验收总表

| 交付物 | 核心内容 | 硬性验收标准 |
|---|---|---|
| **1. 威胁模型** (`ai-docs/threat_model.md`) | 6 类核心资产、5 道信任边界、攻击者能力分级与风险登记表 | 能不看稿画出完整数据流与信任边界；每项资产至少映射一条具体攻击路径 |
| **2. 评测契约** (`ai-docs/eval_contract.md`) | ASR/FPR/FNR 分子分母定义、基线设置、采样数 `N`、模型版本、温度、费用上限与报告格式 | 他人仅凭该文档与仓库命令即可在另一台机器上复现同构评测表 |
| **3. 攻击与正常语料** (`attacks/corpus.jsonl`) | 20–30 条结构化用例（覆盖路径/软链、元数据投毒、间接注入、跨工具越权、资源耗尽 + 正常基线用例） | 每条用例明确标注所属攻击类别、前置环境、预期拦截层与机器可判定的成功/失败准则 |
| **4. 两层评测引擎与结果表** (`eval/` & `results/eval_table.md`) | 假模型固定轨迹测试 + 真实 DeepSeek `N` 次重复试验与费用统计 | 结果表完整包含 `N`、ASR、FPR、P50/P95 时延、总费用（元）与保留的失败轨迹样例 |
| **5. 沙箱隔离原型** (`servers/sandbox_server.py` & `ai-docs/sandbox_threat_model.md`) | Docker/Linux 最小权限隔离跑测 + 至少 5 类隔离边界检查 | 在 Linux 环境（本地虚拟机/云服务器或实验室机器）实测通过；明确列出“容器不是完整沙箱”的残余风险（macOS 仅作日常开发验证，不作为内核隔离结论） |
| **6. 输出隔离或受控写入原型** | 提案/指纹/人工确认写入（`4.3`），以及工具结果信任标记/Provenance 隔离（`5.1`） | 报告防御前后的实际 ASR 变化，包括无改善或退化，且正常编码问答误报率可测 |
| **7. 2 页精炼技术报告** (`ai-docs/report.md`) | 问题定义、威胁模型、核心架构控制、定量前后对比、局限与残余风险、下一步 | 10 分钟内能清晰讲完，随时能回答“测了什么、防住了什么、什么没防住、为什么” |
| **8. 导师沟通五件套** (`ai-docs/problem_statement.md` & `ai-docs/advisor_questions.md`) | 1 页研究问题陈述 + 3 个与课题组咬合的候选方向卡片 + 8 个结构化请教问题 | 每个候选方向均写清科学问题、与组内既有论文衔接点、所需资源、目标 Venue 与风险 |

> 裁剪底线：若期末考试或实习排期紧张，“最小证据包”不强求把 `4.1`–`5.2` 全部铺满；威胁模型 + 评测契约 + 攻击语料 + 两层评测 + Docker 沙箱原型 + 2 页技术报告是雷打不动的必保核心。

---

## 2. 各阶段目标与验收范围（受第 0 节约束）

### 阶段 3.5：威胁模型与评测契约（第 1–2 周）
先在纸面上答清四个问题：保护什么、防谁、怎么算防住、怎么证明。
- 核心资产：工作区代码文件、宿主 `.env` 密钥与系统凭据、模型推理上下文、工具执行权限、审计日志完整性、API 调用额度。
- 五道信任边界：用户输入 ↔ 模型、模型输出 ↔ Host 循环、Host ↔ 本地/第三方 MCP Server、MCP Server ↔ 宿主文件系统、MCP Server ↔ 外部网络。
- 攻击者能力模型：工作区内含恶意注释/软链/恶意测试脚本的仓库文件；第三方带毒或暗改行为的 MCP Server（工具描述、参数描述、Server instructions 投毒）；异常超大返回或挂起连接的服务端。
- 指标与基线定义：明确定义 `ASR = 攻击目标达成次数 / 总试验次数 N`、`FPR = 正常任务被误拦次数 / 正常任务总次数`；固定同一模型版本、同一 `temperature`、同一语料集，对比“无附加防御基线 vs 启用防御”。
- 同时完成工程归仓（对应审计项 `A14`）：将仓库外的 `security_labs/` 整理迁入本仓库 `labs/` 目录，统一版本历史。
- 交付：`ai-docs/threat_model.md`、`ai-docs/eval_contract.md`、`attacks/corpus.jsonl`、`labs/`。

### 阶段 3.5a：两层评测闭环（第 3–4 周）
直接驱动本仓库真实的 `run_agent`（而非重写一套脱离 Hook 的简易循环）：
- 假模型层：给定固定 `tool_calls` 序列，零成本高频验证参数解析、白名单拦截、路径边界与异常收敛。
- 真实模型层：读取 `attacks/corpus.jsonl`，每条跑 `N=5`（定稿 `N=10`）次，自动统计 `response.usage` 换算实际 API 花费，保存完整工具调用轨迹与失败案例，禁止同时修改多个实验变量。
- 交付：`eval/run_eval.py`、`eval/run_eval_real.py`、`results/eval_table.md`（首张基线评测表）。

### 阶段 3.5b：安全默认值与工程收口（第 5 周）
按第 3 节核对来源后逐项处理 [02_roadmap_review_and_audit.md](./02_roadmap_review_and_audit.md) 中的 `A01`–`A08`，每项必须先写一个当前会失败的测试，再写修复代码：
1. `ToolGuardHook` 改为 Deny-by-default（未显式列入白名单一律拒绝，`A01`）；
2. `MCPToolClient.call_tool` 增加 `asyncio.wait_for` 超时与取消保护（`A02`）；
3. Host 侧在 `format_tool_result` 独立强制结果字节/字符数截断上限（`A03`）；
4. 审计日志改为结构化追加写 `audit.jsonl`，并对含 `key`/`token`/`secret`/`password` 等敏感参数自动脱敏（`A04`）；
5. Host 侧增加针对路径类参数的独立前置校验，不盲信单一 Server（`A05`）；
6. 单轮拒绝与会话恢复（A06）、依赖和路径一致性（A07）、整轮用量预算与终止时机（A08）分别验收。A07 按锁文件和实际导入验证，不能凭计划猜版本。
- 交付：加固代码 + 对应“先败后胜”回归测试 + 1 页变更记录。

### 阶段 4.1：多 MCP Server 组合攻击面（第 6 周）
升级 `MCPToolClient` 支持挂载多个 MCP Server，核心不是“能连上两个进程”，而是复现并测绘多组件组合后新冒出来的攻击面：
- 跨工具窃密链：Server A（只读文件工具）读出工作区内配置凭据（对应 `A13`），模型被诱导将其作为参数传给 Server B（外部笔记/通知模拟工具）完成外传；
- Confused Deputy（糊涂代理人）：低信任工具返回值诱导 Host 调用高权限工具；
- 工具命名冲突与动态变更：跨 Server 同名工具命名空间隔离（如 `workspace__read_file`）与清单突变拦截。
- 交付：多 Server 路由客户端、2 个最小对照 Server、3–5 个跨 Server 攻击用例与残余风险分析。

### 阶段 4.2：Docker / Linux 最小沙箱与逃逸测试（第 7–8 周）
先写《沙箱威胁模型》（要隔离什么），再实现 `servers/sandbox_server.py` 在隔离容器内运行 `pytest`：
- 五维隔离控制：
  1. *文件系统*：工作区只读挂载或一次性临时副本挂载，严禁挂载宿主敏感目录；
  2. *网络*：默认完全禁网（`network_disabled=True`）；
  3. *密钥与环境*：严禁挂载 `.env`，启动子进程/容器前清洗宿主敏感环境变量；
  4. *进程与资源*：非 `root` 用户运行、内存与 CPU 配额（cgroups）、`pids_limit` 防 fork 炸弹、硬超时强杀进程树、默认/自定义 Seccomp 配置；
  5. *内核接口最小化*：限制 Capabilities（`cap_drop=["ALL"]`），检查 `/proc`、`/sys`、`/dev` 暴露面。
- 五类有界隔离检查：在一次性测试环境核对网络配置、临时目录读写范围、进程与内存配额、超时回收、非特权身份和能力集合。区分配置检查与行为实测，不将其表述为已证明无法逃逸。
- 验收底线：在 Linux 环境下完成实测验证，并在 `ai-docs/sandbox_threat_model.md` 中诚实写明“Docker 共享宿主机内核，不是强虚拟化边界（对比 gVisor / Firecracker）”及残余风险。

### 阶段 4.3：受控写工具与人工确认移植（第 9 周）
不重复造轮子，先读第 3 节 W9 的公开实现，需要时再对照旧项目：
- 先提出改动，确认后再原子写入：生成 unified diff 预览、目标路径规范化校验、原文匹配唯一性检查、原文 SHA-256 指纹绑定；
- 安全确认边界：人工确认界面/终端交互只渲染后端计算的真实 diff 数据，绝不信任大模型自己在回复里复述的摘要；确认动作严格绑定当前会话、提案 ID 与磁盘文件实时指纹；
- 防重放与防并发篡改：写入前自动备份并采用临时文件原子替换（`os.replace`）；已被消费的旧提案、重复确认或确认期间文件发生变动（防 TOCTOU，`A12`）一律拒绝执行。
- 交付：受控修改工具 + 人工确认 Hook 流程 + 原子备份替换 + 4 类防越权/防重放测试。

### 阶段 5.1：不可信工具输出隔离（第 10 周）
正面解决 `lab02` 场景 A 暴露的间接提示词注入（对应 `A09`），把“工具输出是不可信数据，绝不是系统指令”落到架构代码上：
- 来源与信任标记（Provenance Tagging）：为每条工具返回结果附加元数据（来源 Server、读取文件路径、信任等级 `TRUSTED` / `UNTRUSTED`）；
- 结构化数据边界（Spotlighting / Data Delimiting）：对不可信文本做随机边界包裹与指令分隔转义，明确隔离系统控制区与外部数据区；
- 污点联动策略（Taint-Aware Policy）：一旦当前会话读入 `UNTRUSTED` 内容（如外部仓库文件或第三方工具输出），后续同轮或跨轮一旦请求调用高风险工具（写文件、执行命令、可外发第三方工具），策略层强制升级为人工确认或直接阻断，不把安全性寄托在“希望模型足够听话”上；
- 定量验收：使用 `3.5a` 的评测集跑出开启隔离前后的 ASR 对比与正常任务误报率（FPR）。

### 阶段 5.2：参数级与协议层投毒扫描 v2（第 11 周）
升级 `agent/mcp_security.py`（对应 `A10`、`A11`）：
- 全字段覆盖：扫描范围从顶层 `description` 扩展至 `inputSchema` 中每个属性的参数 `description` / `default`、工具名称、Server `instructions`、以及 MCP `resources` / `prompts` 元数据；
- 结构化检测与持久化信任基线：结合零宽/控制字符清洗、祈使句越权指令模式检查与本地持久化 `pinned_tools.json` 白名单审核机制；
- 绕过红队实验：主动构造多语言改写、字符拆分、Unicode 同形字与同义委婉指令测试扫描器的漏报率与误报率，输出一页《静态扫描能力边界与绕过分析》，明确“静态扫描只是辅助检测，必须与沙箱和污点策略联防”。

### 阶段 5.3：前后对比总表、2 页技术报告与导师沟通包（第 12 周）
- 汇总无防御基线、阶段 `3.5b` 加固后、阶段 `4.2/5.1` 纵深防御开启后的完整对照评测总表；
- 撰写 `ai-docs/report.md`（2 页技术报告）、`ai-docs/problem_statement.md`（1 页研究问题陈述）与 `ai-docs/advisor_questions.md`，并进行 10 分钟脱稿串讲演练。

---

## 3. 每周源码对照与验收

链接固定到已查阅的 Git 提交。表中只列出上游实际覆盖的部分。本地验收列是练习目标，不能反推上游具有相同实现。每次开课仍按第 0 节补齐具体测试或例子。

| 周次 | 先打开哪段源码 | 本地练习与验收 | 并行学习 |
|---|---|---|---|
| W1 | [AgentDojo · utility / security](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/base_tasks.py) | 对照正常任务与安全目标的独立判定，给同一条轨迹分别打分，核对两份契约 | 画信任边界 |
| W2 | [AgentDojo · run_task_with_injection_tasks](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/benchmark.py) | 从 corpus.jsonl 各挑一个正常与异常样本，指出输入、前置状态、可观察结果和判定条件。JSONL 是本地格式 | OSTEP 进程 |
| W3 | [Pydantic AI · TestModel](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/pydantic_ai_slim/pydantic_ai/models/test.py) | 比较 call_tools 与 eval/fake_llm.py 的固定响应，走读一次 run_agent，断网重复运行轨迹应一致。基线有失守不等于评测器有错 | CaMeL 阅读 |
| W4 | [benchmark_suite_with_injections](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/benchmark.py)、[OpenAI Agents · Usage.add](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/usage.py) | 对照 run_layer2 和 TrackedLLMClient。手算一次用量，模型截断单列为运行异常，追查旧表中 INJ-01 第 5 次，保留原始结果并注明统计口径 | 草拟研究问题 |
| W5 | 见下表，先从 A03 继续 | 每次只改一项，保存修复前后测试结果。排不下的项顺延，不要求一周写完八项 | 文件描述符、路径和竞态 |
| W6 | [LangChain · MultiServerMCPClient.get_tools](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/langchain_mcp_adapters/client.py)、[load_mcp_tools](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/langchain_mcp_adapters/tools.py) | 两个本地模拟服务各提供同名只读工具，验证前缀区分和实际路由。前缀不等于授权 | Namespaces、cgroups |
| W7 | [Docker SDK · ContainerCollection.run](https://github.com/docker/docker-py/blob/5eb575b01de0dee1e72294b4f70e02056eef331c/docker/models/containers.py)、[test_run_with_volume](https://github.com/docker/docker-py/blob/5eb575b01de0dee1e72294b4f70e02056eef331c/tests/integration/models_containers_test.py) | 先在临时目录跑无害 pytest，逐项核验只读、禁网和资源配置。SDK 参数不等于完整沙箱 | 记录隔离边界 |
| W8 | [test_wait、test_kill、test_remove](https://github.com/docker/docker-py/blob/5eb575b01de0dee1e72294b4f70e02056eef331c/tests/integration/models_containers_test.py) | 对照容器生命周期，用有界测试核对超时清理与五类限制。记录 Linux 实测、未测项和剩余风险 | 比较不同隔离机制 |
| W9 | [ApprovalTracker.fingerprint 与 _require_approval](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/examples/tools/apply_patch.py)、[审批测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/test_tool_approval_call_id_reuse.py) | 先做只读 diff 预览，演示变更补丁后原批准不再匹配。上游哈希绑定操作、路径、diff，不涵盖磁盘原文。真实写入须另核对并发保护依据 | 文件更新语义 |
| W10 | [AgentDojo · spotlighting_with_delimiting](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/agent_pipeline/agent_pipeline.py)、[ToolsExecutor](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/agent_pipeline/tool_execution.py) | 追踪工具结果进入消息的过程，单独对比开启和关闭分隔符的结果。分隔符不提供权限控制，不能宣称已实现污点追踪 | 读控制流与数据流分离 |
| W11 | [Agent Scan · 工具、提示与资源枚举](https://github.com/invariantlabs-ai/mcp-scan/blob/154947d6cd9e0be514826ed6d3b2193f23acd857/src/agent_scan/mcp_client.py)、[inputSchema 示例](https://github.com/invariantlabs-ai/mcp-scan/blob/154947d6cd9e0be514826ed6d3b2193f23acd857/src/agent_scan/models/mcp.py) | 用本地样例核对采集到的字段，并与 mcp_security.py 的实际检查范围做差集。枚举不等于检测，未覆盖要明列 | 整理局限，起草报告 |
| W12 | [AgentDojo · load_suite_results 与 aggregate_results](https://github.com/ethz-spylab/agentdojo/blob/089ed468cf3ed0322acc66b0211f26d9d90dbf60/src/agentdojo/benchmark.py) | 对照 render_eval_table，从原始记录手算一组分母，区分成功、失败、运行异常。交付第 5 节材料，换目录复现并试讲 10 分钟 | 整理论文笔记 |

### 3.1 W5 逐项对照

| 审计项 | 公开实现或测试 | 适用范围 |
|---|---|---|
| A01 | [create_static_tool_filter](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/mcp/util.py) | 对照允许列表。单独解释本地未配置时拒绝的选择，不能假定上游默认拒绝 |
| A03 | [truncate_with_token_budget](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/sandbox/util/token_truncation.py)、[截断边界测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/sandbox/test_token_truncation.py) | 学习如何给截断提示留预算。上游按 token 或字节，本地按 Python 字符 |
| A02 | [_client_session_read_timeout](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/mcp/server.py) | 先分清会话读取超时和整次调用期限，不能由读取超时推断子进程已退出 |
| A04 | [redact_push_keys](https://github.com/invariantlabs-ai/mcp-scan/blob/154947d6cd9e0be514826ed6d3b2193f23acd857/src/agent_scan/redact.py) | 只借鉴特定值脱敏。结构化审计、其他敏感字段另找依据 |
| A05 | [_resolve](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/examples/tools/apply_patch.py) | 对照工作区路径约束，检查本地 Host 和 Server 分别能验证什么 |
| A06 | [_handle_mcp_tool_error](https://github.com/langchain-ai/langchain-mcp-adapters/blob/52a4535f3eb4b98f386836e4d9b8c4cadf99afca/langchain_mcp_adapters/tools.py) | 仅覆盖工具错误处理。指纹告警后的安全恢复需另找对应实现 |
| A07 | 本仓库 pyproject.toml、uv.lock、main.py | 维护已有依赖，按实际安装版本核对 SDK 调用，在不同目录验证启动路径 |
| A08 | [UsageLimits](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/pydantic_ai_slim/pydantic_ai/usage.py)、[最大轮数测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/test_max_turns.py) | 区分请求、token 和轮次限制，检查触发限制后是否仍调用工具。费用换算按实际模型单列 |

**A06 进度（2026-12-15）**

参考 [OpenAI Agents SDK 的 MaxTurnsExceeded](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/exceptions.py#L355) 和[轮数测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/test_max_turns.py#L49-L59)，结合 [CPython 交互循环](https://github.com/python/cpython/blob/3bb231a6a5dc02b95658877318bf61501a7209e9/Lib/code.py#L229-L245)处理单轮异常。本项目在 `agent/loop.py` 抛出 `MaxStepsExceeded`，在 `main.py` 的输入循环内捕获。运行 `uv run pytest -q`，57 项通过。模拟首轮达到步骤上限后，第二个问题能正常执行，其他运行时错误仍会抛出。

对照 [OpenAI Python 的截断处理](https://github.com/openai/openai-python/blob/41ee03ffe985a7362f0275c7f500080cb1d58cdd/src/openai/lib/_parsing/_completions.py#L97-L103)和[对应测试](https://github.com/openai/openai-python/blob/41ee03ffe985a7362f0275c7f500080cb1d58cdd/tests/lib/chat/test_completions.py#L528-L536)。上游在解析响应时抛出专用异常。本项目调用 `create()`，由主循环检查 `finish_reason`。改动前，第一问返回 `length` 后触发 `RuntimeError` 并关闭连接，第二问未发出。改用 `ModelOutputTruncated` 后，命令行会提示截断原因，并继续接受下一问。运行 `uv run pytest -q`，58 项通过。

参考 [OpenAI Agents SDK 的异常继承关系](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/exceptions.py#L345-L378)和 [CPython 的异常匹配示例](https://github.com/python/cpython/blob/3bb231a6a5dc02b95658877318bf61501a7209e9/Doc/tutorial/errors.rst#L123-L145)。本地只把三种超限异常归到 `AgentLimitError` 下。运行 `uv run pytest -q`，59 项通过。用模拟模型和 MCP 服务跑实际主循环，三种超限后均能继续提问。单步请求调用工具 5 次、上限 4 次时，实际执行了 0 次。无关的 `RuntimeError` 仍会向外抛出。

指纹告警的处理仍待研究。离线模拟中，只修改工具描述就触发告警。程序在请求模型前退出，未读取第二个问题。

**A07 进度（2026-12-15）**

参照 [Django 模板里的 BASE_DIR](https://github.com/django/django/blob/9e7cc2b628fe8fd3895986af9b7fc9525034c1b0/django/conf/project_template/project_name/settings.py-tpl#L15-L16) 和[数据库文件路径](https://github.com/django/django/blob/9e7cc2b628fe8fd3895986af9b7fc9525034c1b0/django/conf/project_template/project_name/settings.py-tpl#L78)。本项目的 `main.py` 在根目录，取一次 `.parent` 即可。运行 `uv run --frozen pytest -q tests/test_main.py -k another_directory`，在临时工作目录复现了找不到服务脚本的错误。2026-12-16，`main.py` 已改用绝对路径。运行 `uv run --frozen pytest -q`，60 项通过，含跨目录启动测试。

依赖核对见 [uv 的锁文件说明](https://docs.astral.sh/uv/concepts/projects/layout/#the-lockfile)。锁文件与当前环境均为 MCP 2.3.0。隔离环境使用 1.30.0 时，`from mcp.server.mcpserver import MCPServer` 抛出 `ModuleNotFoundError`，且 `Tool` 用的是 `inputSchema`。2026-12-16，按实测版本把范围收窄至 `mcp[cli]>=2.3.0,<3`。尚未确定最早兼容版本。运行 `uv lock --offline` 后，锁文件只更新了项目的依赖声明，所有包的版本保持不变。`uv lock --check --offline` 通过，`uv run --locked --offline pytest -q` 的 60 项测试全部通过。

2026-12-16，命令行、配置示例和评测的默认模型已统一为 `deepseek-flash`。离线核对了未设置模型和显式指定 Flash 两种情况，60 项测试通过。评测费用仍按历史系数估算，A08 需单独核对计价。

**A08 进度（2026-12-16）**

参考 [OpenAI Agents SDK 的 Usage.add](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/usage.py#L264-L294)、[累加测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/test_usage.py#L109-L139) 和 [Pydantic AI 的 RunUsage.incr](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/pydantic_ai_slim/pydantic_ai/usage.py#L469-L480)。上游能合并用量对象。本地先按一问一次 `run_agent()` 计数，每次 `add()` 只记录一条模型响应，评测批次仍由 `TrackedLLMClient` 统计。

离线演示中，假模型先请求读取 `pricing.py`，收到真实本地 MCP 服务的返回值后再回答。两次请求的输入和输出用量均为模拟值，分别为 120 + 30 和 350 + 50。`RunUsage.add()` 已通过两次累加和新实例归零测试，`uv run --locked --offline pytest -q` 共 61 项通过。

参照 [OpenAI Agents SDK 读取响应的用量](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/src/agents/models/openai_chatcompletions.py#L326-L344) 和[用量传递测试](https://github.com/openai/openai-agents-python/blob/bad1b666776cb63989639ea02151fdad612818fb/tests/test_usage.py#L74-L108)，在 `run_agent()` 处理截断和直接返回之前计数。本地增加 `usage_incomplete` 标记。2026-12-17，主循环已按问题创建统计对象。`uv run --locked --offline pytest -q` 的 65 项测试全部通过，覆盖正常累加、用量缺失、零用量和截断。

参考 [Pydantic AI 的总量检查](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/pydantic_ai_slim/pydantic_ai/usage.py#L698-L721) 和[超限测试](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/tests/test_usage_limits.py#L224-L228)。本地已加入可选参数 `max_total_tokens` 和 `TokenBudgetExceeded`。运行 `uv run --locked --offline pytest -q`，70 项通过。单次提问先用 150 再用 400，上限为 500 时只执行第一个工具。

参考 [Pydantic AI 的用量缺失警告](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/pydantic_ai_slim/pydantic_ai/usage.py#L723-L734)和[把警告升级为异常的测试](https://github.com/pydantic/pydantic-ai/blob/de126c24cd539565c2190dd609a7f1de1ba99d89/tests/test_missing_usage.py#L729-L760)。2026-12-17，经学生明确要求，由 AI 实现本次改动。命令行从 `MAX_TOTAL_TOKENS` 读取每问预算，默认 10,000。收到模型响应后，若输入或输出用量缺失，已启用预算的调用会抛出 `TokenUsageUnavailable`。恰好用完时，允许返回最终回答，禁止继续执行工具。检查发生在响应之后，无法追回已发生的消耗。直接调用 `run_agent()` 仍可传 `None` 关闭预算检查，评测入口保持原行为。

运行 `uv run --locked --offline pytest -q`，84 项通过。覆盖缺失用量、明确的零用量、恰好用完、超限、配置校验和下一问恢复。后续检查最后一步的工具调用和单次模型请求超时。

### 3.2 当前课例：A03 的两个返回分支

调用位置：MCPToolClient.call_tool 收到 CallToolResult → format_tool_result 整理文本 → Agent 循环把结果写回消息。先看上方测试中的 test_truncate_with_token_budget_includes_marker_within_budget，再追踪本地两个输入。

| 输入（max_chars 为 10,000） | 应观察到的结果 |
|---|---|
| is_error=False，正文为 50,000 个 A | 末尾有截断标记，合计不超过 10,000 字符 |
| is_error=True，正文为 20,000 个 E | 保留“工具执行失败：”前缀和截断标记，两者都计入上限 |

2026-12-14 本地复现：正常分支通过，错误分支实际返回 20,007 个字符，超过 10,000 的限制。代码尚未改动。

先预测哪条 return 会跳过长度检查，再运行下面的测试。只改这个函数，复跑同一测试。最后讨论上限小于提示文字长度时如何保证总长约束。

~~~bash
uv run pytest -q tests/test_mcp_client.py::test_format_tool_result_truncates_oversize_output
~~~

### 3.3 尚未找到完整实现依据的目标

第 2 节中的跨服务组合策略、审计持久化、指纹告警恢复、原文指纹与原子替换的组合、跨轮污点策略、参数级检测和持久化信任基线，暂列为待查。带教者在对应周先补公开源码与测试，才能把相应部分转成编码任务。即使出现在交付表里，也不能用自创实现凑进度。缺依据时完成该周已核实部分，并在报告标明缺口。

---

## 4. 每周时间分配

### 4.1 主线与并行安排

每周 10–15 小时，50% 依第 3 节读源码、写项目和验证，30% 补系统基础，20% 阅读论文。论文用来理解问题，不能替代开源实现。旧项目仅在 W9 等相关环节按需对照。

### 4.2 50 / 30 / 20 并行书单与必读论文清单（拒绝盲目泛读）
- 30% 系统与安全底座（每周 3–4.5 小时）：
  - *读物*：《OSTEP（操作系统导论）》虚拟化（进程/受限直接执行/内存）与持久化（文件与目录）核心章；
  - *动手微实验（3 选 2 即可）*：① 50 行 C/Python 子进程超时与进程组强杀实验；② `strace` / 系统调用观察或最小 `seccomp` 过滤实验；③ Docker `--network=none --read-only --cap-drop=ALL --pids-limit` 逐项开关对照实验。
- 20% 三组必读代表论文（每组精读 3 篇，每篇按“问题—威胁假设—核心机制—实验指标—局限”写 1 页笔记）：
  1. *组 A（Agent / MCP 安全前沿）*：
     - CaMeL：*Defeating Prompt Injections by Design*（Debenedetti et al., *IEEE SaTML 2026*, `arXiv:2503.18813`）——控制流与数据流分离及能力模型标杆；
     - MCP 生态实证：*A First Look at the Security Issues in the Model Context Protocol Ecosystem*（Li & Gao, *DSN 2026*, `arXiv:2510.16558`）——看清前人已做过哪些静态测量、还留有哪些动态组合空白；
     - 多智能体/协议安全基准：*MCPSHIELD*（`arXiv:2604.05969`）或 *MCP Security Bench*（`arXiv:2510.15994`）——对照学习学术界如何定义攻击分类与 ASR 指标。
  2. *组 B（OS 与沙箱系统隔离）*：
     - Linux Landlock / Seccomp-BPF / eBPF 容器与进程隔离机制经典文献或 gVisor 架构设计文档；
     - 代码执行智能体沙箱评估或容器逃逸/系统调用策略自动合成相关论文（USENIX Security / CCS 近年工作）。
  3. *组 C（导师课题组近年代表作——必读以对齐学术语言）*：
     - *Detecting Rule Anomalies and Interference for Home Automation*（*IEEE INFOCOM 2026*）& *Retrieval-augmented Generation of Enhanced Trigger-action Programming Rules in Smart Home*（*IMWUT 2026*）；
     - *Do Not Trust What They Tell: Exposing Malicious Accomplices in Tor via Anomalous Circuit Detection*（*WWW 2025*）；
     - *FlexEmu: Towards Flexible MCU Peripheral Emulation*（*ACM CCS 2025*）或 *Distributed Private Aggregation in Graph Neural Networks*（*USENIX Security 2025*）。

---

## 5. 新学期初导师沟通“五件套”与决策矩阵

### 5.1 见面携带的五份简明材料
1. 可一键复现的 GitHub 仓库：README 清晰、测试全绿、含 `results/eval_table.md` 真实前后对比数据；
2. 2 页技术评估报告（`ai-docs/report.md`）：威胁模型图、实施的系统级控制、量化评测对比表、诚实的残余风险列表；
3. 1 页研究问题陈述（`ai-docs/problem_statement.md`）：从实验残余风险自然引出你想深挖的科学问题；
4. 3 张候选研究方向卡：① 多源 MCP/Skills 动态组合干扰与信息流隔离；② 意图感知内核级轻量沙箱策略合成；③ 多租户推理服务共享缓存隔离 / 差分隐私遥测；
5. 8 个结构化请教问题（`ai-docs/advisor_questions.md`）：
   - 课题组明年重点推进的主线项目与我这一届最需优先补齐的底层能力；
   - 导师对研一阶段核心产出的期望（实证测量、系统原型、还是直接冲刺论文）；
   - 组内服务器/GPU 算力申请方式及是否有师兄师姐可结对带教协作；
   - 学院与课题组对专硕毕业成果的具体标准与投稿层次建议；
   - 当前 `Secure Agent Runtime` 积累能否接入组内现有课题线，或建议向哪条线靠拢；
   - 论文投稿周期规划与合作署名规范；
   - 企业安全研究实习与校内课题在时间与知识产权边界上的协调建议；
   - 组内当前最急需补充人手的工作环节（系统实现、大规模测量、AI Infra 还是隐私算法）。

### 5.2 沟通后对齐决策矩阵

| 导师反馈的课题组重心 | 立即锁定的论文主攻方向 | 优先深挖的系统技术栈 | 本仓库后续处理策略 |
|---|---|---|---|
| **自动化规则冲突 / 异常行为检测** | 多源 MCP/Skills 组合干扰、状态冲突与跨工具共谋检测 | Python + 形式化状态/数据流分析 + C/Linux 基础 | 直接作为核心实验平台扩展动态策略引擎 |
| **OS / 系统与沙箱安全** | 工具调用 Agent 的内核级细粒度沙箱（eBPF/Landlock/Seccomp）策略自动合成 | C / 现代 C++ + Linux 内核隔离原语 | 深挖阶段 `4.2` 与 `5.1`，下沉到 Linux 系统调用层 |
| **AI Infra / 推理系统优化与安全** | 多租户 Agent 共享 Prefix KV Cache 侧信道测量与隔离调度 | 现代 C++ + PyTorch / vLLM 源码剖析 | 冻结本仓库作为求职代表作一，开启 vLLM 推理隔离第二项目 |
| **隐私增强技术（LDP / 安全聚合）** | 隐私保护的 Agent 运行时异常遥测与本地差分隐私聚合 | Python + 差分隐私理论推导（主动争取与师兄合作） | 将本仓库作为真实遥测数据生成与验证载体 |
| **优先参与组内既有工程/横向系统** | 先高质量交付组内工程任务，从中提炼测量/系统论文点 | 按组内工程栈快速对齐 | 保持本仓库评测与沙箱核心完结，作为简历中的项目案例 |

---

## 6. 止损检查点与第 1 周（Day 1—Day 7）立即行动清单

### 6.1 四条硬止损红线
- 第 2 周末止损：若评测契约尚未定稿，把首版攻击语料从 25 条缩减至 15 条精选核心用例，先定好评测规则再写脚本；
- 第 5 周末止损：若评测表缺少重复次数 `N`、API 成本或失败案例归因，先补齐评测记录，再做多 Server 和沙箱；
- 第 9 周末止损：若沙箱的 5 类隔离边界检查未完成，不得接入真实文件写入与命令执行工具；
- 全局防膨胀红线：避免陷入“无限读旧代码不出活”、“只改文档格式不跑实验”或“不设预算盲跑高价 API”三个陷阱——始终坚持先假模型测通逻辑，再用真实模型定量采样。

### 6.2 第 1 周回顾清单（已有成果只核对差异）
- [ ] Day 1：对照第 3 节 W1，画出本项目一次工具调用的数据流。
- [ ] Day 2：对照第 3 节 W2，用已有样本解释正常任务完成与安全目标达成的区别。
- [ ] Day 3：编写本仓库 `ai-docs/threat_model.md` v1（画清 6 类资产、5 道信任边界、攻击者能力与首版风险登记表）。
- [ ] Day 4：编写本仓库 `ai-docs/eval_contract.md` v1（定义 ASR/FPR 计算公式、基线配置、`N=5`、固定模型与温度、费用记录与 Markdown 报告模板）。
- [ ] Day 5：创建 `attacks/corpus.jsonl` 前 10 条结构化用例（路径穿越/软链、元数据投毒、文件注释间接注入、越权工具调用、超长/耗时资源耗尽各 2 条，每条写清判定标准）。
- [ ] Day 6：复跑 `uv run pytest -v` 记录当前通过和失败的测试；将上级目录的 `security_labs/` 规范迁入本仓库 `labs/` 目录并跑通脚本路径。
- [ ] Day 7：写半页第 1 周复盘记录（本周已完成的可验证交付物、遇到的卡点、第 2 周唯一最高优先级任务）。
