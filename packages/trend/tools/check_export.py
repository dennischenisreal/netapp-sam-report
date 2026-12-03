import argparse
import hashlib
import json
from pathlib import Path
import re


def check(root, private_tokens=None):
    manifest = json.loads((root / "config/export-allowlist.json").read_text(encoding="utf-8"))
    selected = manifest["files"]
    if len(set(selected)) != len(selected):
        raise ValueError("Duplicate allowlist entry")
    tokens = []
    if private_tokens:
        tokens = json.loads(private_tokens.read_text(encoding="utf-8"))["tokens"]
    result = {}
    for relative in selected:
        path = (root / relative).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Allowlist escape")
        if any(part in {".local", "baselines", ".git", "__pycache__"} for part in Path(relative).parts):
            raise ValueError("Private path selected")
        if relative.endswith(".local.json") or path.suffix.lower() in {".xlsx", ".7z", ".zip", ".csv", ".html"}:
            raise ValueError("Private/runtime artifact selected")
        payload = path.read_bytes()
        content = payload.decode("utf-8")
        if re.search(r"[A-Za-z]:[\\/]+Users[\\/]+", content, re.IGNORECASE):
            raise ValueError(f"Personal absolute path in {relative}")
        if any(token and token.casefold() in content.casefold() for token in tokens):
            raise ValueError(f"Private token in {relative}")
        result[relative] = hashlib.sha256(payload).hexdigest()
    return {"status": "source_allowlist_check_passed", "file_count": len(result),
            "private_token_check": bool(private_tokens), "files": result,
            "not_a_release": True, "copied_or_uploaded": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only source allowlist/privacy guard; not an export or upload")
    parser.add_argument("--private-tokens", type=Path)
    arguments = parser.parse_args()
    print(json.dumps(check(Path(__file__).resolve().parents[1], arguments.private_tokens), indent=2))
