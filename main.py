import json
import os
import urllib.error
import urllib.request
from pathlib import Path


def deepseek_api_key():
    local_key_file = Path(__file__).with_name(".deepseek-api-key")
    if local_key_file.is_file():
        return local_key_file.read_text().strip()

    for variable_name in ("CORE_AGENT_DEEPSEEK_API_KEY", "DEEPSEEK_API_KEY"):
        if api_key := os.getenv(variable_name, "").strip():
            return api_key

    key_file = os.getenv("CORE_AGENT_DEEPSEEK_API_KEY_FILE", "").strip()
    if key_file:
        return Path(key_file).read_text().strip()

    raise RuntimeError(
        "DeepSeek API key not found. Set DEEPSEEK_API_KEY or "
        "CORE_AGENT_DEEPSEEK_API_KEY_FILE."
    )


def ask_deepseek(messages):
    base_url = os.getenv(
        "CORE_AGENT_DEEPSEEK_BASE_URL", "https://api.deepseek.com"
    ).rstrip("/")
    model = (
        os.getenv("CORE_AGENT_DEEPSEEK_MODEL")
        or os.getenv("DEEPSEEK_MODEL")
        or "deepseek-v4-pro"
    )
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0,
        "stream": False,
    }
    request = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {deepseek_api_key()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.load(response)
    except urllib.error.HTTPError as error:
        details = error.read().decode(errors="replace")
        raise RuntimeError(f"DeepSeek returned HTTP {error.code}: {details}") from error
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach DeepSeek: {error.reason}") from error

    try:
        return result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError("DeepSeek returned an unexpected response.") from error


messages = []

while True:
    try:
        user_input = input("> ")
    except (EOFError, KeyboardInterrupt):
        print()
        break

    messages.append({"role": "user", "content": user_input})

    try:
        reply = ask_deepseek(messages)
    except RuntimeError as error:
        messages.pop()
        print(f"Error: {error}")
        continue

    print(reply)
    messages.append({"role": "assistant", "content": reply})
