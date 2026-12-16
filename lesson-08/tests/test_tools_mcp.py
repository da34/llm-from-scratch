import json
import random
import string

import tools
from permissions import Risk


def _rand_ident(rng, min_len=3, max_len=8):
    alphabet = string.ascii_lowercase + string.digits + "-"
    first = rng.choice(string.ascii_lowercase)
    rest = "".join(rng.choice(alphabet) for _ in range(rng.randint(min_len - 1, max_len - 1)))
    return (first + rest).replace("--", "-")


def test_load_servers_property_based(tmp_path, monkeypatch):
    """随机生成 MCP 配置，验证 servers 遍历与 safe_tools 解析在各类合法输入下保持一致。"""
    rng = random.Random(20261216)

    for trial in range(50):
        fresh_tools = {}
        fresh_risk = {}
        fresh_servers = {}
        monkeypatch.setattr(tools, "TOOLS", fresh_tools)
        monkeypatch.setattr(tools, "TOOL_RISK", fresh_risk)
        monkeypatch.setattr(tools, "SERVERS", fresh_servers)

        omit_servers = trial == 0 or rng.random() < 0.15
        expected_servers = {}
        server_tools_map = {}

        if omit_servers:
            config = {"other": "ignored"}
        else:
            server_count = rng.randint(0, 5)
            names = []
            while len(names) < server_count:
                cand = _rand_ident(rng)
                if cand not in names:
                    names.append(cand)

            for name in names:
                tool_count = rng.randint(0, 4)
                tool_names = []
                while len(tool_names) < tool_count:
                    t = _rand_ident(rng)
                    if t not in tool_names:
                        tool_names.append(t)
                server_tools_map[name] = tool_names

                spec = {"command": f"cmd-{_rand_ident(rng)}"}
                if rng.random() < 0.6:
                    spec["args"] = [f"--flag-{i}" for i in range(rng.randint(0, 3))]
                if rng.random() < 0.5:
                    spec["env"] = {f"VAR_{i}": _rand_ident(rng) for i in range(rng.randint(0, 2))}

                safe_mode = rng.choice(["omit", "none", "empty", "list"])
                if safe_mode == "none":
                    spec["safe_tools"] = None
                elif safe_mode == "empty":
                    spec["safe_tools"] = []
                elif safe_mode == "list":
                    pool = tool_names + [f"extra-{_rand_ident(rng)}"]
                    picked = [rng.choice(pool) for _ in range(rng.randint(1, 5))]
                    spec["safe_tools"] = picked

                expected_servers[name] = spec

            config = {"servers": expected_servers}

        config_file = tmp_path / f"mcp_{trial}.json"
        config_file.write_text(json.dumps(config), encoding="utf-8")

        created = {}

        class FakeMCPServer:
            def __init__(self, name, command, args=(), env=None):
                self.name = name
                self.command = command
                self.args = args
                self.env = env
                self.init_calls = 0
                created[name] = self

            def initialize(self):
                self.init_calls += 1

            def list_tools(self):
                return [{"name": t} for t in server_tools_map[self.name]]

        monkeypatch.setattr(tools, "MCPServer", FakeMCPServer)

        logs = []
        tools.load_servers(config_file, log=logs.append)

        assert all("启动失败" not in line for line in logs), logs
        assert set(fresh_servers) == set(expected_servers)
        assert set(created) == set(expected_servers)

        for name, spec in expected_servers.items():
            srv = created[name]
            assert srv.init_calls == 1
            assert srv.command == spec["command"]
            assert srv.args == spec.get("args", [])
            assert srv.env == spec.get("env")

        expected_tool_keys = {
            f"mcp__{name}__{t}"
            for name, tlist in server_tools_map.items()
            for t in tlist
        }
        assert set(fresh_tools) == expected_tool_keys

        for name, tlist in server_tools_map.items():
            safe_set = set(expected_servers[name].get("safe_tools") or [])
            for t in tlist:
                full = f"mcp__{name}__{t}"
                if t in safe_set:
                    assert fresh_risk.get(full) == Risk.SAFE
                else:
                    assert full not in fresh_risk
