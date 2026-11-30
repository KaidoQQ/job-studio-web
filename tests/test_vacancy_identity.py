import sqlite3
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from job_studio import applications, core
from benchmarks.fixtures import feed


class VacancyIdentityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(core, "DATA", Path(tmp.name)))
        self.job = dict(title="Python", company="Fixture", url="https://fixture.traffit.com/public/job?id=1",
                        description="Test", location="Remote", source="Fixture")

    def test_requisitions_and_aliases_preserve_history(self):
        original = dict(self.job, external_id="A")
        self.assertTrue(core.put(original))
        with core.connect() as db:
            key = core.job_at_url(db, original["url"])["id"]
            db.execute("UPDATE jobs SET draft='Edited' WHERE id=?", (key,))
        applications.create_attempt(key)
        applications.record(key, "submitted", "Fixture receipt")
        alternate = original["url"].replace("id=1", "id=2")
        self.assertFalse(core.put(dict(original, url=alternate)))
        self.assertFalse(core.put(dict(original, url=alternate + "&utm_campaign=test")))
        with core.connect() as db:
            for url in (original["url"], alternate):
                row = core.job_at_url(db, url)
                self.assertEqual((row["id"], row["draft"], row["status"]), (key, "Edited", "applied"))
        self.assertTrue(core.put(dict(original, external_id="B")))
        with core.connect() as db:
            row = core.job_at_url(db, original["url"])
            self.assertNotEqual(row["id"], key)
            self.assertEqual(row["status"], "new")
            self.assertEqual(db.execute("SELECT state FROM applications WHERE job_id=?", (key,)).fetchone()[0], "submitted")

    def test_query_identifiers_and_m0(self):
        self.assertTrue(core.put(self.job))
        self.assertTrue(core.put(dict(self.job, url=self.job["url"].replace("id=1", "id=2"))))
        self.assertEqual(sum(core.put(j) for j in feed()), 100)

    def test_upgrade_legacy_database(self):
        with closing(sqlite3.connect(core.DATA / "jobs.sqlite3")) as db, db:
            db.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, title TEXT, url TEXT UNIQUE, draft TEXT, status TEXT)")
            db.execute("INSERT INTO jobs VALUES (?,?,?,?,?)", ("old", "Python", self.job["url"], "Kept", "applied"))
            db.execute("CREATE TABLE applications (job_id TEXT PRIMARY KEY, state TEXT)")
            db.execute("INSERT INTO applications VALUES ('old','submitted')")
        self.assertFalse(core.put(dict(self.job, external_id="A")))
        with core.connect() as db:
            row = core.job_at_url(db, self.job["url"])
            self.assertEqual((row["id"], row["draft"], row["status"]), ("old", "Kept", "applied"))
            self.assertEqual(db.execute("SELECT state FROM applications WHERE job_id='old'").fetchone()[0], "submitted")
