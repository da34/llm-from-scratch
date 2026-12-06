import os
from pathlib import Path
from enum import Enum
from dataclasses import dataclass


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


@dataclass
class Decision:
    allowed: bool
    reason: str = ""


class PermissionManager:
    def __init__(self, ask=None):
        self.always_allowed = set()
        # ask 可注入： ask(name, args) -> ("y" | "n"  | "a"， 拒绝原因)
        self.ask = ask or self._ask_terminal


    def check(self, name: str, args: dict) -> Decision:
        # 第一关硬规则
        reason = self._hard_linits(name, args)

        if reason:
            return Decision(False, reason)

    def _ask_terminal():
        pass
