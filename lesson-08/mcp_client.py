import json
import os
import subprocess
import threading


TIMEOUT = 30
PROTOCOL_VERSION = "2025-11-25"

class MCPError(Exception):
    pass

class MCPServer:
    """一个 mcp 服务器进程，已经和它说话的方案"""

    def __init__(self, name, command, args=(), env=None) -> None:
        self.name = name
        self.proc = subprocess.Popen(
            [command, *args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            bufsize=1,
            # Windows 下 Python 子进程管道默认按系统编码(GBK)输出，强制 UTF-8 与客户端保持一致
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(env or {})},
        )
        self.next_id = 0
        self.lock = threading.Lock()  # 第 9 课子 agent 可能并发调用

    def _send(self, msg):
        # 一条一行
        self.proc.stdin.write(json.dumps(msg, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params=None):
        with self.lock:
            self.next_id += 1
            rid = self.next_id
            self._send(
                {"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}}
            )

            while True:
                line = self._readline()
                msg = json.loads(line)

                if msg.get("id") != rid:  # 服务器主动发来的消息
                    continue

                if "error" in msg:
                    raise MCPError(
                        f"{msg['error'].get('code')}: {msg['error'].get('message')}"
                    )
                return msg["result"]

    def notify(self, method, params=None):
        with self.lock:
            self._send({"jsonrpc": "2.0", "method": method, "params": params or {}})

    def _readline(self):

        result = []
        t = threading.Thread(target=lambda: result.append(self.proc.stdout.readline()))
        t.start()
        t.join(TIMEOUT)

        if not result or not result[0]:
            raise MCPError(f"MCP 服务器 {self.name} 没有响应或已退出")
        return result[0]

    def initialize(self):
        info = self.request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "nami-agent", "version": "0.8"},
            },
        )

        self.notify("notifications/initialized")
        return info

    def list_tools(self):
        tools, cursor = [], None

        while True:
            result = self.request("tools/list", {"cursor": cursor} if cursor else {})
            tools += result.get("tools", [])
            cursor = result.get("nextCursor")
            if not cursor:
                return tools

    def call_tool(self, tool, args):
        result = self.request("tools/call", {"name": tool, "arguments": args})
        parts = []

        for block in result.get("content", []):
            if block.get("type") == "text":
                parts.append(block["text"])
            else:
                # 其他类型，这一版先不处理，告知模型即可
                parts.append(f"[{block.get('type')} 内容，已省略]")

        text = "\n".join(parts) or "(空结果)"
        return f"Error: {text}" if result.get("isError") else text
