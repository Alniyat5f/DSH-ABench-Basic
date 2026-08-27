#!/usr/bin/env python3
"""评测汇报：每题分数 + token 开销（从会话 jsonl 统计）
用法: report.py <题集路径> [模型名...]"""
import json, os, sys, glob, subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "runner"))
import verify as V

QF = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "questions", "demo_set", "demo_24_questions.json")
items = json.load(open(QF))
MODELS = sys.argv[2:] or ["a", "b", "c", "d"]

def get_score(model, qid):
    d = f"results/sandbox/{model}_{qid}_r0"
    if not os.path.isdir(d):
        return None
    q = next(x for x in items if x["id"] == qid)
    tag = "--" + os.path.abspath(d).replace("/", "-").lstrip("-") + "--"
    sess = glob.glob(os.path.expanduser(f"~/.dsh/sessions/{tag}/session-*"))
    res = V.run_checks(q, d, sess[0] if sess else None)
    return res["points"]

def get_tokens(model, qid):
    d = f"results/sandbox/{model}_{qid}_r0"
    if not os.path.isdir(d):
        return (0, 0)
    tag = "--" + os.path.abspath(d).replace("/", "-").lstrip("-") + "--"
    sess = glob.glob(os.path.expanduser(f"~/.dsh/sessions/{tag}/session-*"))
    if not sess:
        return (0, 0)
    zf = os.path.join(sess[0], "session.jsonl.zstd")
    try:
        r = subprocess.run(["zstd", "-dc", zf], capture_output=True, text=True, timeout=60)
    except Exception:
        return (0, 0)
    inp = out = 0
    for line in r.stdout.splitlines():
        if "usage" not in line:
            continue
        try:
            ev = json.loads(line)
            u = (ev.get("data") or {}).get("usage") or ev.get("usage") or {}
            inp += u.get("inputTokens", 0)
            out += u.get("outputTokens", 0)
        except Exception:
            pass
    return (inp, out)

# 表头
qids = [q["id"] for q in items]
print(f"{'题':4s} {'等级':12s} " + " ".join(f"{m:>6s}" for m in MODELS))
print("-" * 60)
tot_score = {m: 0 for m in MODELS}
tot_tok = {m: (0, 0) for m in MODELS}
for qid in qids:
    q = next(x for x in items if x["id"] == qid)
    row = f"{qid:4s} {q['level']:12s}"
    for m in MODELS:
        s = get_score(m, qid)
        if s is None:
            row += f" {'--':>6s}"
        else:
            row += f" {s:>6d}"
            tot_score[m] += s
    print(row)
print("-" * 60)
print(f"{'总计':16s} " + " ".join(f"{tot_score[m]:>6d}" for m in MODELS))

print("\n=== Token 开销（input/output）===")
print(f"{'题':4s} " + " ".join(f"{m:>14s}" for m in MODELS))
for qid in qids:
    row = f"{qid:4s} "
    for m in MODELS:
        i, o = get_tokens(m, qid)
        row += f" {i+o:>6d}/{o:>5d}   "
        ti, to = tot_tok[m]
        tot_tok[m] = (ti+i, to+o)
    print(row)
print("-" * 60)
for m in MODELS:
    i, o = tot_tok[m]
    print(f"{m:4s} 总 token: input={i:,} output={o:,} 合计={i+o:,}")
