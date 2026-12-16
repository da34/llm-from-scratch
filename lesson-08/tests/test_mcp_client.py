import random
import subprocess
import sys
from pathlib import Path

import pytest

import mcp_client

DEMO_SERVER = Path(__file__).resolve().parent.parent / "demo_mcp_server.py"


@pytest.mark.parametrize("env_mode", ["unset", "gbk_polluted"])
def test_mcp_server_utf8_and_list_tools_property(monkeypatch, env_mode):
    """验证未开启 PYTHONUTF8 或被 GBK 环境变量污染时，MCP 握手、中文工具列表与随机文本调用均正常工作。"""
    if env_mode == "unset":
        monkeypatch.delenv("PYTHONUTF8", raising=False)
        monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    else:
        monkeypatch.setenv("PYTHONUTF8", "0")
        monkeypatch.setenv("PYTHONIOENCODING", "gbk")

    monkeypatch.setattr(mcp_client, "TIMEOUT", 5)

    server = mcp_client.MCPServer("demo", sys.executable, [str(DEMO_SERVER)])
    try:
        info = server.initialize()
        assert info["serverInfo"]["name"] == "demo"

        listed = server.list_tools()
        by_name = {t["name"]: t for t in listed}
        assert set(by_name) == {"now", "word_count"}
        assert by_name["now"]["description"] == "返回当前的本地时间。"
        assert by_name["word_count"]["description"] == "统计一段文字的字符数和行数。"

        rng = random.Random(20261216)
        chars = list("abcXYZ012 \n未知方法返回当前本地时间统计字符数和行数测试🚀🎉")
        samples = ["未知方法", "返回"]
        for _ in range(28):
            length = rng.randint(0, 25)
            samples.append("".join(rng.choice(chars) for _ in range(length)))

        for text in samples:
            expected = f"{len(text)} 个字符，{len(text.splitlines()) or 1} 行"
            assert server.call_tool("word_count", {"text": text}) == expected
    finally:
        for stream in (server.proc.stdin, server.proc.stdout):
            if stream is not None:
                try:
                    stream.close()
                except OSError:
                    pass
        if server.proc.poll() is None:
            server.proc.terminate()
            try:
                server.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.proc.kill()
                server.proc.wait(timeout=5)
