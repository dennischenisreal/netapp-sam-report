import json
from pathlib import Path
import subprocess
import sys


def main():
    project = Path(__file__).resolve().parents[3]
    config = project / "config" / "project.local.json"
    executable = sys.executable
    if config.is_file():
        configured = json.loads(config.read_text(encoding="utf-8")).get("python")
        if configured:
            candidate = Path(configured)
            executable = str(candidate if candidate.is_absolute() else (config.parent / candidate).resolve())
            if not Path(executable).is_file():
                raise FileNotFoundError("Configured Python is unavailable; update private configuration")
    return subprocess.call([executable, "-X", "utf8", "-B", str(project / "trend.py"), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
