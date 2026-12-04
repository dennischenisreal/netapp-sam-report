import hashlib
import json
from datetime import date
from html.parser import HTMLParser
import os
import re
from pathlib import Path
import shutil
import subprocess
from urllib.parse import unquote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile


def snapshot_sam(root, target, names):
    """Stage stable read-only copies before SAM selects its reporting periods."""
    evidence = {}
    for name in names:
        source = root / name
        folder = target / name
        folder.mkdir(parents=True)
        evidence[name] = []
        files = [item for item in source.iterdir() if item.is_file() and not item.name.startswith("~$")
                 and (item.suffix.lower() == ".xlsx" or item.name.endswith(".run.json"))]
        for item in sorted(files):
            copy = folder / item.name
            before = item.stat()
            try:
                shutil.copyfile(item, copy)
            except PermissionError:
                if os.name != "nt":
                    raise
                env = dict(os.environ, TREND_SAM_SOURCE=str(item), TREND_SAM_COPY=str(copy))
                try:
                    subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                                    "$ErrorActionPreference='Stop';"
                                    "$source=[IO.File]::Open($env:TREND_SAM_SOURCE,'Open','Read','ReadWrite,Delete');"
                                    "try {$dest=[IO.File]::Create($env:TREND_SAM_COPY);"
                                    "try {$source.CopyTo($dest)} finally {$dest.Dispose()}} finally {$source.Dispose()}"],
                                   env=env, check=True, capture_output=True)
                except subprocess.CalledProcessError as error:
                    raise PermissionError(f"Cannot read SAM input: {item}") from error
            after = item.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or copy.stat().st_size != after.st_size:
                raise OSError(f"SAM input changed while being staged: {item}")
            os.utime(copy, ns=(before.st_atime_ns, before.st_mtime_ns))
            evidence[name].append({"file": item.name, "sha256": hashlib.sha256(copy.read_bytes()).hexdigest()})
    return evidence


def stage_sam_years(root, evidence, reviewed, parse_period):
    """Attach year evidence to staged files while preserving sampling precision."""
    for site, files in evidence.items():
        for entry in files:
            path = root / site / entry["file"]
            if path.suffix.lower() != ".xlsx":
                continue
            period = parse_period(path)
            if not period or period[0] is not None:
                continue
            _, month, day = period
            year = reviewed.get(entry["sha256"])
            provenance = "reviewed_history"
            generated = re.search(r"_(20\d{6})_\d{6}(?:_\d+)?$", path.stem)
            if year is None and generated:
                stamp = generated[1]
                issued = date(int(stamp[:4]), int(stamp[4:6]), int(stamp[6:]))
                year = issued.year - ((month, day or 1) > (issued.month, issued.day))
                provenance = "filename_generation_year"
            if year is None:
                continue
            sidecar = path.with_suffix(".run.json")
            metadata = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {}
            fields = metadata.setdefault("period", {})
            fields.update(year=year, month=month, year_source=provenance)
            if day:
                fields["sample_date"] = date(year, month, day).isoformat()
            sidecar.write_text(json.dumps(metadata, ensure_ascii=False), encoding="utf-8")


class ReportLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in {"script", "img", "link", "a", "option"}:
            attr = {"script": "src", "img": "src", "option": "value"}.get(tag, "href")
            url = values.get(attr)
            if url and not url.startswith("#") and (tag != "option" or url.startswith("../")):
                self.links.append((tag, url))


def delivery_archive(report, archive):
    files = {path.relative_to(report).as_posix(): path for path in report.rglob("*") if path.is_file()}
    if "index.html" not in files:
        raise ValueError("Missing report entry point")
    for name, path in files.items():
        if path.suffix == ".html":
            parser = ReportLinks()
            parser.feed(path.read_text(encoding="utf-8"))
            for tag, url in parser.links:
                address = urlsplit(url)
                if address.scheme == "data" and tag == "img":
                    continue
                if address.scheme or address.netloc:
                    if tag == "a" and address.scheme in {"http", "https"}:
                        continue
                    raise ValueError(f"External runtime resource: {name}: {url}")
                destination = (path.parent / unquote(address.path)).resolve()
                if not destination.is_relative_to(report.resolve()) or not destination.is_file():
                    raise ValueError(f"Broken report link: {name}: {url}")
        if path.suffix == ".xlsx":
            with ZipFile(path) as book:
                if "xl/workbook.xml" not in book.namelist() or book.testzip() is not None:
                    raise ValueError(f"Invalid workbook: {name}")
    temporary = archive.with_suffix(".zip.tmp")
    try:
        with ZipFile(temporary, "x", compression=ZIP_DEFLATED, compresslevel=6) as package:
            for name, source in sorted(files.items()):
                package.write(source, name)
        with ZipFile(temporary) as package:
            if set(package.namelist()) != set(files) or package.testzip() is not None:
                raise ValueError("Invalid report archive")
        os.replace(temporary, archive)
    finally:
        temporary.unlink(missing_ok=True)
    return {"file": archive.name, "bytes": archive.stat().st_size, "entries": len(files)}
