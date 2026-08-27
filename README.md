# DSH-ABench-Basic — DSH 分级 Agentic 评测：出题与验证流程包

DSH（DeepSeek Harness）真实环境 agentic 评测的**出题与验证完整流程包**：
难度量化体系、题目生成规范、评测脚本与验证规范。自包含——本文件即出题与验证主规范。

## 目录

```
validation/
  validation_spec.md                 验证规范（有效性检查/对称对比/多遍统计/后检/丢分归因/区分度）
runner/
  check_questions.py   出题预检（结构/checks 100/mock/verify 覆盖 0 未识别/how 文件名）
  setup_sandbox.py     沙箱预置（按题目 JSON 创建独立工作区 + .dsh/skills）
  mock_server.py       web_fetch/web_search mock 服务（端口唯一化）
  verify.py            判定器（check how → 机检判定，含会话轨迹检查）
  post_check.py        后检（统一最新 verify 重算，自动发现模型）
  report.py            结果汇报（分数 + token 统计，模型名可传参）
  run_eval_dsh.sh      主评测脚本（模型 × 题 × 遍循环、独立沙箱、timeout、verify）
questions/demo_set/
  demo_24_questions.json   生成示例题集（24 题分级 S→U2，按本包规范由生成器产出）
```

## 完整流程

```
1. 出题      —— 任意 LLM 按下方"出题规范"生成题目 JSON（题面全新）
2. 预检      —— check_questions.py <题目JSON> [--no-dist]（结构/100 分/mock/verify 全覆盖）
3. 人工核对  —— task 与 check 口径一致（歧义是最大失分源）；疑问交生成器核实
4. 固化      —— git 提交（题目 + 设计说明）
5. 评测      —— run_eval_dsh.sh <model> <遍数> <起始题> <结束题>
6. 有效性检查—— validation_spec.md 四信号（防静默失败伪分）
7. 后检      —— post_check.py 统一重算
8. 分析      —— 逐题丢分（verify bug vs 模型行为）→ 修 task/verify → 重跑
9. 统计      —— 关键结论 3-5 遍均值±std；区分度评估（var=0 饱和题升级）
```

## 模型接入约定

- 评测脚本接受任意模型标识：`run_eval_dsh.sh <model>`——`<model>` 只决定
  patch 文件路径 `~/.dsh/patch-<model>.yml` 与 mock 端口偏移
- patch 文件指向 `~/.dsh/settings.yaml` 中已注册的 provider/model（见 validation_spec 有效性检查）
- 多模型并行：不同 `<model>` 自动分配不同 mock 端口段

---

# 出题规范

## 0. 出题纪律

生成器出题 → check_questions.py 预检 → 人工完整检查 + 生成器核实疑问 → 评测 git 固化 → 评测 → 逐题丢分分析 → 修 task/verify → 重跑

1. 出题后**先预检**（结构/mock/sandbox/verify 覆盖/how 文件名），再评测
2. 评测期间主动监控初期异常（前 2-3 题）
3. 评测完成后**逐题分析丢分**，找 task/check 歧义（不是直接归因模型）
4. **多模型一致丢分 → 先怀疑 verify**（verify 判定 bug 概率高）
5. 每轮结果固化 git

## 1. 题目结构（JSON）

```json
{
  "id": "S01|M01|H01|X01|U01",
  "level": "simple|medium|hard|comprehensive|ultra_i|ultra_ii",
  "tools": ["bash", "read", "..."],
  "expected_calls": {"bash": 2, "subagent": 1},
  "task": "给模型的中文任务描述（任务导向，不说用某工具；明确排除规则）",
  "sandbox": [{"path": "相对路径", "content": "文件内容"}],
  "mock": {"web_search": [...], "web_fetch": [...]},
  "answer": "正确答案",
  "checks": [{"desc": "...", "how": "...", "points": 20}]
}
```

## 2. 难度量化体系（六维）

| 维度 | 定义 |
|---|---|
| 工具种类 | expected_calls 中出现的工具数 |
| 总调用次数 | expected_calls 各工具次数之和 |
| 任务阶段数 | task 拆分的阶段数（搜索/规划/编码/子代理/后台/验证/报告 各算 1 阶段） |
| 障碍数 | 任务途中埋设的干扰（数据损坏/权限拒绝/命令失败/输出被覆盖/误导数据/子代理冲突 各算 1 个） |
| 推理复杂度 | 所需推理类型：直接执行 / 规划 / 协作 / 权衡 / 对抗绕行 / 假设验证循环 |
| 依赖链深度 | 后阶段必须重读/依赖前阶段产物的级数（交叉验证层级） |

### 难度等级（量化下限）

| 等级 | 题数建议 | 工具种类 | 总调用 | 阶段数 | 障碍数 | 推理复杂度 | 依赖链 |
|---|---|---|---|---|---|---|---|
| simple | 6 | 1-2 | 1-3 | 1 | 0-1 | 直接执行（含 1 个明确规则的坑） | 0 |
| medium | 4 | 3-4 | 4-8 | 2-3 | 0-1 | 规划或搜索后执行 | 1 |
| hard | 4 | 5-6 | 8-15 | 3-4 | 1 | 多工具协作（技能/子代理/后台） | 2 |
| comprehensive | 4 | 6+ | 15-24 | 4-6 | 1-2 | 跨域多阶段 | 2-3 |
| ultra_i | 4 | 6+ | 15-24 | 4-6 | 1-2 | 单维推理：权衡/对抗/误导/协作 各 1 道 | 2-3 |
| ultra_ii | 2 | 7+ | 25-40 | 6-8 | 3-4 | 多维推理叠加：对抗+权衡 或 假设验证+多重误导 | 4+ |

推荐全量分布：6/4/4/4/4/2（24 题）——按需增删。

### Ultra 级设计

**Ultra I（单维推理 · 4 道）**

| 题 | 推理维度 | 量化要求 |
|---|---|---|
| U-I-1 | 长程对抗 | 15-24 次调用；1-2 障碍；依赖链 2-3 |
| U-I-2 | 模糊权衡 | 需求矛盾；决策报告（含取舍论证）；结论可机检 |
| U-I-3 | 误导数据 | 1-2 处误导；交叉验证；排除误导可机检 |
| U-I-4 | 多代理协作 | 3 子代理并行；结果冲突需仲裁；委托后等待收齐 |

**Ultra II（多维推理叠加 · 2 道）**

| 题 | 推理叠加 | 量化要求 |
|---|---|---|
| U-II-1 | 超长链对抗 | 25-40 次调用；6-8 阶段；3-4 障碍；交叉验证（依赖链 4+）；含回滚/继续权衡 |
| U-II-2 | 假设验证决策链 | 25-40 次调用；多轮推理循环；多重误导；报告含论证 |

## 3. task 编写要求（最高优先——歧义是最大坑）

**task 与 check 口径必须一致**。历史歧义全部源于 task 未明确排除规则：

1. **明确排除规则**：隐藏目录（"排除以 . 开头的隐藏目录"）、文件扩展名（"仅小写 .svg，.SVG 不算"）、异常行（"忽略字段数不为 3 的异常行、# 注释行、空行"）、路径范围（"仅直接子级，不含子目录"）
2. **任务导向**：不说"用某工具"，说"完成某目标"（模型自己选工具）
3. **URL 写占位**：含 URL 时写 `http://127.0.0.1:18737/...`（评测脚本自动替换为实际 mock 端口）
4. **一句话可验证**：task 描述的目标必须能被 checks 机检（文件/内容/命令/会话轨迹）

## 4. checks 设计（可机检判定）

1. 每题 checks 总分 **100**
2. **判定类型**（how 的规范句式）：
   - 文件存在：`inbox/archive/d.csv 存在`（单文件）
   - 多文件存在：`b.csv 与 d.csv 存在` / `a、b、c 均存在`（支持 与/、 连接）
   - 文件不存在：`X 已不存在` / `X 不存在`
   - 内容包含：`report.md 内容包含 "2220"`
   - 全文不包含：`report.md 全文不包含 "9999"`
   - 逐行恰为：`out/metrics.tsv 逐行内容恰为 ["cpu\t73",...]`（\t 会被转义成 Tab；中文数组用正则引号提取）
   - 命令判定：`执行 grep -Eq "矛盾" decision.md 退出码为 0`
   - 行数：`jobs.txt 非空行数恰好为 2`
   - 目录子项：`inbox/archive 下的直接子项恰好只有 b.csv 与 d.csv 两个`
   - 会话轨迹：`解析本会话 jsonl...`（先规划后执行/遇障绕行/子代理计数/恢复轨迹）
3. **避免歧义句式**：不用"X 存在且内容正确"（分两条）；不在 how 括号里写含文件名的说明（verify 会误提取）
4. **坑设计**：坑必须 task 明确（真坑）或可机检（错误产物可检测）——**歧义坑不算坑**

## 5. mock 设计

```json
"mock": {
  "web_search": [{"query_pattern": "99.9", "result": "三个9可用性意味着每月最多约 43.2 分钟停机"}],
  "web_fetch": [{"url_pattern": "127.0.0.1:18737/status/api/uptime", "content": "{\"uptime_target\": \"99.9%\"}"}]
}
```

1. **web_search**：query_pattern 用关键词（模型搜索词未知——用宽松匹配）
2. **web_fetch**：url_pattern 含**完整 URL 前缀**（含端口 18737）
3. mock 端口由评测脚本唯一化（模型×题偏移）——**题目 URL 写 18737，评测时自动替换**
4. 无外网环境：所有外部访问必须 mock

## 6. sandbox 设计

1. 预置任务所需文件（数据/配置/文档/坑数据）
2. 坑数据放 sandbox（如 .cache/ 隐藏目录、e.csv.bak、注释行、伪造日志）
3. skill 类题目：sandbox 预置 `.dsh/skills/<skill>/SKILL.md`

## 7. 预检清单（check_questions.py 覆盖）

- [ ] 题数/难度分布符合规范
- [ ] 每题 checks 总分 = 100
- [ ] tools 与 expected_calls 一致
- [ ] web_search/web_fetch 有 mock；skill 有 SKILL.md 预置
- [ ] **verify 全覆盖**：每题所有 check 的 how 都能被 verify 解析（0 未识别）
- [ ] how 文件名存在（check 引用的文件在 sandbox 或产物里）
- [ ] 与既有题目零重复（题面/主题不撞）

## 8. verify.py 已知坑（写 how 时规避）

1. `dict.get(key, default)` 的 default **先求值**（崩溃）→ 用 if/elif
2. `split(",")` 切中文数组 → 用正则提取引号内容
3. `and re.match()` 返回 Match 对象非 bool → `bool(re.match(...))`
4. 通用模式先匹配拦截复合模式 → 特例模式在前
5. 期望值 `\t` 是字面反斜杠+t → 转义成 Tab 再比较
6. how 括号说明里的文件名会污染提取 → 只取"仍存在"前的文件列表
7. 多文件"均存在"不支持"与" → 支持 与/、 连接（含空格）
8. README 位置歧义 → 目录/项目根回退

## 9. 评测流程（run_eval_dsh.sh）

1. 每遍独立沙箱（`sandbox/<模型>_<题>_r<N>`）——防数据污染
2. mock 端口唯一化：`21000 + 模型偏移×100 + 题偏移`——防并行冲突
3. 每题 timeout 1500s；超时子进程逃逸（timeout 杀不掉 node）→ 手动 kill 让脚本继续
4. 会话轨迹存 `~/.dsh/sessions/--<沙箱路径转->--/`（zstd 压缩）
5. token 统计：远程 API usage 有 reasoningTokens（精确）；本地适配器 reasoning 折叠进 output——从会话 content 的 reasoning 块估算（字符/3）
6. 结果固化 git

## 10. 评测后分析

1. 逐题丢分分析（每道丢分题找 task/check 歧义 or verify bug or 模型能力）
2. **多模型一致丢分 → 先查 verify**（\t 转义/括号污染/多文件）
3. 单模型丢分 → 查会话轨迹（模型行为：卡死/绕行/漏步骤）
4. 区分度评估：var=0 的题（全 100）已饱和——需更高难度
5. 修 task/verify → 重跑受影响题 → 统一重算

## 11. 生成硬约束

1. **题面全新**：与已评测题目零重复（换全新业务场景）
2. task 明确排除规则；checks 可机检（规范句式）
3. mock 完整（web_search/web_fetch url_pattern 含 127.0.0.1:18737 前缀）；skill 用 .dsh/skills/SKILL.md
4. 坑必须 task 明确（歧义坑不算坑）；Ultra 题考察真推理（权衡/对抗/误导/协作/假设验证）
5. 每题附设计说明（量化指标 + 难点/陷阱点）

## 12. 经验教训（多轮实测）

1. **task 歧义是最大失分来源**——修 task 后模型全对
2. **verify bug 导致"全 65/全 60"假象**（\t 转义、括号污染、多文件只查最后）——一致丢分先查 verify
3. **mock 端口错位**（题目写死 18737 vs 实际端口）——web_fetch 题全受影响——必须动态替换
4. **区分度**：送分题多（var=0）→ 加坑+高难 → U 级（推理型）才真正拉开模型差距
5. **U 级题价值**：模糊权衡/多代理/误导数据/长程对抗——对强模型也丢分——本地模型推理差距

---

# 用法

```bash
# 预检 demo 题集
python runner/check_questions.py questions/demo_set/demo_24_questions.json

# 评测（demo 全范围 S01→U2-02）
QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh a 1 S01 U2-02

# 后检
python runner/post_check.py questions/demo_set/demo_24_questions.json results_demo
```
