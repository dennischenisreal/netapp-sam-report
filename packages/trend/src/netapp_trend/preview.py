from datetime import datetime, timezone
import html
import json
import os
from pathlib import Path
import re
import subprocess
import traceback

from . import __version__
from .catalog import read_json, sha256
from .comparison_io import load_accepted_run, save_json
from .preview_model import build_model, excel_tables


def accepted_comparison(root, evidence):
    root = Path(root).resolve()
    if (root / "failure.json").exists():
        raise ValueError("Failed comparison is not accepted")
    manifest = read_json(root / "run.json")
    if manifest.get("status") != "accepted_with_documented_limitations":
        raise ValueError("Comparison status is not accepted")
    if len(manifest["input_runs"]) != 1 or manifest["input_runs"][0] != evidence:
        raise ValueError("Preview comparison must reference exactly this preparation run")
    if not {"comparison.json", "rankings.json"}.issubset(manifest["outputs"]):
        raise ValueError("Missing comparison evidence")
    for relative, digest in manifest["outputs"].items():
        path = (root / relative).resolve()
        if not path.is_relative_to(root) or sha256(path.read_bytes()) != digest:
            raise ValueError("Comparison hash mismatch")
    return read_json(root / "comparison.json"), read_json(root / "rankings.json"), {
        "path": str(root), "run_manifest_sha256": sha256((root / "run.json").read_bytes()),
        "outputs": manifest["outputs"],
    }


def html_document(model, css, javascript, title, *, compressed=False):
    serialized = json.dumps(model, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    serialized = serialized.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
    mode = "application/json"
    if compressed:
        from base64 import b64encode
        from gzip import compress

        mode = "application/octet-stream"
        serialized = b64encode(compress(serialized.encode("utf-8"), compresslevel=6, mtime=0)).decode("ascii")
        javascript = """(async () => {
          await new Promise(resolve => requestAnimationFrame(() => setTimeout(resolve, 0)));
          const payload = document.querySelector("#report-data");
          const bytes = Uint8Array.from(atob(payload.textContent), character => character.charCodeAt(0));
          const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
          const loadedCustomerModel = JSON.parse(await new Response(stream).text());
          payload.remove();
        """ + javascript + """
        })().catch(error => {
          console.error(error);
          const status = document.querySelector("#pa-loading");
          if (status) status.textContent = "无法加载性能数据。请使用支持 gzip 解压的现代浏览器，或查看本站 Excel。";
        });
        """
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
        "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
        'connect-src \'none\'; base-uri \'none\'; form-action \'none\'">'
        f"<title>{html.escape(title)}</title><style>{css}</style></head><body>"
        '<div id="app"></div><noscript>请启用JavaScript，或查看同目录Excel明细。</noscript>'
        f'<script id="report-data" type="{mode}">{serialized}</script><script>{javascript}</script></body></html>'
    )


def preview(input_run, comparison_run, run_id, node=None, artifact_runtime=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", run_id):
        raise ValueError("Unsafe run_id")
    project = Path(__file__).resolve().parents[2]
    output = project / ".local" / "previews" / run_id
    output.mkdir(parents=True, exist_ok=False)
    try:
        records, evidence = load_accepted_run(input_run)
        comparison, rankings, comparison_evidence = accepted_comparison(comparison_run, evidence)
        model = build_model(records, comparison, rankings)
        model["site_links"] = [{"site": site["site"], "slug": site["slug"]} for site in model["sites"]]
        for site in model["sites"]:
            site["tables"] = excel_tables(model, site)
        model_path = output / "report_model.json"
        save_json(model_path, model)
        css = (project / "assets/preview.css").read_text(encoding="utf-8")
        javascript = (project / "assets/preview.js").read_text(encoding="utf-8")
        index_model = {**model, "page": "index", "sites": [
            {key: value for key, value in site.items() if key not in {"records", "tables"}} for site in model["sites"]
        ]}
        (output / "index.html").write_text(html_document(index_model, css, javascript, "Performance Trend · 首月基线"), encoding="utf-8")
        for site in model["sites"]:
            site_model = {**model, "page": "site", "sites": [
                {key: value for key, value in site.items() if key != "tables"}
            ]}
            (output / (site["slug"] + ".html")).write_text(
                html_document(site_model, css, javascript, site["site"] + " · 性能基线"), encoding="utf-8")
        node = node or os.environ.get("TREND_NODE")
        runtime = artifact_runtime or os.environ.get("TREND_ARTIFACT_RUNTIME")
        if not node or not runtime or not Path(node).is_file() or not (Path(runtime) / "node_modules").is_dir():
            raise ValueError("Workbook requires bundled Node and artifact runtime; see docs/PREVIEW.md")
        logs = []
        for site in model["sites"]:
            result = subprocess.run([str(node), str(project / "tools/build_preview_workbook.mjs"),
                                     str(model_path), site["slug"], str(output), str(runtime)],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
            logs.append({"site": site["site"], "returncode": result.returncode,
                         "stdout": result.stdout, "stderr": result.stderr})
            save_json(output / "build_log.json", logs)
            if result.returncode:
                raise ValueError("Artifact workbook export/render failed; see build_log.json")
        from .preview_validation import validate_saved_preview
        validation = validate_saved_preview(output, model)
        save_json(output / "validation.json", validation)
        if not validation["passed"]:
            raise ValueError("Saved preview validation failed")
        manifest = {
            "status": "preview_generated_pending_visual_review", "package_version": __version__,
            "created_utc": datetime.now(timezone.utc).isoformat(), "mode": "baseline_only",
            "input_run": evidence, "comparison_run": comparison_evidence,
            "runtime": {"node": str(node), "artifact_runtime": str(runtime)},
            "code_sha256": {str(path.relative_to(project)).replace("\\", "/"): sha256(path.read_bytes())
                           for folder, pattern in (("src/netapp_trend", "*.py"), ("assets", "*"),
                                                   ("tools", "build_preview_workbook.mjs"))
                           for path in sorted((project / folder).glob(pattern)) if path.is_file()},
            "outputs": {str(path.relative_to(output)).replace("\\", "/"): sha256(path.read_bytes())
                        for path in sorted(output.rglob("*")) if path.is_file()},
            "publication": "local_preview_only",
        }
        save_json(output / "run.json", manifest)
        return {"status": manifest["status"], "output": str(output), "sites": len(model["sites"]),
                "checks": validation["checks"], "index": str(output / "index.html")}
    except Exception as error:
        save_json(output / "failure.json", {"status": "failed", "error": str(error), "traceback": traceback.format_exc()})
        raise
