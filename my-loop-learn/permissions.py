import os
import re
import sys
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from textwrap import indent

# agent 只允许碰这个目录，默认是启动时的当前目录
WORKSPACE = Path(os.environ.get("NAMI_WORKSPACE", os.getcwd())).resolve()


class Risk(Enum):
    SAFE = "safe"  # 只读：直接放行
    CONFIRM = "confirm"  # 有副作用：问人
    DENY = "deny"  # 永远不允许


# 工具风险记录表

TOOL_RISK = {
    "list_dir": Risk.SAFE,
    "read_file": Risk.SAFE,
    "get_time": Risk.SAFE,
    "write_file": Risk.CONFIRM,
    "run_shell": Risk.CONFIRM,
    "fetch_url": Risk.CONFIRM,
    "edit_file": Risk.CONFIRM,
}

# 允许“本次会话一直允许”的工具， run_shell 不在里面。每条命令都要过目
REMEMBERABLE = {"write_file"}


# 明显的灾难性命令。注意：这是安全带。不是边界
SHELL_DENY_PATTERNS = [
    r"\brm\s+(-[a-zA-Z]*[rf][a-zA-Z]*\s+)+(/|~|\*)",  # rm -rf / ~ *
    r"\bsudo\b",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r":\(\)\s*\{",  # fork bomb
    r"(curl|wget)\b.*\|\s*(sh|bash)\b",  # curl ... | sh
    r">\s*/dev/sd",
]


def render_call(name, args, max_chars: int = 400):
    if name == "run_shell":
        return f" $ {args.get('command', '')}"

    if name == "write_file":
        content = args.get("content", "")
        preview = content[:max_chars]
        if len(content) > max_chars:
            preview += f"\n...（已截断，共 {len(content)} 字符）"
        return f" 路径：{args.get('path')} \n" + indent(preview, "  ")

    return f"{args}"


def resolve_in_workspace(path):
    p = Path(path).expanduser()

    if not p.is_absolute():
        p = WORKSPACE / p
    p = p.resolve()
    return p if p.is_relative_to(WORKSPACE) else None


@dataclass
class Decision:
    allowed: bool
    reason: str = ""


class PermissionManager:
    def __init__(self, ask=None):
        self.always_allowed = set()
        # ask 可注入： ask(name, args) -> ("y" | "n"  | "a"， 拒绝原因)
        self.ask = ask or self._ask_terminal

    # 对外入口
    def check(self, name: str, args: dict) -> Decision:
        # 第一关硬规则
        reason = self._hard_limits(name, args)

        if reason:
            return Decision(False, reason)

        # 第二关：风险分级
        risk = TOOL_RISK.get(name, Risk.CONFIRM)
        if risk is Risk.DENY:
            return Decision(False, f"工具{name}被策略禁用")

        if risk is Risk.SAFE or name in self.always_allowed:
            return Decision(True)

        # 第三关：人工确认

        return self._confirm(name, args)

    # 第一关
    def _hard_limits(self, name, args: dict):
        if name in ("read_file", "write_file", "list_dir"):
            path = args.get("path", ".")
            if resolve_in_workspace(path) is None:
                return f"路径{path}在工作区 {WORKSPACE} 之外，禁止访问"

        if name == "run_shell":
            cmd = args.get("command", "")
            for pat in SHELL_DENY_PATTERNS:
                if re.search(pat, cmd):
                    return f"命中危险命令，已被策略拦截: {cmd!r}"

        return None

    # 第三关
    def _confirm(self, name, args):
        answer, note = self.ask(name, args)
        if answer == "a" and name in REMEMBERABLE:
            self.always_allowed.add(name)
            return Decision(True)

        if answer in ("y", "a"):
            return Decision(True)

        msg = "用户拒绝了这次操作"

        if note:
            msg += f"原因: {note}"

        msg += "不要重试同一操作；请换一种方式，或向用户说明"
        return Decision(False, msg)

    @staticmethod
    def _ask_terminal(name, args):
        if not sys.stdin.isatty():
            return "n", "当前是非交互环境，无法确认"

        print(f"\n ⚠️  Agent 想执行：{name}")

        options = "[y]允许 / [n]拒绝" + (
            " / [a]本次会话一直允许" if name in REMEMBERABLE else ""
        )

        while True:
            ans = input(f"{options} > ").strip().lower()
            if ans in ("y", "n") or (ans == "a" and name in REMEMBERABLE):
                break
        note = input("拒绝原因 (可选，回车跳过)>").strip() if ans == "n" else ""
        return ans, note
