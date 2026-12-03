"""Build standalone PA and Trend Skill ZIPs from the reviewed source inventory."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from acceptance_support import PROJECT, checked_path, digest


def archive_payload(report, inventory):
    name = f"netapp-{report}-report-portable"
    prefix = f"packages/{report}/"
    payload = {
        "SKILL.md": (PROJECT / "packaging/skills" / name / "SKILL.md").read_bytes(),
        "prepare.py": (PROJECT / "packaging/prepare_report_skill.py").read_bytes(),
    }
    for entry in inventory:
        path = entry["path"]
        if not path.startswith(prefix):
            continue
        relative = checked_path(path.removeprefix(prefix))
        if relative.parts[0] == ".github" or relative.name in {"SKILL.md", "openai.yaml"}:
            continue
        source = PROJECT / path
        if source.resolve() != source:
            raise ValueError(f"Linked source: {path}")
        data = source.read_bytes()
        if len(data) != entry["bytes"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Source differs from reviewed inventory: {path}")
        target = f"runtime/{relative.as_posix()}"
        if target in payload:
            raise ValueError(f"Duplicate source: {path}")
        payload[target] = data
    entry_point = {"pa": "run_pa_report.py", "trend": "trend.py"}[report]
    for required in (entry_point, "requirements.txt", "VERSION"):
        if f"runtime/{required}" not in payload:
            raise ValueError(f"Missing {report} runtime file: {required}")
    return name, payload


def build(output):
    output = output.resolve()
    output.relative_to((PROJECT / ".local").resolve())
    inventory = json.loads((PROJECT / "package-manifest.json").read_text(encoding="utf-8"))["files"]
    packages = [archive_payload(report, inventory) for report in ("pa", "trend")]
    output.mkdir(parents=True, exist_ok=False)
    checksums = []
    for name, payload in packages:
        archive = output / f"{name}.zip"
        with ZipFile(archive, "x", compression=ZIP_DEFLATED) as stream:
            for path, data in sorted(payload.items()):
                info = ZipInfo(path, date_time=(2020, 1, 1, 0, 0, 0))
                info.compress_type = ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                stream.writestr(info, data)
        checksums.append(f"{digest(archive)}  {archive.name}")
    (output / "SHA256SUMS.txt").write_text("\n".join(checksums) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    build(parser.parse_args().output)
