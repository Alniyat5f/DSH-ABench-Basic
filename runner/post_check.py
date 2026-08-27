#!/usr/bin/env python3
"""评测后检：统一用最新 verify 重算分数，与记录对比（防 verify bug/旧判定导致分数不一致）。

用法:
    python runner/post_check.py <题目JSON> <结果目录> [--sessions-dir ~/.dsh/sessions]

检查:
    1. 每题每模型重算分数（最新 verify）
    2. 与记录分数（results/<dir>/sandbox/<m>_<qid>_r0/verdict.json 或日志）对比
    3. 不一致 → 输出差异（该题需复核/重跑）
    4. 汇总一致率
"""
import json, os, sys, glob, argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import verify as V


def find_session(ws):
    tag = "--" + os.path.abspath(ws).replace("/", "-").lstrip("-") + "--"
    sess = glob.glob(os.path.expanduser(f"~/.dsh/sessions/{tag}/session-*"))
    return sess[0] if sess else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("questions")
    ap.add_argument("results_dir")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    items = json.load(open(args.questions))
    resdir = args.results_dir
    mismatches = []
    total = 0
    # 从 sandbox 目录自动发现模型（<model>_<qid>_r<N> 前缀）
    sb = os.path.join(resdir, "sandbox")
    models = []
    if os.path.isdir(sb):
        models = sorted({d.split("_")[0] for d in os.listdir(sb)})
    for q in items:
        qid = q["id"]
        for m in models:
            ws = os.path.join(resdir, "sandbox", f"{m}_{qid}_r0")
            if not os.path.isdir(ws):
                continue
            # 记录分数（verdict.json）
            rec = None
            vf = os.path.join(ws, "verdict.json")
            if os.path.isfile(vf):
                try:
                    rec = json.load(open(vf)).get("points")
                except Exception:
                    rec = None
            if rec is None:
                # 从评测日志兜底（不阻塞后检）
                rec = -1
            # 重算分数（最新 verify）
            res = V.run_checks(q, ws, find_session(ws))
            new = res["points"]
            total += 1
            if new != rec:
                mismatches.append((qid, m, rec, new))
                if not args.quiet:
                    print(f"MISMATCH {qid} {m}: 记录={rec} 重算={new}")
    if mismatches:
        print(f"\n不一致 {len(mismatches)}/{total} 题——需复核/重跑（可能是 verify bug 或旧判定）")
        for qid, m, rec, new in mismatches:
            print(f"  {qid} {m}: 记录={rec} → 重算={new}")
        sys.exit(1)
    print(f"后检通过：{total} 题分数一致（记录 = 最新 verify 判定）")


if __name__ == "__main__":
    main()
