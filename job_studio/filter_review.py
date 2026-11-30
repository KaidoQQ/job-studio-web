"""One persistent blind cohort. Only answered jobs expose their frozen prediction."""

import json
import threading

from . import core, prescore
from .read_api import table_exists

START_LOCK = threading.Lock()
CHOICES = ("want", "skip", "unsure")


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS filter_review (
        position INTEGER PRIMARY KEY, job_id TEXT UNIQUE NOT NULL, job TEXT NOT NULL,
        score REAL NOT NULL, deferred INTEGER NOT NULL, reason TEXT NOT NULL,
        choice TEXT CHECK(choice IN ('want','skip','unsure')))""")


def state():
    with core.connect() as db:
        _schema(db)
        rows = db.execute("SELECT * FROM filter_review ORDER BY position").fetchall()
    current = None
    answered = []
    for row in rows:
        if row["choice"] is None:
            if current is None:
                current = json.loads(row["job"])
            continue
        job = json.loads(row["job"])
        answered.append({"id": row["job_id"], "title": job["title"], "company": job["company"],
                         "url": job["url"], "choice": row["choice"], "score": row["score"],
                         "deferred": bool(row["deferred"]), "reason": row["reason"]})
    return {"total": len(rows), "current": current, "answered": answered,
            "potential_savings": sum(r["deferred"] for r in answered),
            "missed": sum(r["choice"] == "want" and r["deferred"] for r in answered)}


def start():
    with START_LOCK:
        existing = state()
        if existing["total"]:
            return existing
        with core.connect() as db:
            untouched = ("AND NOT EXISTS (SELECT 1 FROM applications a WHERE a.job_id=jobs.id)"
                         if table_exists(db, "applications") else "")
            date = "julianday(COALESCE(NULLIF(published_at,''),created))"
            jobs = db.execute(f"""SELECT id,title,company,url,location,description,published_at,created
                FROM jobs WHERE status IN ('new','draft')
                AND (COALESCE(expires_at,'')='' OR julianday(expires_at)>julianday('now'))
                AND {date} BETWEEN julianday('now','-14 days') AND julianday('now')
                {untouched} ORDER BY {date} DESC, id LIMIT 30""").fetchall()
        if not jobs:
            raise ValueError("Нет свежих вакансий для проверки. Запустите сбор без писем в настройках.")
        inputs, notes = prescore.scoring_inputs(core.settings(), enable_gate=True)
        if notes:
            raise ValueError("Для сравнения проверьте целевые должности, опыт и доступность CV в настройках.")
        items = []
        for job in map(dict, jobs):
            result = prescore.score_job(job, inputs)
            reason = prescore.scored_deferral(job, result)
            evidence = reason or result["signals"]["requirements"]["evidence"]
            items.append((job["id"], json.dumps(job, ensure_ascii=False), result["score"],
                          bool(reason), evidence))
        with core.connect() as db:
            db.executemany("INSERT INTO filter_review(job_id,job,score,deferred,reason) VALUES(?,?,?,?,?)", items)
        return state()


def label(job_id, choice):
    if not isinstance(job_id, str) or choice not in CHOICES:
        raise ValueError("Некорректный ответ для проверки.")
    with core.connect() as db:
        _schema(db)
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT choice FROM filter_review WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Вакансия отсутствует в подборке.")
        if row["choice"] != choice:
            changed = db.execute("""UPDATE filter_review SET choice=? WHERE job_id=? AND position=(
                SELECT min(position) FROM filter_review WHERE choice IS NULL)""", (choice, job_id))
            if not changed.rowcount:
                raise ValueError("Карточка уже изменилась. Обновите вкладку проверки.")
    return state()
