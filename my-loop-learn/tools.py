import subprocess
# from pathlib import Path

MAX_OUTPUT = 4000  # 工具返回给大模型的最大字符数
TOOLS = {}


def tool(name, desc, parameters):
    """装饰器： 把一个函数注册为工具"""

    def decorator(func):
        TOOLS[name] = {
            "scheme": {
                "type": "function",
                "function": {
                    "name": name,
                    "description": desc,
                    "parameters": parameters,
                },
            },
            "func": func
        }

    return decorator

# 返回给模型的说明书
def get_scheme():
    return [t["scheme"] for t in TOOLS.values()]

def _params(**props):
    """简写参数"""
    return {
        "type": "object",
        "properties": {
            k: { "type":  "string", "description": v } for k,v in props.items()
        },
        "required": list(props),
    }


@tool(
    "read_file",
    "读取文件内容",
    _params(path="文件路径")
)
def read_file(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


@tool(
    "write_file",
    "写入文件内容",
    _params(path="文件路径", content="写入的内容")
)
def write_file(path: str, content: str) -> str:
    with open(path, encoding="utf-8") as f:
        f.write(content)
    return f"已写入{len(content)}字符"


@tool(
    "run_shell",
    "运行 shell 命令",
    _params(command="要运行的命令")
)
def run_shell(command: str) -> str:
    if input(f"[需要确认]：{command} 是否允许执行？(y/n)").strip().lower != "y":
        return "用户拒绝执行该命令"
    try:
        p = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=60
        )
    except subprocess.TimeoutExpired:
        return f"命令超时（60秒）"
    return (p.stdout + p.stderr)[-4000:] or "无输出"



def excute(name, args) -> str:
    """执行工具，永远返回字符串，永远不抛异常"""
