# DSH-ABench-Basic — DSH 分级 Agentic 评测：出题与验证流程包

DSH（DeepSeek Harness）真实环境 agentic 评测的**出题与验证完整流程包**：
难度量化体系、题目生成规范、评测脚本与验证规范。

## 目录

```
generator/
  DSH_question_generation_guide.md   完整出题流程规范（结构/难度/task/checks/mock/sandbox/预检/verify 坑）
  question_generator.md              通用生成器规范（六维量化难度体系 + 生成要求）
  context_question_generator.md      上下文出题规范（难度分级 v2）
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

## 模型接入约定

- 评测脚本接受任意模型标识：`run_eval_dsh.sh <model>`——`<model>` 只决定
  patch 文件路径 `~/.dsh/patch-<model>.yml` 与 mock 端口偏移
- patch 文件指向 `~/.dsh/settings.yaml` 中已注册的 provider/model（见 validation_spec 有效性检查）
- 多模型并行：不同 `<model>` 自动分配不同 mock 端口段

## 完整流程

```
1. 出题      —— 任意 LLM 按 generator/ 规范生成题目 JSON（题面全新）
2. 预检      —— check_questions.py <题目JSON> [--no-dist]（结构/100 分/mock/verify 全覆盖）
3. 人工核对  —— task 与 check 口径一致（歧义是最大失分源）；疑问交生成器核实
4. 固化      —— git 提交（题目 + 设计说明）
5. 评测      —— run_eval_dsh.sh <model> <遍数> <起始题> <结束题>
6. 有效性检查—— validation_spec.md 四信号（防静默失败伪分）
7. 后检      —— post_check.py 统一重算
8. 分析      —— 逐题丢分（verify bug vs 模型行为）→ 修 task/verify → 重跑
9. 统计      —— 关键结论 3-5 遍均值±std；区分度评估（var=0 饱和题升级）
```

## 用法

```bash
# 预检 demo 题集
python runner/check_questions.py questions/demo_set/demo_24_questions.json

# 评测（demo 全范围 S01→U2-02）
QUESTIONS=demo_set/demo_24_questions.json RESULTS_DIR=results_demo \
  bash runner/run_eval_dsh.sh a 1 S01 U2-02

# 后检
python runner/post_check.py questions/demo_set/demo_24_questions.json results_demo
```

## 难度体系（六维量化）

工具种类 / 总调用次数 / 任务阶段数 / 障碍数 / 推理复杂度 / 依赖链深度。
等级：simple → medium → hard → comprehensive → ultra_i → ultra_ii
（详见 generator/question_generator.md 与 DSH_question_generation_guide.md）
