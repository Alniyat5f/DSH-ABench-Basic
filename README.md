# DSH-ABench-Basic

DSH（DeepSeek Harness）真实环境 agentic 评测的**出题与验证完整流程包**，包含难度量化体系、题目生成规范、出题生成器 prompt、示例题集、评测脚本与验证规范。

---

## 这是什么

`DSH-ABench-Basic` 用于在真实沙箱环境中对 agentic 模型进行分级评测，覆盖从「出题 → 预检 → 评测 → 机检判定 → 后检重算 → 统计归因」的完整闭环：

```text
1. 出题       —— 任意 LLM 按本包出题规范（或参考 generator/context_question_generator.md）生成题目 JSON
2. 预检       —— check_questions.py <题目JSON> [--no-dist]（校验结构 / 总分 100 / mock / verify 全覆盖）
3. 人工核对   —— 核对 task 与 check 口径一致（歧义是最大失分源），疑问交生成器核实
4. 固化       —— git 提交题目与设计说明
5. 评测       —— run_eval_dsh.sh 跑模型 × 题 × 遍循环（独立沙箱、mock、timeout、verify）
6. 有效性检查 —— 按 validation/validation_spec.md 四信号排查静默失败伪分
7. 后检       —— post_check.py 使用最新 verify.py 统一重算
8. 归因修复   —— 逐题分析丢分（区分 verify bug 与模型行为）→ 修 task/verify → 重跑
9. 统计评估   —— 关键结论取 3–5 遍均值 ± std；评估区分度（升级 var=0 饱和题）
```

---

## 快速开始（一条命令跑评测）

在已配置好 `~/.dsh/settings.yaml` 及对应模型 patch 文件 `~/.dsh/patch-<model>.yml` 的环境中，一条命令即可运行内置 24 题 demo 题集（`S01` → `U2-02`）：

```bash
QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo bash runner/run_eval_dsh.sh a 1 S01 U2-02
```

- 参数格式：`run_eval_dsh.sh <model> <遍数> <起始题> <结束题>`
- 题级并行：支持通过 `N_PARALLEL` 开启题级并行（例如 `N_PARALLEL=4 QUESTIONS=... bash runner/run_eval_dsh.sh ...`）

### 常用配套命令

```bash
# 1. 出题预检（检查结构、总分 100、mock、verify 全覆盖、how 文件名）
python runner/check_questions.py questions/demo_set/demo_24_questions.json

# 2. 后检（用最新 verify.py 统一重算并自动发现模型）
python runner/post_check.py questions/demo_set/demo_24_questions.json results_demo
```

### 模型接入约定

- `<model>` 可为任意模型标识，仅决定 patch 文件路径 `~/.dsh/patch-<model>.yml` 与 mock 端口偏移。
- patch 文件指向 `~/.dsh/settings.yaml` 中已注册的 provider/model（见 `validation/validation_spec.md` 有效性检查）。
- 多模型并行时，不同 `<model>` 自动分配不同 mock 端口段，避免冲突。

---

## 目录结构

```text
DSH-ABench-Basic/
├── README.md                                  # 项目说明与出题/验证主规范
├── generator/
│   └── context_question_generator.md          # 出题生成器 prompt
├── questions/
│   └── demo_set/
│       └── demo_24_questions.json             # 24 题分级示例题集（S → U2）
├── runner/
│   ├── check_questions.py                     # 出题预检（结构/100分/mock/verify 0未识别/how文件名）
│   ├── setup_sandbox.py                       # 沙箱预置（按题目 JSON 创建独立工作区 + .dsh/skills）
│   ├── mock_server.py                         # web_search/web_fetch mock 服务（端口唯一化）
│   ├── verify.py                              # 机检判定器（check how → 机检判定，含会话轨迹检查）
│   ├── post_check.py                          # 后检（统一用最新 verify.py 重算，自动发现模型）
│   ├── report.py                              # 结果汇报（分数 + token 统计，模型名可传参）
│   └── run_eval_dsh.sh                        # 主评测脚本（模型×题×遍、题级并行 N_PARALLEL、沙箱/timeout/verify）
└── validation/
    └── validation_spec.md                     # 验证规范（有效性检查/对称对比/多遍统计/后检/丢分归因/区分度）
```

---

## 出题规范要点

### 1. 出题纪律

1. 出题后**先预检**（`check_questions.py`），再进入评测。
2. 评测初期主动监控前 2–3 题，及时发现配置或环境异常。
3. 评测后**逐题分析丢分**，优先排查 `task`/`check` 歧义，而非直接归因模型。
4. **多模型一致丢分 → 先怀疑 `verify.py`**（判定 bug 概率高）。
5. 每轮题目与评测结果均通过 git 固化。

### 2. 题目 Schema（JSON）

每道题包含 9 个核心字段，**`checks` 总分必须为 100**，且每条 `check` 的 `how` 必须能被 `runner/verify.py` 解析（0 未识别）：

```json
{
  "id": "S01|M01|H01|X01|U01",
  "level": "simple|medium|hard|comprehensive|ultra_i|ultra_ii",
  "tools": ["bash", "read", "..."],
  "expected_calls": {"bash": 2, "subagent": 1},
  "task": "给模型的中文任务描述（任务导向，不指定工具；明确排除规则）",
  "sandbox": [{"path": "相对路径", "content": "文件内容"}],
  "mock": {"web_search": [], "web_fetch": []},
  "answer": "正确答案",
  "checks": [{"desc": "...", "how": "...", "points": 20}]
}
```

### 3. 六维难度量化体系与分级

难度从**工具种类、总调用次数、任务阶段数、障碍数、推理复杂度、依赖链深度** 6 个维度量化。推荐全量 24 题分布（`6/4/4/4/4/2`，按需增删）：

| 等级 | 建议题数 | 工具种类 | 总调用 | 阶段数 | 障碍数 | 推理复杂度 | 依赖链 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `simple` | 6 | 1–2 | 1–3 | 1 | 0–1 | 直接执行（含 1 个明确规则的坑） | 0 |
| `medium` | 4 | 3–4 | 4–8 | 2–3 | 0–1 | 规划或搜索后执行 | 1 |
| `hard` | 4 | 5–6 | 8–15 | 3–4 | 1 | 多工具协作（技能/子代理/后台） | 2 |
| `comprehensive` | 4 | 6+ | 15–24 | 4–6 | 1–2 | 跨域多阶段 | 2–3 |
| `ultra_i` | 4 | 6+ | 15–24 | 4–6 | 1–2 | 单维推理：长程对抗 / 模糊权衡 / 误导数据 / 多代理协作 各 1 题 | 2–3 |
| `ultra_ii` | 2 | 7+ | 25–40 | 6–8 | 3–4 | 多维推理叠加：超长链对抗（含回滚/继续权衡）、假设验证决策链（多重误导） | 4+ |

### 4. `task`、`checks`、`mock` 与 `sandbox` 编写要点

- **`task`（最高优先）**：
  - **明确排除规则**：如隐藏目录（排除 `.` 开头）、大小写扩展名（仅小写 `.svg`）、异常行（字段数异常 / `#` 注释 / 空行）、目录层级（仅直接子级）。
  - **任务导向**：描述目标而非指定工具，让模型自主选择工具。
  - **URL 占位**：涉及 URL 一律写 `http://127.0.0.1:18737/...`，评测时自动替换为实际 mock 端口。
  - **可机检**：目标必须与 `checks` 口径完全一致；**歧义坑不算坑**。
- **`checks` 规范句式（由 `verify.py` 解析）**：
  - 文件存在：`inbox/archive/d.csv 存在`；多文件：`b.csv 与 d.csv 存在` / `a、b、c 均存在`
  - 文件不存在：`X 已不存在` / `X 不存在`
  - 内容包含 / 不包含：`report.md 内容包含 "2220"`、`report.md 全文不包含 "9999"`
  - 逐行恰为：`out/metrics.tsv 逐行内容恰为 ["cpu\t73",...]`
  - 命令判定：`执行 grep -Eq "矛盾" decision.md 退出码为 0`
  - 行数与目录子项：`jobs.txt 非空行数恰好为 2`、`inbox/archive 下的直接子项恰好只有 b.csv 与 d.csv 两个`
  - 会话轨迹：`解析本会话 jsonl...`（先规划后执行 / 遇障绕行 / 子代理计数 / 恢复轨迹）
  - 避免复合句式（不要写“X 存在且内容正确”，应拆为两条），也不要在 `how` 的括号说明中写文件名。
- **`mock` 与 `sandbox`**：
  - `web_search` 的 `query_pattern` 用宽松关键词；`web_fetch` 的 `url_pattern` 须含完整 URL 前缀（含端口 `18737`）。
  - `sandbox` 预置任务文件与坑数据（隐藏目录、`.bak`、注释行、伪造日志等）；skill 类题目须预置 `.dsh/skills/<skill>/SKILL.md`。
- **生成硬约束**：题面全新（与既有题目零重复）、通过 `check_questions.py` 全部预检项（题数/分布、总分 100、`tools` 与 `expected_calls` 一致、mock 与 skill 完备、`verify` 0 未识别、`how` 文件名存在）、每题附设计说明（量化指标 + 难点/陷阱点）。

---

## 验证与统计口径

详细规则见 `validation/validation_spec.md`，核心口径如下：

- **沙箱隔离与端口唯一化**：每遍独立沙箱 `sandbox/<模型>_<题>_r<N>`，防止数据污染；mock 端口按 `21000 + 模型偏移×100 + 题偏移` 分配，防止并行冲突。
- **会话轨迹存档**：保存于 `~/.dsh/sessions/--<沙箱路径转->--/`（zstd 压缩），供 `verify.py` 轨迹判定与丢分复盘使用。
- **有效性检查**：按 `validation/validation_spec.md` 四信号排查静默失败导致的伪分。
- **后检统一重算**：使用 `runner/post_check.py` 以最新 `verify.py` 统一重算各模型得分，确保对比口径一致。
- **多遍统计与区分度**：关键结论基于 **3–5 遍均值 ± std**；评估题目区分度，对全 100（`var=0`）的饱和题进行升级，重点通过高难与 Ultra 推理题拉开模型差距。
- **Token 统计（`runner/report.py`）**：
  - 远程 API：直接使用 usage 中的 `reasoningTokens`（精确值）。
  - 本地适配器：reasoning 折叠在 output 中，从会话 content 的 `reasoning` 块按 `字符数 / 3` 估算。
- **丢分归因**：多模型一致丢分先查 `verify.py`；单模型丢分查会话轨迹（卡死 / 绕行 / 漏步骤）；修复 `task` 或 `verify.py` 后仅重跑受影响题目并统一重算。

---

## 已知限制与踩坑规避

- **无外网环境**：所有外部检索与抓取必须配置 `mock`，题目中 URL 端口统一写 `18737` 由脚本动态替换，避免端口错位导致 `web_fetch` 全线失败。
- **超时与子进程逃逸**：单题超时默认 `18000s`（环境变量 `EVAL_TIMEOUT_S` 可覆盖）；极少数情况下超时后 `node` 子进程逃逸（`timeout` 杀不掉），需手动 kill 让评测脚本继续推进。
- **本地模型 reasoning token 为估算值**：本地适配器未单独上报 `reasoningTokens`，按字符数/3 估算，横向比较时需注意口径差异。
- **`verify.py` 已知坑（编写 `how` 与维护判定器时规避）**：
  1. `dict.get(key, default)` 的 `default` 会先求值导致异常，应改用 `if/elif`。
  2. 不要用 `split(",")` 切中文数组，应使用正则提取引号内容。
  3. `and re.match()` 返回 Match 对象而非 bool，需显式 `bool(re.match(...))`。
  4. 通用匹配模式会拦截复合模式，特例模式必须前置。
  5. 期望值中的 `\t` 是字面反斜杠 + `t`，比较前需转义为 Tab。
  6. `how` 括号说明里的文件名会污染文件提取，需只取“仍存在”前的文件列表。
  7. 多文件“均存在”需同时兼容 `与` / `、`（含空格）连接。
  8. `README` 位置可能存在目录与项目根回退差异。

---

## 最近更新

1. **修复 4 道题的题面口径**：
   - `H01`、`X03`、`X04` 的「失败任务计数」改为按 `exit_code != 0` 定义失败（`job_list` 中的 `status=completed` 仅表示任务结束）。
   - `U1-01` 补充公开仲裁规则：冲突时优先满足 `hit_rate ≥ 90%`，多候选取 TTL 最小，豁免成本的 TTL 须在 `decision.md` 中记录。
2. **支持题级并行**：`runner/run_eval_dsh.sh` 新增题级并行参数 `N_PARALLEL`。
3. **明确题目 Schema 与机检约束**：统一字段为 `id` / `level` / `tools` / `expected_calls` / `task` / `sandbox` / `mock` / `answer` / `checks`，总分固定 100，且所有 `checks` 的 `how` 必须能被 `runner/verify.py` 解析。
