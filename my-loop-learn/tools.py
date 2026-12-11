import subprocess

# from pathlib import Path

MAX_OUTPUT = 8000  # 工具返回给大模型的最大字符数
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
            "func": func,
        }
        return func

    return decorator


# 返回给模型的说明书
def get_scheme():
    return [t["scheme"] for t in TOOLS.values()]


def _params(**props):
    """简写参数"""
    return {
        "type": "object",
        "properties": {
            k: {"type": "string", "description": v} for k, v in props.items()
        },
        "required": list(props),
    }


@tool("read_file", "读取文件内容", _params(path="文件路径"))
def read_file(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


@tool("write_file", "写入文件内容", _params(path="文件路径", content="写入的内容"))
def write_file(path: str, content: str) -> str:
    with open(path, encoding="utf-8") as f:
        f.write(content)
    return f"已写入{len(content)}字符"


@tool("run_shell", "运行 shell 命令", _params(command="要运行的命令"))
def run_shell(command: str) -> str:
    p = subprocess.run(
        command,
        shell=True,
        # cwd=WORKSPACE,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return f"{(p.stdout + p.stderr)[-MAX_OUTPUT:]}" or "无输出"


def excute(name, args) -> str:
    """执行工具，永远返回字符串，永远不抛异常"""
    if not TOOLS[name]:
        return f"不存在{name}的工具"

    try:
        result = TOOLS[name]["func"](**args)
    except Exception as e:
        return f"{type(e).__name__}:{e}"


    contentLen = len(result)

    # 进行裁剪
    if contentLen < MAX_OUTPUT:
        print(result)
        return result


    half = int(MAX_OUTPUT / 2)

    tailLen = contentLen - half

    head = result[0:half]
    tail = result[tailLen:]
    print(f"{head}...中间已省略{contentLen- MAX_OUTPUT}字符...{tail}")
    return f"{head}...中间已省略{contentLen- MAX_OUTPUT}字符...{tail}"
