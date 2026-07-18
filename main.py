import json
import subprocess
import urllib.request
from pathlib import Path


project_dir = Path(__file__).parent
api_key = (project_dir / ".deepseek-api-key").read_text().strip()
logs_dir = project_dir / "logs"
logs_dir.mkdir(exist_ok=True)

existing_log_numbers = [
    int(path.name.split("-", 1)[0])
    for path in logs_dir.glob("*.log")
    if path.name.split("-", 1)[0].isdigit()
]
log_number = max(existing_log_numbers, default=0) + 1

bash_tool = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Run a Bash command in the current project directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The Bash command to run.",
                }
            },
            "required": ["command"],
        },
    },
}


def write_log(direction, message):
    global log_number

    if isinstance(message, str):
        text = message
    else:
        text = json.dumps(message, indent=2, ensure_ascii=False)

    log_path = logs_dir / f"{log_number:03d}-{direction}.log"
    log_path.write_text(text + "\n")
    log_number += 1


def ask_deepseek(messages):
    body = {
        "model": "deepseek-v4-pro",
        "messages": messages,
        "tools": [bash_tool],
        "tool_choice": "auto",
        "stream": False,
    }
    write_log("am", body)

    request = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(body).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.load(response)

    write_log("ma", result)
    return result["choices"][0]["message"]


def run_bash(command):
    print(f"$ {command}")
    result = subprocess.run(
        command,
        shell=True,
        executable="/bin/bash",
        cwd=project_dir,
        capture_output=True,
        text=True,
    )
    return f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"


messages = []

while True:
    try:
        user_input = input("> ")
    except (EOFError, KeyboardInterrupt):
        print()
        break

    messages.append({"role": "user", "content": user_input})

    while True:
        reply = ask_deepseek(messages)
        messages.append(reply)
        tool_calls = reply.get("tool_calls", [])

        if not tool_calls:
            print(reply["content"])
            break

        for tool_call in tool_calls:
            arguments = json.loads(tool_call["function"]["arguments"])
            command = arguments["command"]
            write_log(
                "at",
                {
                    "tool_call_id": tool_call["id"],
                    "name": tool_call["function"]["name"],
                    "arguments": arguments,
                },
            )
            output = run_bash(command)
            tool_message = {
                "role": "tool",
                "tool_call_id": tool_call["id"],
                "content": output,
            }
            write_log("ta", tool_message)
            messages.append(tool_message)
