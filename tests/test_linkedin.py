import json
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from bs4 import BeautifulSoup
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import MagicMock, patch

from job_studio import applications, core, linkedin, mcp_server, server


URL = "https://pl.linkedin.com/comm/jobs/view/python-developer-123/?trackingId=one"
SEARCH = "https://pl.linkedin.com/jobs/search/?keywords=Python&location=Poland&f_E=1%2C2&currentJobId=123"
def search_page():
    cards = []
    for job_id, date in ((123, "2026-12-01"), (456, "2026-12-02"), (456, "2026-12-02")):
        cards.append(f'''<li><div class="base-search-card"><a class="base-card__full-link"
            href="https://pl.linkedin.com/jobs/view/python-{job_id}/?trk=abc"></a>
            <h3 class="base-search-card__title">Python Developer</h3>
            <h4 class="base-search-card__subtitle">Example</h4>
            <span class="job-search-card__location">Kraków (Hybrid)</span>
            <time datetime="{date}"></time></div></li>''')
    return BeautifulSoup('<ul class="jobs-search__results-list">' + "".join(cards) + '</ul>', 'html.parser')


class LinkedInTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.data = Path(directory.name)
        for module in (core, mcp_server):
            self.enterContext(patch.object(module, "DATA", self.data))

    def test_scoped_urls(self):
        expected = "https://www.linkedin.com/jobs/view/123"
        self.assertEqual(core.canonical(URL), expected)
        self.assertEqual(linkedin.job_url("https://www.linkedin.com/jobs/search/?currentJobId=123"), expected)
        for bad in ("https://linkedin.com.example.org/jobs/view/123", "https://example.org@linkedin.com/jobs/view/123",
                    "https://linkedin.com/in/person", "https://linkedin.com/jobs/search/", "http://linkedin.com/jobs/view/123"):
            with self.assertRaises(ValueError):
                core.validate_url(bad)

    def test_search_reads_public_cards_newest_first(self):
        with patch.object(linkedin, "_page", return_value=search_page()) as fetch:
            jobs = linkedin.search(SEARCH)
        self.assertIn("f_E=1%2C2", fetch.call_args.args[0])
        self.assertIn("sortBy=DD", fetch.call_args.args[0])
        self.assertNotIn("currentJobId", fetch.call_args.args[0])
        self.assertEqual([j["url"].split("/")[-1] for j in jobs], ["456", "123"])
        self.assertEqual((jobs[0]["location"], jobs[0]["work_mode"]), ("Kraków", "hybrid"))

    def test_blocked_search_is_not_empty_success(self):
        with patch.object(linkedin, "_page", return_value=BeautifulSoup("<h1>Sign in</h1>", "html.parser")):
            with self.assertRaisesRegex(ValueError, "LinkedIn"):
                linkedin.search(SEARCH)
        with patch.object(linkedin, "build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError(SEARCH, 429, "Rate limited", {}, None)
            with self.assertRaisesRegex(ValueError, "429"):
                linkedin.search(SEARCH)
            opener.return_value.open.assert_called_once()
        with patch.object(linkedin, "_page", return_value=BeautifulSoup('<div class="no-results"></div>', "html.parser")):
            self.assertEqual(linkedin.search(SEARCH), [])

    def test_detail_and_letter_enrichment(self):
        job = linkedin.card(URL, "Python Developer")
        core.put(job)
        page = BeautifulSoup('<h1>Python Developer</h1><a class="topcard__org-name-link">Example</a>'
                             '<div class="show-more-less-html__markup"><p>Design APIs</p></div>', "html.parser")
        with patch.object(linkedin, "_page", return_value=page) as fetch, patch.object(core, "complete_prompt", return_value="draft") as provider:
            self.assertEqual(core.generate(job, {"profile": "Fixture"}), "draft")
            fetch.assert_called_once_with(core.canonical(URL))
            self.assertIn("Design APIs", provider.call_args.args[0])
        with core.connect() as db:
            self.assertEqual(core.job_at_url(db, URL)["description"], "Design APIs")

    def test_import_mcp_to_http_and_repeat(self):
        http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(http.server_close)
        self.addCleanup(http.shutdown)
        (self.data / "endpoint.json").write_text(json.dumps({
            "url": f"http://127.0.0.1:{http.server_port}", "token": server.TOKEN}))
        self.enterContext(patch.object(linkedin, "_page", return_value=search_page()))
        result = mcp_server.collect_linkedin_jobs(SEARCH)
        self.assertEqual((result["added"], result["existing"]), (2, 0))
        with core.connect() as db:
            db.execute("UPDATE jobs SET status='applied',draft='saved' WHERE id=?", (result["job_ids"][0],))
        repeat = mcp_server.collect_linkedin_jobs(SEARCH)
        self.assertEqual(repeat, dict(found=2, added=0, existing=2, job_ids=result["job_ids"]))
        self.assertEqual(mcp_server.list_vacancies("LinkedIn")["total"], 2)
        with core.connect() as db:
            job = db.execute("SELECT * FROM jobs WHERE id=?", (result["job_ids"][0],)).fetchone()
            self.assertEqual((job["status"], job["draft"]), ("applied", "saved"))

    def test_collection_applies_filters_and_reaches_unseen_jobs(self):
        cfg = {**core.DEFAULT, "keywords":"python", "limit":1, "linkedin_search_url":SEARCH, "sources":[]}
        runner = core.Runner()
        with patch.object(core, "settings", return_value=cfg), patch.object(linkedin, "_page", return_value=search_page()):
            for _ in range(2):
                runner.lock.acquire()
                runner.run(False)
        with core.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 2)

    def test_linkedin_worker_waits_for_explicit_completion(self):
        import sys
        import types
        core.put(linkedin.card(URL, "Python Developer"))
        with core.connect() as db:
            job_id = core.job_at_url(db, URL)["id"]
            db.execute("UPDATE jobs SET draft=? WHERE id=?", ("Fixture", job_id))
        job = applications.create_attempt(job_id)
        tab = MagicMock(url=job["url"])
        class Driver:
            def __init__(self, **options):
                self.page = tab
            def _setup_driver(self):
                pass
            def close_driver(self):
                pass
        module = types.ModuleType("job_studio.browser.session")
        module.BaseParserPW = Driver
        runner = applications.ApplicationRunner()
        runner.lock.acquire()
        runner.state.update(job_id=job_id, url=job["url"], running=True)
        with patch.dict(sys.modules, {"job_studio.browser.session":module}), patch.object(runner, "pause", side_effect=applications.ManualCompletion) as pause, patch.object(applications, "bot_for") as bot:
            runner.run(job)
        pause.assert_called_once()
        bot.assert_not_called()
        with core.connect() as db:
            self.assertEqual(core.job_at_url(db, URL)["status"], "applied")
