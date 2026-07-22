import json
import shutil
import subprocess
import tempfile
import urllib.request
from pathlib import Path


project_dir = Path(__file__).parent
api_key = (project_dir / ".deepseek-api-key").read_text().strip()
logs_dir = project_dir / "logs"
shutil.rmtree(logs_dir, ignore_errors=True)
logs_dir.mkdir()
log_number = 1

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


def ask_local_gpt(messages):
    prompt = f"""You are the brain of a simple agent.
Do not use your own tools. Return exactly one JSON object and no markdown.

Return one of these shapes:
{{"answer": "your final answer"}}
{{"capabilityId": "bash", "input": {{"command": "the Bash command"}}}}

Conversation:
{json.dumps(messages, indent=2)}
"""
    write_log("am", prompt)

    with tempfile.TemporaryDirectory() as temp_dir:
        response_path = Path(temp_dir) / "response.json"
        subprocess.run(
            [
                "codex",
                "--ask-for-approval",
                "never",
                "exec",
                "--json",
                "--sandbox",
                "read-only",
                "--skip-git-repo-check",
                "--ephemeral",
                "--ignore-user-config",
                "--ignore-rules",
                "--config",
                "mcp_servers={}",
                "--disable",
                "shell_tool",
                "--disable",
                "unified_exec",
                "--cd",
                temp_dir,
                "--output-last-message",
                str(response_path),
                "-",
            ],
            input=prompt,
            capture_output=True,
            text=True,
            check=True,
        )
        result = json.loads(response_path.read_text())

    write_log("ma", result)

    if "answer" in result:
        return {"role": "assistant", "content": result["answer"]}

    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": f"local-{len(messages)}",
                "type": "function",
                "function": {
                    "name": result["capabilityId"],
                    "arguments": json.dumps(result["input"]),
                },
            }
        ],
    }


def ask_model(brain, messages):
    if brain == "deepseek":
        return ask_deepseek(messages)
    return ask_local_gpt(messages)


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
brain = "local-gpt"

print("Brain: local-gpt (switch with /model deepseek or /model local-gpt)")

while True:
    try:
        user_input = input("> ")
    except (EOFError, KeyboardInterrupt):
        print()
        break

    if user_input == "/model":
        print(f"Brain: {brain}")
        continue

    if user_input in ("/model deepseek", "/model local-gpt"):
        brain = user_input.split()[1]
        print(f"Brain: {brain}")
        continue

    messages.append({"role": "user", "content": user_input})

    while True:
        reply = ask_model(brain, messages)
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
