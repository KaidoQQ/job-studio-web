import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from job_studio import core
from job_studio.parse_plus import ParsePlus


class DeadlineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(patch.object(core, "DATA", Path(folder.name)))

    def test_exact_utc_boundary(self):
        with core.connect() as db:
            for expires, expected in [
                ("2027-01-01T00:59:00+01:00", False),
                ("2026-12-31 23:59:59", False),
                ("2027-01-01T00:00:00Z", False),
                ("2026-12-31T19:00:01-05:00", True),
                ("", True), (None, True),
            ]:
                with self.subTest(expires=expires):
                    # Substitute the reference clock, using the production predicate.
                    predicate = core.OPEN_DEADLINE.replace("'now'", ":clock")
                    actual = db.execute(f"SELECT {predicate} FROM (SELECT :expiry AS expires_at)",
                                        {"clock": "2027-01-01T00:00:00Z", "expiry": expires}).fetchone()[0]
                    self.assertEqual(bool(actual), expected)

    def test_expired_minute_is_excluded_before_provider_or_apply(self):
        url = "https://justjoin.it/job-offer/deadline"
        core.put(dict(title="Engineer", url=url, source="Fixture", company="Fixture",
                      description="Test", location="Remote",
                      expires_at=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat()))
        apply = Mock()
        parse = ParsePlus(apply)
        with patch.object(core, "generate") as generate:
            core.Runner().draft_new(core.DEFAULT)
            parse.lock.acquire()
            parse.run(url, "", True)
            generate.assert_not_called()
            apply.start.assert_not_called()
            self.assertIn("истёк", parse.state["message"])
