"""Render a live view or atomically publish a complete standalone snapshot."""
import base64
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
DATA = ROOT / "data"


def page(standalone=False, generated=None, worker_active=None):
    catalog = {name: json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))
               for name in ["events", "discovered", "sources", "health", "credits"]}
    catalog["generatedAt"] = generated
    catalog["continuousWorkerActive"] = worker_active
    html = (PUBLIC / "index.html").read_text(encoding="utf-8")
    if standalone:
        catalog["graphics"] = {key: "data:image/jpeg;base64," + base64.b64encode(
            (PUBLIC / "img" / (key + ".jpg")).read_bytes()).decode("ascii") for key in ["hack", "expo", "study"]}
        html = html.replace('<link rel="stylesheet" href="style.css">', "<style>" + (PUBLIC / "style.css").read_text() + "</style>")
        for name in ["model", "app", "globe"]:
            html = html.replace('<script src="' + name + '.js"></script>', "<script>" + (PUBLIC / (name + ".js")).read_text() + "</script>")
    return html.replace("__ATLAS_DATA__", json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))


def export(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    html = page(True, stamp)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(html)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            os.unlink(tmp.name)
            raise
    try:
        os.chmod(tmp.name, 0o644)
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)
