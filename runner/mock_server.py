#!/usr/bin/env python3
"""评测 mock 服务：本地 HTTP（web_fetch）+ Anthropic Messages（web_search）。
用法: python mock_server.py <questions.json> <question_id> [fetch_port] [search_port]
"""
import json, sys, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

def load_mock(qf, qid):
    items = json.load(open(qf))
    q = next((x for x in items if x["id"] == qid), None)
    return (q or {}).get("mock") or {}

class FetchHandler(BaseHTTPRequestHandler):
    mock = {}
    def do_GET(self):
        path = self.path
        for entry in self.mock.get("web_fetch", []):
            pat = entry.get("url_pattern", "")
            # 兼容含端口前缀的 pattern（如 "127.0.0.1:18737/status/api/uptime"）
            pat_path = pat.split("/", 3)[-1] if "://" in pat or (":" in pat and "/" in pat) else pat
            if pat_path.startswith("/"):
                pat_path = pat_path[1:]
            path_clean = path.lstrip("/")
            if pat and (pat_path in path_clean or path_clean.startswith(pat_path)):
                body = entry.get("content", "").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
        body = b"not found"
        self.send_response(404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

class SearchHandler(BaseHTTPRequestHandler):
    """Anthropic Messages 最小 mock：收到 web_search 工具请求，返回 mock 结果。
    简化协议：POST /v1/messages，body 含 tool_use web_search；响应返回 assistant tool_use，
    第二次请求（tool_result）返回最终文本。此处直接返回 tool_result 文本。"""
    mock = {}
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            req = {}
        query = ""
        # 提取 web_search 查询（tool_use 或用户消息里）
        for block in (req.get("messages") or [])[-1:]:
            for c in (block.get("content") or []):
                if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "web_search":
                    query = str(c.get("input", {}).get("query", ""))
                if isinstance(c, dict) and c.get("type") == "text" and not query:
                    t = str(c.get("text", ""))
                    marker = "Perform a web search for the query:"
                    if marker in t:
                        query = t.split(marker, 1)[1].strip()
        # 匹配 mock
        result = "（无搜索结果）"
        for entry in self.mock.get("web_search", []):
            pat = entry.get("query_pattern", "")
            if pat and (pat.lower() in query.lower() or query.lower() in pat.lower()):
                result = entry.get("result", "")
                break
        body = json.dumps({
            "id": "msg_mock",
            "type": "message",
            "role": "assistant",
            "content": [
                # dsh-web-search-deepseek 只认 web_search_tool_result 块（0.3.0）
                {"type": "web_search_tool_result", "tool_use_id": "srvtoolu_mock",
                 "content": [{"type": "web_search_result",
                              "url": "https://mock.local/" + (query.replace(" ", "_")[:80] or "search"),
                              "title": query or "mock",
                              "snippet": result}]},
                {"type": "text", "text": result},
            ],
            "stop_reason": "end_turn",
            "usage": {"input_tokens": 10, "output_tokens": 10},
        }).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

def main():
    qf, qid = sys.argv[1], sys.argv[2]
    fp = int(sys.argv[3]) if len(sys.argv) > 3 else 18737
    sp = int(sys.argv[4]) if len(sys.argv) > 4 else 18738
    mock = load_mock(qf, qid)
    FetchHandler.mock = mock
    SearchHandler.mock = mock
    fsrv = HTTPServer(("127.0.0.1", fp), FetchHandler)
    ssrv = HTTPServer(("127.0.0.1", sp), SearchHandler)
    threading.Thread(target=fsrv.serve_forever, daemon=True).start()
    threading.Thread(target=ssrv.serve_forever, daemon=True).start()
    print(f"[mock_server] {qid} web_fetch@:{fp} web_search@:{sp} 就绪", flush=True)
    threading.Event().wait()

if __name__ == "__main__":
    main()
