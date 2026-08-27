# 任务：构建 16 题分级评测集（题目生成器 + 生成题目）

## 背景

agentic 评测集需重建：此前题目无难度分层、工具使用过于基础。新评测集按难度分层，覆盖全部训练工具，完整记录 Token 开销。

## 第一步：题目生成器（难度规范）

### 难度等级规范（工具数量/范围/次数）

| 等级 | 题数 | 工具数量 | 工具范围 | 调用次数 | 完成路径特征 |
|---|---|---|---|---|---|
| 简单 | 8 | 1-2 个 | 仅基础工具：bash/read/write/glob/grep | 1-3 次 | 单步或双步直达，目标明确无歧义 |
| 中等 | 4 | 3-4 个 | 基础 + run_code/web_search/todo_write | 4-8 次 | 需先规划（todo）或搜索（web_search mock）再执行，多步联动 |
| 高难 | 2 | 5-6 个 | 基础 + 进阶（web_fetch/subagent/job_list/skill）| 8-15 次 | 长任务：加载技能/委托子任务/后台任务协作，跨工具链完成 |
| 综合 | 2 | 6+ 个 | 全部工具中至少 6 种 | 15+ 次 | 跨域长任务：搜索→规划→编码→子代理→后台→验证，多阶段 |

### 16 题 × 工具全覆盖分配

- **简单 8 题**：bash×2、read×2、write×1、glob×1、grep×2（每题主工具 1 个，可辅 1 个）
- **中等 4 题**：run_code×1、web_search×1、todo_write×1、bash+read 组合×1（每题 3-4 工具）
- **高难 2 题**：subagent+job_list+bash×1、skill+web_fetch+grep+write×1（每题 5-6 工具）
- **综合 2 题**：全部工具大串联（至少 6 种，含 web_search/web_fetch/run_code/subagent/job_list/skill/todo_write）

### 工具使用次数规范（每题最小次数）

- 简单：主工具 ≥1 次，辅工具 ≥1 次，总调用 ≤3
- 中等：每个工具 ≥1 次，关键工具（run_code/web_search）≥2 次，总调用 4-8
- 高难：主工具 ≥2 次，总调用 8-15，至少 2 个工具调用 ≥3 次
- 综合：所有工具 ≥1 次，run_code/bash/subagent ≥3 次，总调用 15+

### 难度判定标准

- 简单：直接目标，一步可达，无歧义（如"读文件 X 找到数字 Y 并写文件 Z"）
- 中等：需先搜索/规划再执行，有中间决策（如"搜索 API 文档→写脚本调用→验证结果"）
- 高难：长链条 + 工具协作（如"加载技能→委托子代理处理→后台任务→汇总验证"）
- 综合：多阶段跨域 + 错误恢复（中途故意埋障碍需绕行）

### 每题字段（结构化 JSON）

```json
{
  "id": "S01|M01|H01|X01",
  "level": "simple|medium|hard|comprehensive",
  "tools": ["工具1", "工具2", "..."],
  "expected_calls": {"工具1": 次数, "工具2": 次数},
  "task": "给模型的中文任务描述（任务导向，不说用某工具）",
  "sandbox": [{"path": "相对路径", "content": "文件内容"}],
  "mock": {"web_search": [{"query_pattern": "关键词", "result": "预置返回"}], "web_fetch": [{"url_pattern": "...", "content": "预置网页"}]},
  "answer": "正确答案",
  "checks": [{"desc": "检查点描述", "how": "可机检判定", "points": 分数}]
}
```

## 第二步：生成题目

按生成器规范出题：S01-S08（简单）、M01-M04（中等）、H01-H02（高难）、X01-X02（综合）。
要求：
1. 全部工具至少出现 1 次（bash/read/write/glob/grep/run_code/web_search/web_fetch/todo_write/subagent/job_list/skill）
2. 与既有题集零重复（全新题面）
3. 每题总分 100 分（checks 分数和=100）
4. 每题 task 中文、任务导向（不提示用哪个工具）
5. 评测环境无外网：web_search/web_fetch 必须配 mock 预置数据
6. 难度梯度明显：简单题一步直达，综合题多阶段跨域

## 第三步：Token 开销记录

评测脚本需对每个模型每次请求记录：
- prompt_tokens（输入）
- completion_tokens（输出）
- reasoning_tokens（思考，若分离）
- 汇总：每题 token、每模型总 token、token/题平均

评测结果格式：{model, level, id, pass, points, tokens: {prompt, completion, reasoning}, time}
