import argparse
import json
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
CONFIG_FILENAME = "deepseek_config.example.json"
PROMPT_PATH = ROOT / "prompt.txt"


def main():
    parser = argparse.ArgumentParser(description="Send prompt.txt to DeepSeek.")
    parser.add_argument(
        "--project-root",
        type=Path,
        default=ROOT,
        help=f"Folder containing {CONFIG_FILENAME} (default: script folder)",
    )
    args = parser.parse_args()
    config_path = args.project_root.expanduser().resolve() / CONFIG_FILENAME

    try:
        config = json.loads(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise SystemExit(f"Missing config file: {config_path}") from error
    except json.JSONDecodeError as error:
        raise SystemExit(f"{config_path.name} is not valid JSON: {error}") from error

    api_key = config.get("api_key") if isinstance(config, dict) else None
    if (
        not isinstance(api_key, str)
        or not api_key.strip()
        or api_key.strip() == "YOUR_DEEPSEEK_API_KEY"
    ):
        raise SystemExit(f"Set api_key in {config_path} to your DeepSeek API key.")

    try:
        prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    except FileNotFoundError as error:
        raise SystemExit(f"Missing prompt file: {PROMPT_PATH.name}") from error
    if not prompt:
        raise SystemExit(f"{PROMPT_PATH.name} is empty; add a prompt and try again.")

    api_key = api_key.strip()
    base_url = config.get("base_url", "https://api.deepseek.com").rstrip("/")
    model = config.get("model", "deepseek-flash")
    if not isinstance(base_url, str) or not isinstance(model, str):
        raise SystemExit("base_url and model in the config must be strings.")

    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }).encode("utf-8")
    request = Request(
        f"{base_url}/chat/completions",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"DeepSeek API returned HTTP {error.code}: {details}"
        ) from error
    except URLError as error:
        raise RuntimeError(f"Could not connect to DeepSeek: {error.reason}") from error

    try:
        answer = result["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise RuntimeError("DeepSeek returned an unexpected response.") from error
    if not isinstance(answer, str):
        raise RuntimeError("DeepSeek returned a non-text response.")

    print(answer)


if __name__ == "__main__":
    main()