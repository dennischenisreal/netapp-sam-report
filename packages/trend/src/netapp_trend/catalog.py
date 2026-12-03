from datetime import datetime
import hashlib
import json
from pathlib import Path
import re


def sha256(payload):
    return hashlib.sha256(payload).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_path(base, value):
    path = Path(value)
    return (base / path).resolve() if not path.is_absolute() else path.resolve()


def load_catalog(path):
    path = Path(path).resolve()
    catalog = read_json(path)
    if catalog.get("catalog_version") != "1.0":
        raise ValueError("Unsupported catalog_version")
    view = catalog.get("view", "monthly")
    if view not in {"monthly", "batch"}:
        raise ValueError("Catalog view must be monthly or batch")
    entries = catalog.get("entries", [])
    identifiers = [entry["entry_id"] for entry in entries]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Duplicate entry_id")
    selected = catalog.get("selected_entries", [])
    if not selected or len(selected) != len(set(selected)) or not set(selected).issubset(identifiers):
        raise ValueError("Select explicit, unique catalog entries")
    checked = []
    identities = set()
    hashes = set()
    periods = set()
    for original in entries:
        entry = dict(original)
        for field in ("entry_id", "site", "period", "batch_id", "path", "expected_sha256"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                raise ValueError(f"Missing catalog field: {field}")
        if not re.fullmatch(r"\d{6}", entry["period"]):
            raise ValueError("period must be YYYYMM")
        datetime.strptime(entry["period"], "%Y%m")
        months = entry.get("sampling_months", [entry["period"]])
        if (not isinstance(months, list) or not months or
                any(not isinstance(month, str) or not re.fullmatch(r"\d{6}", month) for month in months) or
                len(set(months)) != len(months) or max(months) != entry["period"]):
            raise ValueError("sampling_months must be unique YYYYMM values ending in the registration month")
        for month in months:
            datetime.strptime(month, "%Y%m")
        if view != "batch" and months != [entry["period"]]:
            raise ValueError("Cross-month source windows require explicit batch view")
        if type(entry.get("revision")) is not int or entry["revision"] < 1:
            raise ValueError("revision must be a positive integer")
        if not re.fullmatch(r"[0-9a-f]{64}", entry["expected_sha256"]):
            raise ValueError("expected_sha256 must be a lowercase SHA-256")
        identity = (entry["site"], entry["period"], entry["batch_id"], entry["revision"])
        if identity in identities:
            raise ValueError("Duplicate site/period/batch/revision")
        identities.add(identity)
        entry["resolved_path"] = str(resolve_path(path.parent, entry["path"]))
        if entry["entry_id"] not in selected:
            continue
        period_key = identity[:3] if view == "batch" else identity[:2]
        if period_key in periods:
            raise ValueError("Ambiguous catalog selection: select one revision per batch or one batch per month")
        periods.add(period_key)
        if entry["expected_sha256"] in hashes:
            raise ValueError("Same source selected twice; not an independent observation")
        hashes.add(entry["expected_sha256"])
        checked.append(entry)
    return checked


def verified_payload(entry):
    payload = Path(entry["resolved_path"]).read_bytes()
    if sha256(payload) != entry["expected_sha256"]:
        raise ValueError(f"Source SHA mismatch: {entry['entry_id']}")
    return payload


def verify_baseline(root):
    root = Path(root).resolve()
    payload = (root / "manifest.json").read_bytes()
    if sha256(payload) != (root / "manifest.sha256").read_text(encoding="ascii").strip():
        raise ValueError("Baseline manifest checksum mismatch")
    manifest = json.loads(payload)
    for artifact in manifest["artifacts"]:
        path = resolve_path(root, artifact["path"])
        if not path.is_relative_to(root):
            raise ValueError("Baseline artifact outside root")
        content = path.read_bytes()
        if sha256(content) != artifact["sha256"] or len(content) != artifact["size_bytes"]:
            raise ValueError(f"Baseline artifact mismatch: {artifact['path']}")
    return manifest


def load_identity_map(path):
    if path is None:
        return {}
    document = read_json(path)
    if document.get("mapping_version") != "1.0":
        raise ValueError("Unsupported identity mapping version")
    result = {}
    for item in document.get("entries", []):
        key = (item["site"], item["table"], item["source_id"])
        if key in result or not item.get("target_id") or not item.get("evidence") or not item.get("confirmed_by"):
            raise ValueError("Mapping requires unique source, target, evidence and confirmation")
        result[key] = item
    return result
