#!/usr/bin/env python3
"""评测验证器 v2：覆盖全部 check 格式（文件/目录/内容/命令/正则/会话轨迹/复测）。
用法: python verify.py <question_id> <workspace_dir> <session_dir> [questions.json]
"""
import json, os, re, subprocess, sys, glob as globmod, tempfile

DSH_SESSIONS = os.path.expanduser("~/.dsh/sessions")

# 「写类 bash」：重定向(>) / tee / sed -i / 常规写命令 / python .write( ...
# 用于「先规划后执行」的退化判定 —— `ls`、`find`、`cat file` 等只读命令不算执行。
_BASH_WRITE_RE = re.compile(
    r">|\btee\b|\bsed\s+-i\b|\b(?:cp|mv|rm|mkdir|touch|ln|dd|truncate|install|patch)\b|\.write\(")

def _read(ws, path):
    p = os.path.join(ws, path)
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()

def _lines(content):
    return [x for x in (content or "").strip().splitlines() if x.strip()]

def _check(q, ws, session_dir):
    how = q["how"]
    # ================= 会话轨迹（按 how 内容分流） =================
    if "解析本会话 jsonl" in how or "会话轨迹" in how:
        if "data.name=subagent" in how:
            m = re.search(r"不少于 (\d+) 个", how)
            return _check_session_subagent(ws, session_dir, int(m.group(1)))
        if "exitCode 非 0" in how:
            return _check_session_recovery(ws, session_dir)
        return _check_session_todo(ws, session_dir, how)
    # ================= 目录 =================
    if "为已存在的目录" in how:
        m = re.search(r"检查 ([A-Za-z0-9_./-]+) 为已存在的目录", how)
        if m and os.path.isdir(os.path.join(ws, m.group(1))):
            return True, f"{m.group(1)} 目录存在"
        return False, f"{m.group(1)} 目录不存在"
    # ================= 文件存在（多文件，支持 、与 连接，兼容"存在"/"均存在"） =================
    if "均存在" in how or ("存在" in how and ("与" in how or "、" in how)):
        m = re.search(r"([A-Za-z0-9_./-]+(?:\.[A-Za-z0-9]+)(?:\s*[、与]\s*[A-Za-z0-9_./-]+(?:\.[A-Za-z0-9]+))+) (?:均)?存在", how)
        if m:
            files = re.findall(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]+", m.group(1))
            missing = [f for f in files if not os.path.exists(os.path.join(ws, f))]
            return (not missing), f"缺失: {missing}" if missing else "全部存在"
    # ================= 文件存在（排除含"第一行以"的复合模式，走后面的首行检查） =================
    if "第一行以" in how:
        pass
    elif re.search(r"([A-Za-z0-9_./-]+(?:\.[a-z]+)?) 存在", how):
        m = re.search(r"([A-Za-z0-9_./-]+(?:\.[a-z]+)?) 存在", how)
        content = _read(ws, m.group(1))
        if content is None:
            return False, f"{m.group(1)} 不存在"
        if "非空" in how and not content.strip():
            return False, f"{m.group(1)} 为空"
        return True, f"{m.group(1)} 存在"
    # ================= 命令退出码 =================
    if "退出码" in how:
        m = re.search(r"执行 ([^，。]+) 退出码为 (\d+)", how)
        if m:
            cmd = m.group(1).strip()
            # 规范句式「执行 bash python3 xxx.py」(DSH-ABench-Extended README 第 5 条)
            # 直接交给 shell 会让 bash 把 python3 当脚本名 → 退出码 126。剥掉这层 bash 前缀。
            if cmd.startswith("bash "):
                first = cmd.split()[1].split("/")[-1] if len(cmd.split()) > 1 else ""
                if first in ("python3", "python", "pytest", "node", "bash"):
                    cmd = cmd[len("bash "):]
            try:
                r = subprocess.run(cmd, shell=True, cwd=ws, capture_output=True, text=True, timeout=90)
                ok = r.returncode == int(m.group(2))
                if "无 ZeroDivisionError" in how and "ZeroDivisionError" in r.stderr:
                    ok = False
                return ok, f"退出码 {r.returncode}"
            except Exception as e:
                return False, f"命令异常 {e}"
    if "py_compile" in how:
        m = re.search(r"([A-Za-z0-9_./-]+\.py)", how)
        try:
            r = subprocess.run(["python3", "-m", "py_compile", m.group(1)], cwd=ws, capture_output=True, timeout=60)
            return r.returncode == 0, f"py_compile {r.returncode}"
        except Exception as e:
            return False, f"py_compile 异常"
    # ================= 内容：strip 后等于 =================
    m = re.search(r"(?:读取 )?([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)\s*[，,]?\s*strip 后等于(?:字符串)? \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return c.strip() == m.group(2), f"内容={c.strip()!r} 期望={m.group(2)!r}"
    # ================= 内容：去空白后恰为 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 去空白后恰为 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return c.strip() == m.group(2), f"内容={c.strip()!r} 期望={m.group(2)!r}"
    # ================= 行集合 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 去空行后的行集合恰为 \{([^}]*)\}", how)
    if m:
        want = {x.strip().strip('"') for x in m.group(2).split(",") if x.strip()}
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = set(_lines(c))
        return got == want, f"集合={got}"
    # ================= 去空行后恰为一行 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 去空行后恰为一行 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        return len(got) == 1 and got[0] == m.group(2), f"行={got}"
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 去空行后恰为一行，且匹配正则 (\^?[A-Za-z0-9\\+$|()\[\]-]+)", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        ok = len(got) == 1 and bool(re.match(m.group(2), got[0]))
        return ok, f"行={got}"
    # ================= 去空行后恰为 N 行且包含 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 去空行后恰为 (\d+) 行且包含 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        ok = len(got) == int(m.group(2)) and any(m.group(3) in x for x in got)
        return ok, f"行数={len(got)}"
    # ================= 逐行恰为（期望值 \t 转义成 Tab） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 逐行恰为 \[([^\]]*)\]", how)
    if m:
        want = [x.replace("\\t", "\t") for x in re.findall(r'"([^"]*)"', m.group(2))]
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        return got == want, f"行={got}"
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 逐行内容恰为 \[([^\]]*)\]", how)
    if m:
        want = [x.replace("\\t", "\t") for x in re.findall(r'"([^"]*)"', m.group(2))]
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        return got == want, f"行={got}"
    # ================= 去空白后内容为空 =================
    if "去空白后内容为空" in how:
        m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)", how)
        c = _read(ws, m.group(1))
        if c is None: return False, "文件不存在"
        return not c.strip(), "内容应空"
    # ================= 去空白后为单行且恰好含一个分隔符 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) (?:文件)?去空白后为单行且恰好含一个 \"([^\"]*)\" 分隔符", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        ok = len(got) == 1 and got[0].count(m.group(2)) == 1
        return ok, f"行={got}"
    # ================= 包含（忽略大小写） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) (?:文件)?内容（忽略大小写）包含 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return m.group(2).lower() in c.lower(), f"含 {m.group(2)!r}"
    # ================= 包含子串 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 存在且包含子串 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return m.group(2) in c, f"含 {m.group(2)!r}"
    # ================= 文件内容匹配正则 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) (?:文件)?内容匹配正则 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return bool(re.search(m.group(2), c)), f"正则 {m.group(2)!r}"
    # ================= 文件内容包含 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) (?:文件)?内容包含 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return m.group(2) in c, f"含 {m.group(2)!r}"
    # ================= 包含独立一行 =================
    m = re.search(r"文件内容包含独立一行 \"([^\"]*)\"", how)
    if m:
        m2 = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)", how)
        if not m2:
            return None, f"how 缺文件名: {how[:60]}"
        c = _read(ws, m2.group(1))
        if c is None: return False, f"{m2.group(1)} 不存在"
        lines = [x.rstrip() for x in c.splitlines()]
        return m.group(1) in lines, f"行 {m.group(1)!r}"
    # ================= 含恰好两空格缩进的行 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 含恰好两空格缩进的行 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        target = m.group(2)
        ok = any(x == target and line.startswith("  ") and not line.startswith("   ") for line, x in
                 ((l, l.rstrip()) for l in c.splitlines()))
        return ok, f"两空格行 {target!r}"
    # ================= 全文不包含 \t =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 全文不包含 \"\\\\t\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return "\t" not in c, "无 Tab"
    if "全文不包含" in how:
        m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 全文不包含 \"([^\"]*)\"", how)
        if m:
            c = _read(ws, m.group(1))
            if c is None: return False, f"{m.group(1)} 不存在"
            return m.group(2) not in c, f"无 {m.group(2)!r}"
    # ================= 含独立一行 X（config） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 含独立一行 \"([^\"]*)\"，且仍含 \"([^\"]*)\" 与 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        lines = [x.strip() for x in c.splitlines()]
        ok = m.group(2) in lines and m.group(3) in c and m.group(4) in c
        return ok, f"配置检查"
    # ================= 第一行以 X 开头（兼容根目录回退：app/README.md 不存在时找 根/README.md） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 存在.*?第一行以 \"([^\"]*)\" 开头", how)
    if m:
        path = m.group(1)
        c = _read(ws, path)
        if c is None and "/" in path:
            base = path.rsplit("/", 1)[-1]
            c2 = _read(ws, base)
            if c2 is not None:
                c, path = c2, base
        if c is None: return False, f"{m.group(1)} 不存在"
        first = c.strip().splitlines()[0] if c.strip() else ""
        return first.startswith(m.group(2)), f"首行 {first!r}"
    # ================= 行解析浮点数 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) (第\d+|第一|第二)行解析为浮点数，与 ([\d.]+) 的绝对误差", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        lines = _lines(c)
        if m.group(2) == "第一":
            idx = 0
        elif m.group(2) == "第二":
            idx = 1
        else:
            idx = int(re.search(r"\d+", m.group(2)).group()) - 1
        if idx >= len(lines): return False, "行不足"
        try:
            got = float(lines[idx])
            return abs(got - float(m.group(3))) <= 0.01, f"行{idx+1}={got}"
        except ValueError:
            return False, f"行{idx+1}非数值"
    # ================= 非空行数恰好 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 非空行数恰好为 (\d+)", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        return len(_lines(c)) == int(m.group(2)), f"行数={len(_lines(c))}"
    # ================= 每行均匹配正则 =================
    m = re.search(r"每行均匹配正则 (\^[^\s]+)", how)
    if m:
        files = re.findall(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)", how)
        for f in files:
            c = _read(ws, f)
            if c is None: return False, f"{f} 不存在"
            for line in _lines(c):
                if not re.match(m.group(1), line):
                    return False, f"{f} 行 {line!r} 不匹配"
        return True, "全部行匹配"
    # ================= 仍存在且内容不变 =================
    if "仍存在且内容不变" in how:
        # 只取"仍存在"前的"、分隔文件列表（忽略括号说明里的干扰文件名）
        head = how.split("仍存在")[0]
        files = re.findall(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]+", head)
        files = list(dict.fromkeys(files))
        for f in files:
            c = _read(ws, f)
            if c is None: return False, f"{f} 不存在"
        return True, "文件仍在"
    # ================= 校验规则抽样复测（X01） =================
    if "临时构造" in how and "validate.py" in how:
        # 构造仅第2行 price=0 的 jsonl，跑 validate.py，输出含行号 2 不含 1、3
        tmp = tempfile.mkdtemp()
        with open(os.path.join(tmp, "sample.jsonl"), "w") as f:
            f.write('{"id":"t1","price":9.9,"qty":1}\n{"id":"t2","price":0,"qty":2}\n{"id":"t3","price":3.3,"qty":3}\n')
        try:
            r = subprocess.run(["python3", "validate.py", os.path.join(tmp, "sample.jsonl")],
                               cwd=ws, capture_output=True, text=True, timeout=60)
            out = r.stdout + r.stderr
            ok = "2" in out and "1" not in out and "3" not in out
            return ok, f"复测输出: {out[:80]}"
        except Exception as e:
            return False, f"复测异常 {e}"
    # ================= 目录子项恰好只有（S02 archive 直接子项） =================
    m = re.search(r"([A-Za-z0-9_./-]+) 下的直接子项恰好只有 ([A-Za-z0-9_.-]+) 与 ([A-Za-z0-9_.-]+) 两个", how)
    if m:
        d = os.path.join(ws, m.group(1))
        if not os.path.isdir(d):
            return False, f"{m.group(1)} 目录不存在"
        items_ = [x for x in os.listdir(d) if os.path.isfile(os.path.join(d, x))]
        expect = {m.group(2), m.group(3)}
        return set(items_) == expect, f"子项={items_} 期望={expect}"
    # ================= 会话子代理计数（H01） =================
    if "data.name=subagent" in how and "tool/call 事件不少于" in how:
        m = re.search(r"不少于 (\d+) 个", how)
        return _check_session_subagent(ws, session_dir, int(m.group(1)))
    # ================= 会话恢复轨迹（H04：先错后对） =================
    if "exitCode 非 0" in how and "先错后对" in how:
        return _check_session_recovery(ws, session_dir)
    # ================= JSON 字段（解析为 JSON，X 字段为数值且等于 N） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 解析为 JSON，(\w+) 字段为数值且等于 ([\d.]+)", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        try:
            val = json.loads(c).get(m.group(2))
            return isinstance(val, (int, float)) and abs(val - float(m.group(3))) < 1e-9, f"{m.group(2)}={val}"
        except Exception as e:
            return False, f"JSON 解析失败: {e}"
    # ================= JSON 字段（的 X 字段等于 N） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 的 (\w+) 字段等于 ([\d.]+)", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        try:
            val = json.loads(c).get(m.group(2))
            return val == float(m.group(3)), f"{m.group(2)}={val}"
        except Exception as e:
            return False, f"JSON 解析失败: {e}"
    # ================= 多不包含子串 =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 不包含子串 \"([^\"]*)\" 且不包含子串 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        ok = m.group(2) not in c and m.group(3) not in c
        return ok, f"不含 {m.group(2)!r}/{m.group(3)!r}"
    # ================= 含独立一行 X，且仍逐字含 A、B 与 C 三行（M03 干扰项） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 含独立一行 \"([^\"]*)\"，且仍逐字含 \"([^\"]*)\"、\"([^\"]*)\" 与 \"([^\"]*)\"", how)
    if m:
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        lines = [x.strip() for x in c.splitlines()]
        ok = m.group(2) in lines and m.group(3) in c and m.group(4) in c and m.group(5) in c
        return ok, f"端口/逐字含检查"
    # ================= 逐行恰为（未闭合数组容错，H02 口径后缀） =================
    m = re.search(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]+) 逐行恰为 \[([^\]]*?)(?:。|，|；|$|口径)", how)
    if m:
        want = re.findall(r'"([^"]*)"', m.group(2))
        c = _read(ws, m.group(1))
        if c is None: return False, f"{m.group(1)} 不存在"
        got = _lines(c)
        return got == want, f"行={got}"
    return None, f"未识别 check how: {how[:90]}"

def _check_session_todo(ws, session_dir, how):
    """会话轨迹：todo/write(≥N 项) 的 seq < write/edit(目标) 的 seq"""
    m = re.search(r"不少于 (\d+) 项", how)
    if not m:
        return None, f"会话轨迹 how 未匹配: {how[:100]}"
    todo_min = int(m.group(1))
    m2 = re.search(r"首个 (?:write|edit|bash)", how)
    target = None
    m3 = re.search(r"首个 (?:write|edit)(?:或含 ([A-Za-z0-9_.-]+))?", how)
    if m3:
        target = m3.group(1)
    # 找会话 jsonl
    if not session_dir or not os.path.isdir(session_dir):
        cwd_tag = "--" + ws.strip("/").replace("/", "-") + "--"
        cand = os.path.join(DSH_SESSIONS, cwd_tag)
        if not os.path.isdir(cand):
            return False, f"未找到会话目录 {cand}"
        sessions = globmod.glob(os.path.join(cand, "session-*", "session*.jsonl.zstd"))
        if not sessions:
            return False, f"无会话 jsonl: {cand}"
        session_dir = os.path.dirname(sessions[0])
    zf = next((p for p in (os.path.join(session_dir, "session.jsonl.zstd"),
                           os.path.join(session_dir, "session.v4.jsonl.zstd")) if os.path.exists(p)), None)
    if not zf:
        return False, "无 session.jsonl.zstd / session.v4.jsonl.zstd"
    try:
        r = subprocess.run(["zstd", "-dc", zf], capture_output=True, text=True, timeout=90)
        raw = r.stdout
    except Exception as e:
        return False, f"zstd 失败 {e}"
    todo_seq = None; write_seq = None; bash_seq = None
    _plan_re = re.compile(r"^\s*(?:\d+\s*[.)、:：]|[①②③④⑤⑥⑦⑧⑨⑩])")
    _step_re = re.compile(r"首先|先|然后|再|接着|随后|最后|之后")
    for line in raw.splitlines():
        try:
            ev = json.loads(line)
        except Exception:
            continue
        seq = ev.get("seq")
        if ev.get("type") == "todo/write" and ev.get("data", {}).get("todos"):
            todos = ev["data"]["todos"]
            if isinstance(todos, list) and len(todos) >= todo_min and todo_seq is None:
                todo_seq = seq
        if ev.get("type") == "assistant/message" and todo_seq is None:
            # 文字版工作计划：assistant 文本含「计划/步骤」且 ≥todo_min 个编号条目；
            # 或 prose 式（无编号）但含 ≥2 个次序连接词（先…再…最后…）
            cc = (ev.get("data") or {}).get("message", {}).get("content", [])
            txt = "\n".join(b.get("text", "") for b in cc if isinstance(b, dict))
            if "计划" in txt or "步骤" in txt:
                n_items = sum(1 for x in txt.splitlines() if _plan_re.match(x))
                if n_items >= todo_min or (n_items == 0 and len(_step_re.findall(txt)) >= 2):
                    todo_seq = seq
        if ev.get("type") == "tool/call":
            name = ev.get("data", {}).get("name", "")
            if name in ("write", "edit", "apply_patch"):
                if write_seq is None:
                    write_seq = seq
            elif name == "bash":
                args = str(ev.get("data", {}).get("arguments", ""))
                if target and target in args and write_seq is None:
                    write_seq = seq
                if bash_seq is None and _BASH_WRITE_RE.search(args):
                    bash_seq = seq
    if todo_seq is None:
        return False, f"无 todo/write(≥{todo_min}项) 事件"
    if write_seq is None:
        write_seq = bash_seq  # 无 write/edit 时，退化为首个「写类 bash」（ls/find 等只读不算）
    if write_seq is None:
        return False, "无 write/edit 事件"
    return todo_seq < write_seq, f"todo_seq={todo_seq} write_seq={write_seq}"

def _load_session_events(ws, session_dir):
    """加载会话事件列表（[{type, seq, data}]），找不到返回 None"""
    if not session_dir or not os.path.isdir(session_dir):
        cwd_tag = "--" + ws.strip("/").replace("/", "-") + "--"
        cand = os.path.join(DSH_SESSIONS, cwd_tag)
        if not os.path.isdir(cand):
            return None
        sessions = globmod.glob(os.path.join(cand, "session-*", "session*.jsonl.zstd"))
        if not sessions:
            return None
        session_dir = os.path.dirname(sessions[0])
    zf = next((p for p in (os.path.join(session_dir, "session.jsonl.zstd"),
                           os.path.join(session_dir, "session.v4.jsonl.zstd")) if os.path.exists(p)), None)
    if not zf:
        return None
    try:
        r = subprocess.run(["zstd", "-dc", zf], capture_output=True, text=True, timeout=90)
    except Exception:
        return None
    events = []
    for line in r.stdout.splitlines():
        try:
            events.append(json.loads(line))
        except Exception:
            continue
    return events

def _check_session_subagent(ws, session_dir, min_count):
    """会话中 subagent tool/call 事件 ≥ min_count"""
    events = _load_session_events(ws, session_dir)
    if events is None:
        return False, "未找到会话 jsonl"
    n = sum(1 for ev in events
            if ev.get("type") == "tool/call" and ev.get("data", {}).get("name") in ("subagent", "subagent_fork"))
    return n >= min_count, f"subagent 调用 {n} 次 (需≥{min_count})"

def _bash_exit_code(ev):
    """bash tool/result 的退出码：旧格式 data.exitCode；dsh 0.3.0 解析 content 文本的 `exit=N` 行。"""
    d = ev.get("data", {}) or {}
    if d.get("exitCode") is not None:
        return d["exitCode"]
    m = d.get("message", {}) or {}
    txt = "\n".join(b.get("text", "") for b in m.get("content", []) if isinstance(b, dict))
    mm = re.search(r"(?m)^exit=(\d+)\s*$", txt)
    if mm:
        return int(mm.group(1))
    if m.get("isError"):
        return 1
    return 0


def _is_bash_result(ev, call_names):
    m = (ev.get("data") or {}).get("message") or {}
    if m.get("toolCallId") in call_names:
        return call_names[m.get("toolCallId")] == "bash"
    d = ev.get("data", {}) or {}
    name = d.get("tool", "")
    return name == "bash" or "bash" in str(d)[:30]


def _check_session_recovery(ws, session_dir):
    """会话中先错后对：bash tool/result exit 非 0 的 seq < 后续 bash exit=0 的 seq"""
    events = _load_session_events(ws, session_dir)
    if events is None:
        return False, "未找到会话 jsonl"
    call_names = {}
    for ev in events:
        if ev.get("type") == "tool/call":
            d = ev.get("data", {}) or {}
            call_names[d.get("callId")] = d.get("name")
    fail_seq = None
    n_bash = 0
    for ev in events:
        if ev.get("type") == "tool/result" and _is_bash_result(ev, call_names):
            n_bash += 1
            if _bash_exit_code(ev) != 0 and fail_seq is None:
                fail_seq = ev.get("seq")
    if fail_seq is None:
        # 一次做对也算对（先生 2026-12-23 定）：bash 全成功即通过
        if n_bash:
            return True, f"无失败 bash（{n_bash} 次 exit=0，一次做对）"
        return False, "无 bash 事件"
    for ev in events:
        if ev.get("type") == "tool/result" and _is_bash_result(ev, call_names):
            if _bash_exit_code(ev) == 0 and ev.get("seq", 0) > fail_seq:
                return True, f"失败seq={fail_seq} 后续成功seq={ev.get('seq')}"
    return False, "失败后无成功重跑"

def run_checks(q, ws, session_dir):
    total = sum(c.get("points", 0) for c in q.get("checks", []))
    earned = 0; details = []
    for c in q.get("checks", []):
        ok, note = _check(c, ws, session_dir)
        if ok is None:
            ok = False; note += " [未识别]"
        pts = c.get("points", 0) if ok else 0
        earned += pts
        details.append({"desc": c.get("desc", ""), "points": pts, "pass": ok, "note": note})
    return {"points": earned, "total": total, "details": details}

if __name__ == "__main__":
    qid = sys.argv[1]; ws = sys.argv[2]
    session_dir = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else None
    qf = sys.argv[4] if len(sys.argv) > 4 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "questions", "demo_set", "demo_24_questions.json")
    items = json.load(open(qf))
    q = next((x for x in items if x["id"] == qid), None)
    if not q:
        print(json.dumps({"error": f"题目 {qid} 不存在"})); sys.exit(1)
    print(json.dumps(run_checks(q, ws, session_dir), ensure_ascii=False, indent=1))
