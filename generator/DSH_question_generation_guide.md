# DSH 出题流程规范（v2 · 完整出题要求）

> 本文档定义 DSH（DeepSeek Harness）真实环境 agentic 评测的出题流程与题目要求。
> 不含任何具体题目内容，仅含流程、规范与检查清单。
> 依据 v2→v3→U 题三轮实测经验总结（2026-08）。

## 0. 出题流程总览

```
生成器出题 → check_questions.py 预检 → 人工完整检查 + 生成器核实疑问 → 评测 git 固化 → 评测 → 逐题丢分分析 → 修 task/verify → 重跑
```

每轮必须遵守的纪律：
1. 出题后**先预检**（结构/mock/sandbox/verify 覆盖/how 文件名），再评测
2. 评测期间主动监控初期异常（前 2-3 题）
3. 评测完成后**逐题分析丢分**，找 task/check 歧义（不是直接归因模型）
4. **四模型一致丢分 → 先怀疑 verify**（verify 判定 bug 概率高）
5. 每轮结果固化 git（题目+结果+脚本），本地 bare 仓库备份

## 1. 题目结构（JSON）

```json
{
  "id": "S01|M01|H01|X01|U01",
  "level": "simple|medium|hard|comprehensive|ultra",
  "tools": ["bash", "read", "..."],
  "expected_calls": {"bash": 2, "subagent": 1},
  "task": "给模型的中文任务描述（任务导向，不说用某工具；明确排除规则）",
  "sandbox": [{"path": "相对路径", "content": "文件内容"}],
  "mock": {"web_search": [...], "web_fetch": [...]},
  "answer": "正确答案",
  "checks": [{"desc": "...", "how": "...", "points": 20}]
}
```

## 2. 难度分级规范（工具数量/调用次数）

| 等级 | 工具数量 | 调用次数 | 完成路径特征 |
|---|---|---|---|
| simple | 1-2 | 1-3 | 单步直达，目标明确 |
| medium | 3-4 | 4-8 | 先规划/搜索再执行，多步联动 |
| hard | 5-6 | 8-15 | 长任务：技能/子代理/后台协作 |
| comprehensive | 6+ | 15+ | 跨域长任务：搜索→规划→编码→子代理→后台→验证 |
| ultra | 6+ | 15+ | **推理型**：权衡/对抗/误导/多代理（对前沿模型也有挑战） |

推荐分布：6 简单 / 4 中等 / 4 高难 / 2 综合（+ U 级按需）。

## 3. task 编写要求（最高优先——歧义是最大坑）

**task 与 check 口径必须一致**。历史歧义全部源于 task 未明确排除规则：

1. **明确排除规则**：隐藏目录（"排除以 . 开头的隐藏目录"）、文件扩展名（"仅小写 .svg，.SVG 不算"）、异常行（"忽略字段数不为 3 的异常行、# 注释行、空行"）、路径范围（"仅直接子级，不含子目录"）
2. **任务导向**：不说"用某工具"，说"完成某目标"（模型自己选工具）
3. **URL 写占位**：含 URL 时写 `http://127.0.0.1:18737/...`（评测脚本自动替换为实际 mock 端口）
4. **一句话可验证**：task 描述的目标必须能被 checks 机检（文件/内容/命令/会话轨迹）

## 4. checks 设计（可机检判定）

1. 每题 checks 总分 **100**
2. **判定类型**（how 的写法，务必用规范句式）：
   - 文件存在：`inbox/archive/d.csv 存在`（单文件）
   - 多文件存在：`b.csv 与 d.csv 存在` / `a、b、c 均存在`（**支持 与/、 连接**）
   - 文件不存在：`X 已不存在` / `X 不存在`
   - 内容包含：`report.md 内容包含 "2220"`
   - 全文不包含：`report.md 全文不包含 "9999"`
   - 逐行恰为：`out/metrics.tsv 逐行内容恰为 ["cpu\t73",...]`（**\t 会被转义成 Tab**；中文数组用正则引号提取）
   - 命令判定：`执行 grep -Eq "矛盾" decision.md 退出码为 0`
   - 行数：`jobs.txt 非空行数恰好为 2`
   - 目录子项：`inbox/archive 下的直接子项恰好只有 b.csv 与 d.csv 两个`
   - 会话轨迹：`解析本会话 jsonl...`（先规划后执行/遇障绕行/子代理计数/恢复轨迹）
3. **避免歧义句式**：不用"X 存在且内容正确"（分两条）；不在 how 括号里写含文件名的说明（verify 会误提取）
4. **坑设计**：坑必须 task 明确（真坑）或可机检（错误产物可检测）——**歧义坑不算坑**（修 task 后模型全对）

## 5. mock 设计

```json
"mock": {
  "web_search": [{"query_pattern": "99.9", "result": "三个9可用性意味着每月最多约 43.2 分钟停机"}],
  "web_fetch": [{"url_pattern": "127.0.0.1:18737/status/api/uptime", "content": "{\"uptime_target\": \"99.9%\"}"}]
}
```

1. **web_search**：query_pattern 用关键词（模型搜索词未知——用宽松匹配）
2. **web_fetch**：url_pattern 含**完整 URL 前缀**（含端口 18737——mock_server 已兼容端口前缀匹配）
3. mock 端口由评测脚本唯一化（模型×题偏移）——**题目 URL 写 18737，评测时自动替换**
4. 无外网环境：所有外部访问必须 mock

## 6. sandbox 设计

1. 预置任务所需文件（数据/配置/文档/坑数据）
2. 坑数据放 sandbox（如 .cache/ 隐藏目录、e.csv.bak、注释行、伪造日志）
3. skill 类题目：sandbox 预置 `.dsh/skills/<skill>/SKILL.md`

## 7. 预检清单（check_questions.py 覆盖）

- [ ] 题数/难度分布符合规范
- [ ] 每题 checks 总分 = 100
- [ ] tools 与 expected_calls 一致（expected_calls 的工具都在 tools 里）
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
5. token 统计：远程 API usage 有 reasoningTokens（精确）；本地（pi-ai 适配器）reasoning 折叠进 output——从会话 content 的 reasoning 块估算（字符/3）
6. 结果固化 git + push 本地 bare

## 10. 评测后分析

1. 逐题丢分分析（每道丢分题找 task/check 歧义 or verify bug or 模型能力）
2. **四模型一致丢分 → 先查 verify**（\t 转义/括号污染/多文件——本轮 3 次一致丢分全是 verify bug）
3. 单模型丢分 → 查会话轨迹（模型行为：卡死/绕行/漏步骤）
4. 区分度评估：var=0 的题（全 100）已饱和——需更高难度
5. 修 task/verify → 重跑受影响题 → 统一重算

## 11. 经验教训（本轮 3 轮实测）

1. **task 歧义是最大失分来源**（S01/S04/S05/S06 四题）——修 task 后模型全对
2. **verify bug 导致"全 65/全 60"假象**（H03 \t 转义、S02 括号污染、多文件只查最后）——一致丢分先查 verify
3. **mock 端口错位**（题目写死 18737 vs 实际端口）——web_fetch 题全受影响（基座 X02 卡死排查 mock）——必须动态替换
4. **区分度**：v2 送分（12/16 var=0）→ v3 加坑+高难 → U 级（推理型）才真正拉开模型差距
5. **U 级题价值**：模糊权衡/多代理/误导数据/长程对抗——对强模型也丢分——本地模型推理差距（权衡 10 vs 75-100）
6. **本地模型 reasoning**：pi-ai 适配器折叠（usage 无 reasoningTokens）——需 content 估算或改适配器
