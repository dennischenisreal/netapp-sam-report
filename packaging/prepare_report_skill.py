"""Prepare a portable NetApp PA or Trend Skill in its own Python environment."""

import argparse
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import urlopen
import venv

ROOT = Path(__file__).resolve().parent / "runtime"
ECHARTS_URL = "https://registry.npmjs.org/echarts/-/echarts-5.4.3.tgz"
ECHARTS_SHA256 = "89f6b509a83b3694645a8ec0dc8808999bb96610eac9e718fbda4726bb694eaf"
ECHARTS_MAX_BYTES = 10_000_000
ECHARTS_FILES = {
    "dist/echarts.min.js": "1156429a16a38cb8604dcc6518c19406d4226142d908f8edd2e3531443c54d19",
    "LICENSE": "9ef11df57e751e8c6d10d54e1855c64d316627bbe89e73326de7e3ccdb8184aa",
    "NOTICE": "7129cc3d8db9a2e10b820ad6f5f69ffcde16c110d48c2e41917a2d8e81ab57fb",
}


def checked_bytes(data, expected, name):
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Checksum mismatch: {name}")
    return data


def prepare_echarts(archive):
    target = ROOT / ".local/echarts-5.4.3/package"
    if target.exists():
        for relative, digest in ECHARTS_FILES.items():
            checked_bytes((target / relative).read_bytes(), digest, target / relative)
        return target
    if archive:
        with archive.open("rb") as stream:
            data = stream.read(ECHARTS_MAX_BYTES + 1)
    else:
        print(f"Downloading ECharts 5.4.3 from {ECHARTS_URL}", flush=True)
        with urlopen(ECHARTS_URL, timeout=60) as stream:
            data = stream.read(ECHARTS_MAX_BYTES + 1)
    checked_bytes(data, ECHARTS_SHA256, archive or ECHARTS_URL)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="echarts-", dir=target.parent) as temp:
        staging = Path(temp) / "package"
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as bundle:
            for relative, digest in ECHARTS_FILES.items():
                member = bundle.getmember(f"package/{relative}")
                if not member.isfile():
                    raise ValueError(f"Expected regular archive member: {relative}")
                with bundle.extractfile(member) as file:
                    payload = checked_bytes(file.read(), digest, relative)
                output = staging / relative
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(payload)
        if not target.exists():
            staging.rename(target)
    return target


def prepare_artifact_modules(modules):
    target = ROOT / "node_modules"
    if target.exists() or target.is_symlink():
        if modules and target.resolve() != modules.resolve():
            raise FileExistsError(f"Existing dependency directory differs: {target}")
        if not (target / "@oai/artifact-tool/package.json").is_file():
            raise FileNotFoundError(f"Artifact Tool missing from existing directory: {target}")
        return
    bundled = Path.home() / ".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
    source = (modules or bundled).resolve()
    if not (source / "@oai/artifact-tool/package.json").is_file():
        raise FileNotFoundError(
            "Artifact Tool is required for PA Excel. Supply --artifact-modules "
            "with a compatible node_modules directory containing @oai/artifact-tool."
        )
    if os.name == "nt":
        environment = {**os.environ, "NETAPP_PA_LINK": str(target), "NETAPP_PA_MODULES": str(source)}
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
             "-Path $env:NETAPP_PA_LINK -Target $env:NETAPP_PA_MODULES | Out-Null"],
            env=environment, check=True,
        )
    else:
        target.symlink_to(source, target_is_directory=True)


def prepare_python():
    directory = ROOT / ".local/venv"
    executable = directory / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not executable.is_file():
        venv.EnvBuilder(with_pip=True).create(directory)
    subprocess.run(
        [str(executable), "-m", "pip", "--disable-pip-version-check", "install", "-r",
         str(ROOT / "requirements.txt")],
        check=True,
    )
    print(f"Python: {executable}", flush=True)
    return [str(executable), "-X", "utf8", "-B"]


def main():
    pa = (ROOT / "run_pa_report.py").is_file()
    trend = (ROOT / "trend.py").is_file()
    if pa == trend:
        raise ValueError("Run prepare.py from the root of one complete PA or Trend Skill package.")
    parser = argparse.ArgumentParser(description=__doc__)
    if pa:
        parser.add_argument("--artifact-modules", type=Path, help="Compatible existing node_modules directory")
    else:
        parser.add_argument("--echarts-archive", type=Path, help="Local echarts-5.4.3.tgz for an offline chart setup")
        parser.add_argument("--demo", metavar="RUN_ID", help="Generate a fictional two-period Trend Report")
    args = parser.parse_args()
    if trend and args.demo and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", args.demo):
        parser.error("--demo requires a run ID of 1–80 letters, digits, dots, hyphens or underscores")
    if pa:
        prepare_artifact_modules(args.artifact_modules)
        python = prepare_python()
        subprocess.run([*python, str(ROOT / "run_pa_report.py"), "--doctor"], check=True)
    else:
        chart = prepare_echarts(args.echarts_archive)
        python = prepare_python()
        subprocess.run([*python, str(ROOT / "trend.py"), "doctor"], check=True)
        if args.demo:
            demo = subprocess.run(
                [*python, str(ROOT / "tools/verify_customer.py"), "--sam-code", str(ROOT / "sam_engine"),
                 "--echarts-package", str(chart), "--run-id", args.demo],
                capture_output=True, encoding="utf-8", errors="replace",
            )
            if demo.returncode:
                print(demo.stdout, end="")
                print(demo.stderr, end="", file=sys.stderr)
                demo.check_returncode()
            print(f"Demo: {ROOT / 'outputs' / args.demo / 'index.html'}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Preparation failed: {error}")
