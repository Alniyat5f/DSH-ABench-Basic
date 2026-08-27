#!/usr/bin/env python3
"""预置评测沙箱：根据题目 sandbox 字段创建独立工作区（每遍独立沙箱）。
用法: python setup_sandbox.py <questions.json> <question_id> <workspace_dir>
"""
import json, os, sys, shutil

def setup(q, ws):
    """在 ws 下创建题目 sandbox 文件 + .dsh/skills 技能文件"""
    if os.path.exists(ws):
        shutil.rmtree(ws)
    os.makedirs(ws)
    for item in (q.get("sandbox") or []):
        path = os.path.join(ws, item["path"])
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(item.get("content", ""))
    # 记录预置文件清单（供 verify 使用）
    manifest = [item["path"] for item in (q.get("sandbox") or [])]
    with open(os.path.join(ws, ".sandbox_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return len(manifest)

if __name__ == "__main__":
    qf, qid, ws = sys.argv[1], sys.argv[2], sys.argv[3]
    items = json.load(open(qf))
    q = next((x for x in items if x["id"] == qid), None)
    if not q:
        print(f"题目 {qid} 不存在"); sys.exit(1)
    n = setup(q, ws)
    print(f"[setup_sandbox] {qid} 预置 {n} 个文件 -> {ws}")
