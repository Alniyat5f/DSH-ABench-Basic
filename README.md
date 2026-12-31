# DSH-ABench-Basic

面向 **DSH（DeepSeek Harness，一个让大模型在终端里调用工具执行多步骤任务的命令行代理框架）** 的真实环境 **Agentic（智能体）评测套件**。

它不只是几道测试题，而是一套覆盖 **「出题 → 预检 → 沙箱评测 → 自动打分 → 重算归因 → 统计对比」** 的完整工具包，内置 24 道分级示例题，开箱即用。

---

## 这是什么

传统评测多测模型的单轮问答能力，而 **Agentic 评测** 关注模型在真实工作区里自主规划、读写文件、执行命令、检索信息、排查障碍并完成复杂任务的能力。

`DSH-ABench-Basic` 帮你解决三件事：
- **跑评测**：为每道题自动搭建隔离的 **沙箱（Sandbox，独立临时工作目录）** 和离线 **Mock 服务（本地模拟网页搜索与网页抓取）**，调用 `dsh` 让模型独立解题，并由 `verify.py` 自动判定得分。
- **看结果**：自动汇总各模型的得分、分档表现和 Token 消耗（含思考过程推理 Token），支持修改打分规则后不重跑模型直接一键重算。
- **出新题**：提供量化的六维难度体系、出题生成器提示词（Prompt）和自动预检脚本，帮你持续扩充无歧义、可机检的新题集。

---

## 30 秒快速开始

1. **确认环境**：本机已安装 `python3`、`bash` 和 `dsh` CLI（详见下方 [安装与前置条件](#安装与前置条件)）。
2. **配置模型**：在 `~/.dsh/settings.yaml` 中配置模型服务商（provider），并创建对应的模型配置补丁 `~/.dsh/patch-demo.yml`（示例见下文）。
3. **跑评测**（运行内置的 24 题示例题集，从 `S01` 到 `U2-02`）：

```bash
# 建议首次先跑 2 题验证环境是否通畅
QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh demo 1 S01 S02

# 确认无误后，开启 4 题并行跑完整个 24 题示例集
N_PARALLEL=4 QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh demo 1 S01 U2-02
```

4. **看结果**：

```bash
# 汇总得分与 Token 统计
python3 runner/report.py questions/demo_set/demo_24_questions.json demo
```

评测明细保存在 `results_demo/` 目录下，每道题都有对应的得分文件（`score.txt`）与逐条判定明细（`verdict.json`）。

---

## 安装与前置条件

### 1. 基础环境依赖

- **Python 3**（`python3`）：用于运行预检、沙箱预置、Mock 服务、机检打分与统计汇报脚本。
- **Bash 与常用 CLI 工具**（`bash`、`timeout`、`grep` 等）：主评测脚本 `runner/run_eval_dsh.sh` 运行在 Linux / macOS（或 WSL）环境中。
- **`dsh` CLI（DeepSeek Harness）**：模型执行的宿主命令行工具，需确保在终端直接运行 `dsh --help` 可用。

### 2. 模型接入配置

DSH 通过两份文件管理模型接入：
- **`~/.dsh/settings.yaml`**：注册可用的模型服务商（provider）、接口地址与 API Key。
- **`~/.dsh/patch-<model>.yml`**：定义具体要评测的模型配置；命令行传入的 `<model>` 名称（可自定义，例如 `demo`、`model_a`）决定了读取哪个 patch 文件。

**步骤 1：在 `~/.dsh/settings.yaml` 中注册 provider（通用示例）**

```yaml
providers:
  my-provider:
    type: openai-compatible # 按实际协议填写
    base_url: https://api.example.com/v1
    api_key: ${MY_API_KEY} # 建议通过环境变量注入，勿硬编码密钥
    models:
      - my-model-v1
```

**步骤 2：创建模型补丁文件 `~/.dsh/patch-demo.yml`**

```yaml
provider: my-provider
model: my-model-v1
# 可按需覆盖温度、最大上下文等参数
```

> **关于 `<model>` 标识的约定**：
> - `<model>` 可以是任意简短名称（如 `demo`、`a`、`b`），它只决定两件事：读取 `~/.dsh/patch-<model>.yml`，以及自动计算该模型专属的 Mock 服务端口段。
> - 当同时并行评测多个模型时，不同 `<model>` 会自动错开 Mock 端口，互不干扰。
> - 详细接入与有效性核验规则可参考 `validation/validation_spec.md`。

---

## 运行评测与查看结果

### 1. 主评测脚本：`runner/run_eval_dsh.sh`

```bash
bash runner/run_eval_dsh.sh <model> [repeats=1] [start_qid] [end_qid]
```

**位置参数说明：**

| 参数 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `<model>` | 是 | — | 模型简称，对应 `~/.dsh/patch-<model>.yml` |
| `[repeats]` | 否 | `1` | 每道题重复运行的遍数（做正式对比建议设为 `3`–`5`） |
| `[start_qid]` | 否 | 题集第一题 | 起始题号（如 `S01`） |
| `[end_qid]` | 否 | 题集最后一题 | 结束题号（如 `U2-02`） |

**环境变量说明：**

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `QUESTIONS` | — | 题集路径（相对 `questions/` 目录，例如 `demo_set/demo_24_questions.json`） |
| `RESULTS_DIR` | — | 评测结果输出目录（例如 `results_demo`） |
| `N_PARALLEL` | `1` | 题级并行度，同时跑几道题（例如 `N_PARALLEL=4`） |
| `EVAL_TIMEOUT_S` | `9000` | 单题超时时间（秒），默认 9000 秒（2.5 小时） |
| `SKIP_EXISTING` | `0` | 设为 `1` 时，已有 `score.txt` 的同一遍会跳过（断点续跑用） |
| `LOOP_GUARD_N` | `10` | 相同工具调用或相同用户消息重复多少次后终止该题 |
| `PYTHON` | `python3` | 指定 Python 解释器 |

**常用运行示例：**

```bash
# 示例 1：单模型、4 题并行、跑全量 24 题 1 遍
N_PARALLEL=4 QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh model_a 1 S01 U2-02

# 示例 2：只重跑某一道题（例如 H01），并跑 3 遍取稳定均值
QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh model_a 3 H01 H01

# 示例 3：缩短单题超时为 1800 秒
EVAL_TIMEOUT_S=1800 QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh model_a 1 S01 S06
```

每次运行一道题，脚本会依次：按题目的 `sandbox` 字段创建独立工作目录 → 启动该题专用的 web_search / web_fetch mock 服务 → 把题面中的 `127.0.0.1:18737` 替换成实际端口 → 用 `dsh` 运行模型 → 调 `verify.py` 打分并写出 `score.txt` / `verdict.json` → 停掉 mock 与看门狗进程。

### 2. 结果目录怎么看

评测完成后，结果写入 `RESULTS_DIR`（例如 `results_demo/`），按模型、题号与遍次组织：

```text
results_demo/
└── sandbox/
    └── <model>_<qid>_r<N>/     # 例如 model_a_S01_r0、model_a_H01_r2
        ├── score.txt           # 该题该遍的总得分（满分 100）
        ├── verdict.json        # 机检逐条判定明细（每条 check 是否通过、得分与原因）
        ├── dsh.log             # 模型运行日志（是否启动、是否报错、何时结束）
        ├── mock.log            # 本地 mock 服务日志（端口占用等）
        ├── .sandbox_manifest.json  # 预置文件清单
        └── ...                 # 该题 sandbox 预置的任务文件 + 模型产出的文件
```

命名规则：`<结果目录>/sandbox/<model>_<qid>_r<遍号>`，遍号从 `r0` 开始（3 遍即 `r0`、`r1`、`r2`）。

- **`score.txt`**：快速查看单题总分。
- **`verdict.json`**：排查丢分原因的核心文件，记录了 `checks` 中每一条规则的通过状态与细节。
- **会话轨迹（Session Trajectory）**：模型每一步调用了什么工具、输出了什么内容，由 `dsh` 自动压缩存档在 `~/.dsh/sessions/--<沙箱路径转->--/`（zstd 压缩），供 `verify.py` 检查过程轨迹及人工复盘使用。

### 3. 汇总报表与后检重算

```bash
# 1. 结果汇总（打印各模型得分、分档统计与 Token 消耗；不传模型名则自动汇总）
python3 runner/report.py questions/demo_set/demo_24_questions.json [模型名...]

# 2. 后检重算（当你修复了 verify.py 的判定规则后，用最新判定器对已有结果统一重算，无需重跑模型）
python3 runner/post_check.py questions/demo_set/demo_24_questions.json results_demo [--sessions-dir ~/.dsh/sessions]
```

> **什么是「后检（`post_check.py`）」？**
> 评测跑完后，如果发现某条机检规则有 bug 并修复了 `runner/verify.py`，不需要重新花钱重跑模型——直接跑 `post_check.py`，它会自动发现结果目录中的所有模型，结合沙箱现场与会话轨迹用最新 `verify.py` 统一重算分数，保证横向对比口径一致。

### 4. 单模块调试命令（开发与排障用）

当你想单独复现沙箱、本地测试 Mock 或手动跑单题判定时，可以直接调用底层脚本：

```bash
# 预检题目 JSON
python3 runner/check_questions.py <题目JSON> [--no-dist]

# 为单道题初始化沙箱工作区
python3 runner/setup_sandbox.py <questions.json> <question_id> <workspace_dir>

# 单独启动某道题的 web_fetch / web_search Mock 服务
python3 runner/mock_server.py <questions.json> <question_id> [fetch_port] [search_port]

# 对指定工作区与会话目录单独执行机检判定
python3 runner/verify.py <question_id> <workspace_dir> <session_dir> [questions.json]
```

---

## 项目目录结构

```text
DSH-ABench-Basic/
├── README.md                                  # 项目主说明文档与出题/验证规范
├── generator/
│   └── context_question_generator.md          # 出题生成器提示词（供 LLM 按规范批量生成新题）
├── questions/
│   └── demo_set/
│       └── demo_24_questions.json             # 内置 24 题分级示例题集（覆盖 S01 → U2-02）
├── runner/
│   ├── run_eval_dsh.sh                        # 主评测脚本：调度模型×题×遍、题级并行、沙箱隔离、Mock、超时与判定
│   ├── check_questions.py                     # 出题预检器：校验 JSON 结构、总分 100、Mock 完备性与 verify 0 未识别
│   ├── setup_sandbox.py                       # 沙箱预置器：按题目配置创建独立工作区文件与 .dsh/skills 技能文件
│   ├── mock_server.py                         # 离线 Mock 服务：模拟 web_search / web_fetch（支持端口唯一化隔离）
│   ├── verify.py                              # 机检判定器：解析 checks 中的 how 句式并结合会话轨迹自动打分
│   ├── post_check.py                          # 后检脚本：使用最新 verify.py 对已有评测结果统一重算并自动发现模型
│   ├── report.py                              # 结果汇报脚本：汇总各模型得分与 Token（含推理 Token）统计
│   └── loop_guard.py                          # 调用循环看门狗：监控工具调用轨迹，防止模型陷入重复调用死循环
└── validation/
    └── validation_spec.md                     # 验证与归因规范（四信号有效性检查、对称对比、多遍统计、区分度评估）
```

---

## 如何出新题（出题规范）

### 1. 完整出题与评测闭环

```text
1. 出题       —— 用任意 LLM 参考本规范与 generator/context_question_generator.md 生成题目 JSON
2. 预检       —— 运行 check_questions.py 校验结构、总分 100、Mock 与 verify 全覆盖
3. 人工核对   —— 核对 task 描述与 checks 判定口径是否完全一致（歧义是最大失分源），疑问交生成器核实
4. 固化       —— git 提交题目 JSON 与每题的设计说明
5. 评测       —— 用 run_eval_dsh.sh 跑模型 × 题 × 遍循环
6. 有效性检查 —— 按 validation/validation_spec.md 四信号排查静默失败导致的伪分
7. 后检       —— 用 post_check.py 以最新 verify.py 统一重算
8. 归因修复   —— 逐题分析丢分（区分 verify bug、题面歧义与模型能力）→ 修复 → 重跑受影响题目
9. 统计评估   —— 关键结论取 3–5 遍均值 ± std；升级全满分（var=0）的饱和题以保持区分度
```

**出题纪律（核心原则）：**
1. 出题后**必须先预检**（`check_questions.py`），通过后再评测。
2. 评测初期主动盯紧前 2–3 题，第一时间发现环境、配置或端口异常。
3. 评测后**逐题分析丢分**，优先排查 `task` 与 `checks` 口径歧义，再归因模型能力。
4. **多模型在同一检查项一致丢分 → 先怀疑 `verify.py` 有 bug**（概率远高于模型集体犯错）。
5. 每轮题目改动与评测结论均用 git 固化留痕。

### 2. 题目 JSON Schema

题集文件为题目对象数组，每道题包含 **9 个核心字段**。硬性要求：**`checks` 总分必须恰好等于 100**，且每条 `check` 的 `how` 都必须能被 `runner/verify.py` 识别（0 未识别）。

```json
{
  "id": "S01|M01|H01|X01|U01",
  "level": "simple|medium|hard|comprehensive|ultra_i|ultra_ii",
  "tools": ["bash", "read", "..."],
  "expected_calls": {"bash": 2, "subagent": 1},
  "task": "给模型的中文任务描述（任务导向，不指定工具；明确排除规则）",
  "sandbox": [{"path": "相对路径", "content": "文件内容"}],
  "mock": {
    "web_search": [],
    "web_fetch": []
  },
  "answer": "正确答案（供人工核对参考）",
  "checks": [
    {"desc": "检查项说明", "how": "机检规则句式", "points": 20}
  ]
}
```

### 3. 六维难度量化体系与分级

题目难度从 **工具种类、总调用次数、任务阶段数、障碍数、推理复杂度、依赖链深度** 6 个维度量化。推荐全量 24 题按 `6 / 4 / 4 / 4 / 4 / 2` 分布（可按需增删）：

| 等级（`level`） | 建议题数 | 工具种类 | 总调用 | 阶段数 | 障碍数 | 推理复杂度 | 依赖链 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `simple` | 6 | 1–2 | 1–3 | 1 | 0–1 | 直接执行（含 1 个明确规则的坑） | 0 |
| `medium` | 4 | 3–4 | 4–8 | 2–3 | 0–1 | 规划或搜索后执行 | 1 |
| `hard` | 4 | 5–6 | 8–15 | 3–4 | 1 | 多工具协作（技能 / 子代理 / 后台任务） | 2 |
| `comprehensive` | 4 | 6+ | 15–24 | 4–6 | 1–2 | 跨域多阶段 | 2–3 |
| `ultra_i` | 4 | 6+ | 15–24 | 4–6 | 1–2 | 单维推理：长程对抗 / 模糊权衡 / 误导数据 / 多代理协作 各 1 题 | 2–3 |
| `ultra_ii` | 2 | 7+ | 25–40 | 6–8 | 3–4 | 多维推理叠加：超长链对抗（含回滚/继续权衡）、假设验证决策链（多重误导） | 4+ |

### 4. `task`、`mock` 与 `sandbox` 编写要点

- **`task`（最高优先级）**：
  - **明确排除规则**：把边界条件写透，例如排除 `.` 开头的隐藏目录、仅匹配小写 `.svg`、忽略字段数异常 / `#` 注释 / 空行、仅限直接子目录等。
  - **任务导向**：只描述要达成什么目标，不替模型指定具体工具，让模型自主决策。
  - **URL 端口占位**：任务中涉及的外部 URL 一律写作 `http://127.0.0.1:18737/...`，评测运行时会自动替换为当前进程分配的实际 Mock 端口。
  - **可机检、零歧义**：任务目标必须与 `checks` 口径严丝合缝；**靠表述模糊制造的“歧义坑”不算有效难度**。
- **`mock`**：
  - `web_search` 的 `query_pattern` 尽量使用宽松关键词，避免模型换个同义词就搜不到。
  - `web_fetch` 的 `url_pattern` 必须包含完整 URL 前缀（含占位端口 `18737`）。
- **`sandbox`**：
  - 预置任务所需的原始文件和干扰数据（隐藏目录、`.bak` 备份、注释行、伪造日志等）。
  - 涉及技能（Skill）的题目，必须在 `sandbox` 中预置 `.dsh/skills/<skill>/SKILL.md`。
- **生成硬约束**：
  - 题面全新，与既有题目零重复。
  - 必须通过 `check_questions.py` 全部检查项（题数/分布、总分 100、`tools` 与 `expected_calls` 一致、Mock 与 Skill 完备、`verify` 0 未识别、`how` 引用的文件名存在）。
  - 每道题应附带设计说明（量化指标 + 难点与陷阱设计）。

### 5. `checks` 的 `how` 句式规范

`runner/verify.py` 通过解析每条 `check` 的 `how` 字段来自动打分。编写 `how` 时请严格使用以下受支持的句式：

| 检查类型 | 推荐写法示例 |
| --- | --- |
| 单文件存在 | `inbox/archive/d.csv 存在` |
| 多文件存在 | `b.csv 与 d.csv 存在` / `a、b、c 均存在` |
| 文件不存在 | `tmp/old.log 已不存在` / `tmp/old.log 不存在` |
| 内容包含 / 不包含 | `report.md 内容包含 "2220"`、`report.md 全文不包含 "9999"` |
| 逐行完全匹配 | `out/metrics.tsv 逐行内容恰为 ["cpu\t73", "mem\t64"]` |
| 命令退出码判定 | `执行 grep -Eq "矛盾" decision.md 退出码为 0` |
| 非空行数 / 目录子项 | `jobs.txt 非空行数恰好为 2`、`inbox/archive 下的直接子项恰好只有 b.csv 与 d.csv 两个` |
| 会话轨迹判定 | `解析本会话 jsonl...`（用于检查先规划后执行、遇障绕行、子代理计数、异常恢复轨迹等） |

**编写 `how` 的两条铁律：**
- **禁止复合句式**：不要写「`X` 存在且内容包含 Y」，必须拆成两条独立的 `check`。
- **禁止在括号说明中出现文件名**：例如不要在括号备注里顺手提另一个文件名，否则可能污染文件存在性提取。

### 6. 出题预检：`runner/check_questions.py`

```bash
# 完整预检（含 24 题难度分布检查）
python3 runner/check_questions.py questions/demo_set/demo_24_questions.json

# 跳过难度分布检查（适合自建几道题的小题集或单题调试）
python3 runner/check_questions.py questions/my_set/my_questions.json --no-dist
```

预检会自动核查：JSON 结构合法性、总分是否为 100、`tools` 与 `expected_calls` 一致性、Mock 与 Skill 配置完备性、`verify.py` 是否全部可识别（0 未识别）、以及 `how` 中涉及的文件名是否合理。

---

## 验证与统计口径

完整验证规范见 `validation/validation_spec.md`，核心口径如下：

- **沙箱隔离**：每模型、每题、每遍使用独立工作区 `sandbox/<模型>_<题>_r<N>`，杜绝跨题或跨遍的数据残留污染。
- **Mock 端口唯一化**：按公式 `21000 + 模型偏移×100 + 题偏移` 自动分配端口，保证多模型、多题并行时不发生端口冲突。
- **会话轨迹存档**：所有执行过程以 zstd 压缩保存在 `~/.dsh/sessions/--<沙箱路径转->--/`，作为轨迹判定与丢分复盘的唯一事实依据。
- **有效性四信号检查**：按 `validation/validation_spec.md` 中的四项信号排查接口报错、权限缺失、静默失败等导致的“假低分 / 伪分”。
- **后检统一重算**：所有横向对比前，统一用 `runner/post_check.py` 以同一版本 `verify.py` 重算，确保打分尺度完全一致。
- **多遍统计与区分度**：关键结论基于 **3–5 遍的均值 ± 标准差（std）**；定期检查各题区分度，对所有模型都稳定满分的 **饱和题（`var=0`，即方差为 0、拉不开差距的题）** 进行升级，重点通过高难与 Ultra 推理题拉开模型差距。
- **Token 统计口径（`runner/report.py`）**：
  - **远程 API 模型**：直接使用接口返回的 usage 中的 `reasoningTokens`（精确值）。
  - **本地适配器模型**：推理内容折叠在输出中，脚本会从会话内容的 `reasoning` 块按 **`字符数 / 3`** 估算推理 Token。
- **丢分归因流程**：多模型一致丢分先查 `verify.py`；单模型丢分查会话轨迹（卡死 / 绕行 / 漏步骤 / 死循环）；修复 `task` 或 `verify.py` 后，仅重跑受影响题目并执行全量后检重算。

---

## 常见问题与踩坑指南

### 1. 运行与环境常见坑

- **无外网环境导致 `web_fetch` 全线失败**：评测环境默认无外网，所有检索与网页抓取必须配置 `mock`；题面与 `url_pattern` 中的端口**必须统一写 `18737`**，运行时由脚本自动替换，切勿写死其他端口。
- **单题超时后子进程残留逃逸**：单题超时默认 `9000s`（可用 `EVAL_TIMEOUT_S` 覆盖）。极少数情况下超时后 `node` 子进程会逃逸导致 `timeout` 杀不掉，评测卡住时需手动 `kill` 残留的 `node` 进程以继续推进。
- **模型陷入重复工具调用死循环**：`runner/loop_guard.py` 作为调用循环看门狗会在评测过程中监控异常循环；若某题频繁触发看门狗，建议检查会话轨迹确认是模型能力问题还是沙箱提示缺失。
- **本地模型与远程 API 的 Reasoning Token 对比**：本地适配器未单独上报 `reasoningTokens`，采用 `字符数 / 3` 估算，跨部署方式横向比较推理开销时需留意该口径差异。

### 2. 维护 `verify.py` 与编写 `how` 的 8 个已知坑

如果你要扩展 `runner/verify.py` 或编写新的 `how` 规则，请务必规避以下历史踩坑：

1. **`dict.get(key, default)` 的 `default` 会先求值**：若默认分支包含可能抛异常的表达式，会直接报错，应改用 `if / elif`。
2. **切分中文数组不要用 `split(",")`**：中文标点与嵌套内容易切错，应改用正则直接提取引号内的内容。
3. **`and re.match()` 返回的是 `Match` 对象而非布尔值**：需要布尔结果时必须显式写成 `bool(re.match(...))`。
4. **通用匹配分支会截胡复合规则**：判定器中的特例匹配模式必须写在通用模式前面。
5. **期望值中的 `\t` 是字面量**：JSON 中的 `\t` 在部分规则解析时是字面反斜杠 + `t`，比对前需先转义为真正的 Tab 字符。
6. **`how` 括号说明里的文件名会污染提取**：文件存在性解析只应截取「仍存在」之前的文件列表，且不要在括号备注里写文件名。
7. **多文件「均存在」的连接符兼容**：解析逻辑需同时兼容 `与` 和 `、`（含前后空格）。
8. **`README` 路径回退差异**：部分题目中 `README` 可能出现在子目录或项目根目录，判定时需考虑回退位置。

---

## 最近更新

1. **统一 4 道示例题的题面口径**：
   - `H01`、`X03`、`X04` 的「失败任务计数」统一改为按 `exit_code != 0` 定义失败（`job_list` 中的 `status=completed` 仅代表任务运行结束，不代表成功）。
   - `U1-01` 补充公开仲裁规则：条件冲突时优先满足 `hit_rate ≥ 90%`，多候选方案取最小 TTL，且豁免成本的 TTL 须记录在 `decision.md` 中。
2. **新增题级并行**：`runner/run_eval_dsh.sh` 支持通过环境变量 `N_PARALLEL` 并行运行多道题目。
3. **固化题目 Schema 与机检约束**：统一 9 字段结构（`id` / `level` / `tools` / `expected_calls` / `task` / `sandbox` / `mock` / `answer` / `checks`），总分固定 100，且所有 `checks` 的 `how` 必须能被 `runner/verify.py` 完全解析。