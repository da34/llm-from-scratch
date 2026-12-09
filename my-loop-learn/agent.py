from json.decoder import JSONDecodeError
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI
import json
from tools import excute,get_scheme
from permissions import PermissionManager

load_dotenv()

client = OpenAI(
    api_key=os.environ.get("API_KEY"),
    base_url=os.environ.get("BASE_URL"),
)

MODEL = os.environ.get("MODEL", "workbuddy-ai/hy4flash-free")
MAX_STEPS = 20  # 防止死循环：Agent 最多转 20 圈
BASE_SYSTEM = (
    "你是一个能使用工具的助手，在用户当前目录下完成任务。"
    "必要时调用工具，完成后用简洁的语言汇报结果。"
)

pems = PermissionManager()

def handle_call(tool):
    name = tool.function.name
    try:
        args = json.loads(tool.function.arguments or "{}")
    except json.JSONDecodeError: # 工具出错要告诉模型，可以自我调整
        return "error: 参数不是合法的json"

    decision = pems.check(name, args)

    if not decision.allowed:
        return f"[权限拒绝]{decision.reason}"

    return excute(name, args)

def run(messages, input, client):
    messages.append({"role": "user", "content": input})

    for step in range(1, MAX_STEPS + 1):
        resp = client.chat.completions.create(model=MODEL, messages=messages, tools=get_scheme())
        msg = resp.choices[0].message
        tool_calls = msg.tool_calls

        # 没有工具调用了，证明结束了
        if not tool_calls:
            print(f"\n完成，共{step}步，\n{msg.content}")
            return

        messages.append(msg.model_dump(exclude_none=True))
        # 模型要工具调用
        for tool in tool_calls:
            name = tool.function.name
            id = tool.id
            print(f"{step}步，调用 {name}")
            result = handle_call(tool)
            messages.append({ "role": "tool", "tool_call_id": id, "content": result })



def main():
    messages = [{"role": "system", "content": BASE_SYSTEM}]
    while True:
        q = input("你> ").strip()
        if q in ("exit", "quit"):
            break
        run(messages, q, client)


if __name__ == "__main__":
    main()
