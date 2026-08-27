#!/usr/bin/env python3
"""评测题目预检脚本：出题后一键检查（避免历史踩坑重复）。
检查项：
1. 结构：16 题、难度分布、id 唯一、checks 总分 100、12 工具全覆盖
2. mock 完整性：web_search/web_fetch 有 mock、skill 有 SKILL.md 预置、job_list 无 mock（自造任务）
3. sandbox：路径合法、内容非空（坑的数据）
4. verify 覆盖：所有 check 的 how 可被 verify 解析（0 未识别）
5. 坑的判定无歧义：how 含明确判定逻辑（文件名/正则/命令）
"""
import json, os, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_args = [a for a in sys.argv[1:] if not a.startswith("--")]
QF = os.path.join(ROOT, "questions", _args[0] if _args else "demo_set/demo_24_questions.json")
NO_DIST = "--no-dist" in sys.argv
sys.path.insert(0, os.path.join(ROOT, "runner"))
import verify as V

LEVELS = {"simple": 6, "medium": 4, "hard": 4, "comprehensive": 2}
# U/X 补充文件用 --no-dist 跳过分布检查
ALL_TOOLS = {"bash", "read", "write", "glob", "grep", "run_code",
             "web_search", "web_fetch", "todo_write", "subagent", "job_list", "skill"}
# skill/job_list 不走 mock 字段：skill 用 .dsh/skills/SKILL.md 预置，job_list 靠 agent 自造后台任务
MOCK_TOOLS = {"web_search", "web_fetch"}

issues = []
items = json.load(open(QF))
print(f"题目数: {len(items)}")

# 1. 结构
ids = [q["id"] for q in items]
if len(ids) != len(set(ids)):
    issues.append(f"id 重复: {[x for x in ids if ids.count(x) > 1]}")
from collections import Counter
if not NO_DIST:
    lv = Counter(q.get("level") for q in items)
    for k, v in LEVELS.items():
        if lv.get(k, 0) != v:
            issues.append(f"难度 {k} 数量 {lv.get(k,0)} != {v}")
    tools = set()
    for q in items:
        tools |= set(q.get("tools", []))
    missing_tools = ALL_TOOLS - tools
    if missing_tools:
        issues.append(f"工具缺失: {missing_tools}")
for q in items:
    pts = sum(c.get("points", 0) for c in q.get("checks", []))
    if pts != 100:
        issues.append(f"[{q['id']}] checks 总分 {pts} != 100")
    for t in (q.get("expected_calls") or {}):
        if t not in (q.get("tools") or []):
            issues.append(f"[{q['id']}] expected_calls {t} 不在 tools")

# 2. mock 完整性
for q in items:
    mock = q.get("mock") or {}
    for t in q.get("tools", []):
        if t in MOCK_TOOLS:
            if t == "job_list":
                # 真实 DSH job_list 不可 mock（进程内注册表）——task 应让 agent 自造任务
                if "mock" in str(mock.get("job_list", "")):
                    issues.append(f"[{q['id']}] job_list 用了 mock（应自造任务）")
            elif t not in mock:
                issues.append(f"[{q['id']}] 工具 {t} 无 mock")
    # skill 必须沙箱预置 SKILL.md
    if "skill" in q.get("tools", []):
        sb = [s["path"] for s in (q.get("sandbox") or [])]
        if not any(".dsh/skills" in p for p in sb):
            issues.append(f"[{q['id']}] skill 工具但沙箱无 .dsh/skills/SKILL.md 预置")

# 3. sandbox
for q in items:
    for s in (q.get("sandbox") or []):
        p = s.get("path", "")
        c = s.get("content", "")
        if not p or not c:
            issues.append(f"[{q['id']}] sandbox 项缺 path/content: {p}")
        if p.startswith("/") or ".." in p:
            issues.append(f"[{q['id']}] sandbox 路径非法: {p}")

# 4. verify 覆盖无未识别
ws = tempfile.mkdtemp()
unrec = []
for q in items:
    for c in q["checks"]:
        r, note = V._check(c, ws, None)
        if r is None:
            unrec.append((q["id"], c.get("desc", "")[:25], c["how"][:60]))
if unrec:
    issues.append(f"verify 未识别 {len(unrec)} 个 check:")
    for qid, desc, how in unrec:
        issues.append(f"  [{qid}] {desc} :: {how}")

# 5. how 缺文件名（历史坑 S05/S06/S07/M02）
for q in items:
    for c in q["checks"]:
        how = c["how"]
        # 含文件操作但无文件名（简单启发：含"内容"/"读取"但无 \.txt|\.json|\.md 等）
        if any(k in how for k in ["内容", "读取", "逐行", "strip", "去空白"]) and not __import__("re").search(r"[A-Za-z0-9_./-]+\.(txt|json|md|csv|py|yaml|ini|yml|log|svg|tsv)", how):
            issues.append(f"[{q['id']}] check 可能缺文件名: {c['desc'][:25]} :: {how[:60]}")

# 输出
print("=" * 50)
if issues:
    print(f"发现问题 {len(issues)} 项:")
    for i in issues:
        print(" ", i)
else:
    print("全部检查通过")
sys.exit(1 if issues else 0)
