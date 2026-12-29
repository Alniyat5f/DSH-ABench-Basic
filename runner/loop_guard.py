#!/usr/bin/env python3
"""Loop guard for DSH eval runs.

Watches the newest session of a sandbox; if the same tool call (name + args)
repeats >= threshold times, kills the run tree and drops a LOOP_DETECTED
marker in the sandbox.

usage: loop_guard.py <sandbox_dir> <root_pid> [threshold=10] [interval=10]
"""
import glob
import json
import os
import signal
import subprocess
import sys
import time

ws = os.path.abspath(sys.argv[1])
root = int(sys.argv[2])
threshold = int(sys.argv[3]) if len(sys.argv) > 3 else 10
interval = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0


def sessions():
    tag = "--" + ws.replace("/", "-").lstrip("-") + "--"
    return glob.glob(os.path.expanduser(f"~/.dsh/sessions/{tag}/session-*/session.v4.jsonl.zstd"))


def scan():
    fs = sessions()
    if not fs:
        return None, 0
    try:
        out = subprocess.run(["zstd", "-dc", max(fs, key=os.path.getmtime)],
                             capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return None, 0
    cnt = {}
    for line in out.splitlines():
        if '"tool/call"' not in line:
            continue
        try:
            d = json.loads(line).get("data", {}) or {}
            key = (str(d.get("name")), str(d.get("arguments"))[:300])
            cnt[key] = cnt.get(key, 0) + 1
            if cnt[key] >= threshold:
                return key, cnt[key]
        except Exception:
            pass
    # ★ 2026-12-21：agent 消息层的循环（subagent 来回传同一条 user/message）
    #   tool/call 计数看不到（U2-01：tool/call 只 24 次、user/message 同一句 674 次）
    um = {}
    for line in out.splitlines():
        if '"user/message"' not in line:
            continue
        try:
            d = json.loads(line).get("data", {}) or {}
            txt = "".join(b.get("text", "") for b in (d.get("content") or [])
                          if isinstance(b, dict))[:300]
            if txt:
                um[txt] = um.get(txt, 0) + 1
                if um[txt] >= threshold:
                    return ("user-msg", txt), um[txt]
        except Exception:
            pass
    if not cnt:
        if um:
            k, v = max(um.items(), key=lambda kv: kv[1])
            return ("user-msg", k), v
        return None, 0
    k, v = max(cnt.items(), key=lambda kv: kv[1])
    if um:
        ku, vu = max(um.items(), key=lambda kv: kv[1])
        if vu > v:
            return ("user-msg", ku), vu
    return k, v


def tree(p):
    kids = {}
    for line in subprocess.run(["ps", "-eo", "pid,ppid"], capture_output=True, text=True).stdout.splitlines()[1:]:
        a, b = line.split()
        kids.setdefault(int(b), []).append(int(a))
    out, st = [], [p]
    while st:
        x = st.pop()
        out.append(x)
        st.extend(kids.get(x, []))
    return out


def alive(p):
    try:
        os.kill(p, 0)
        return True
    except ProcessLookupError:
        return False


while alive(root):
    time.sleep(interval)
    if not alive(root):
        break
    key, n = scan()
    if key is not None and n >= threshold:
        print(f"[loop_guard] same {key[0]} call {n}x -> kill {root}", flush=True)
        try:
            with open(os.path.join(ws, "LOOP_DETECTED"), "w") as fh:
                fh.write(f"{n}\t{key[0]}\t{key[1][:500]}\n")
        except Exception:
            pass
        for x in reversed(tree(root)):
            try:
                os.kill(x, signal.SIGKILL)
            except ProcessLookupError:
                pass
        break
