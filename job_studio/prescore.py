"""On-demand Career-Ops advisory. Only the local subprocess sees the profile."""

import json
import subprocess
from pathlib import Path

from . import core
from .applications import applicant

SCRIPT = core.ROOT / "integrations" / "career-ops" / "score.mjs"


def score_vacancy(job_id):
    with core.connect() as db:
        job = db.execute(
            "SELECT title, company, description FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
    if job is None:
        raise ValueError("Vacancy not found")

    cfg = core.settings()
    roles = [role.strip() for role in cfg["prescore_roles"].split(",") if role.strip()]
    profile = {"target_roles": {"primary": roles}}
    if cfg["prescore_annual_pln"]:
        profile["compensation"] = {"minimum": cfg["prescore_annual_pln"], "currency": "PLN"}

    cv_text = cfg["profile"][:16000]
    cv_path = applicant().get("cv_path")
    notes = []
    if cv_path:
        try:
            from pypdf import PdfReader

            if Path(cv_path).suffix.lower() != ".pdf":
                raise ValueError("Unsupported CV type")
            with open(cv_path, "rb") as stream:
                pdf = PdfReader(stream)
                extracted = "\n".join(page.extract_text() or "" for page in pdf.pages[:10])
            if extracted.strip():
                cv_text += "\n" + extracted[:16000]
            else:
                notes.append("cv_unreadable")
        except Exception:
            notes.append("cv_unreadable")
    if not cv_text.strip():
        notes.append("missing_experience")
    if not roles:
        notes.append("missing_target_roles")
    payload = {
        "title": job["title"],
        "company": job["company"],
        "jdText": (job["description"] or "")[:24000],
        "cvText": cv_text,
        "profile": profile,
    }
    try:
        process = subprocess.run(
            ["node", str(SCRIPT)], input=json.dumps(payload), capture_output=True,
            encoding="utf-8", timeout=5, check=True,
        )
    except FileNotFoundError:
        raise ValueError("Для оценки Career-Ops установите Node.js 24 LTS.") from None
    except (subprocess.SubprocessError, OSError):
        raise ValueError("Не удалось выполнить локальную оценку Career-Ops.") from None
    return {"job_id": job_id, "mode": "advisory", **json.loads(process.stdout), "notes": notes}
