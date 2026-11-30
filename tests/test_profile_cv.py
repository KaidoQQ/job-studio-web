import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document

from job_studio import core, filter_review, mcp_server, resume


class ProfileCVTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(core, "DATA", Path(tmp.name)))
        cfg = filter_review.state()["config"]
        self.cfg = {**cfg, "profile":"Test candidate uses Python", "prescore_roles":"Python developer",
                    "office_cities":"Kraków", "unknown":False}
        filter_review.save_profile(1, self.cfg)
        for city in ["Kraków", "Warszawa"]:
            core.put(dict(title="Developer", company=city, url="https://justjoin.it/job-offer/"+str(len(city)),
                          description="Requirements:\n- Python\n- SQL", source="Local", location=city, work_mode="office"))
        self.jobs = filter_review.search(1)["jobs"]
        self.key = self.jobs[0]["id"]

    def test_search_draft_and_score(self):
        self.assertEqual([j["location"] for j in self.jobs], ["Kraków"])
        self.assertNotIn("description", self.jobs[0])
        with patch.object(core,"generate",return_value="fixture letter") as generate, \
                patch("threading.Event.wait"):
            core.Runner().draft_new({**core.DEFAULT,"profile":self.cfg["profile"]}, search_profile=self.cfg)
            generate.assert_called_once()
            self.assertEqual(generate.call_args.args[0]["id"], self.key)
        guide = resume.guidance(1,self.key)
        self.assertEqual(guide["mode"],"advisory")
        self.assertIn("SQL", guide["vacancy_excerpt"])

    def test_documents_are_isolated_and_exported_from_saved_revision(self):
        self.assertEqual(resume.read(1)["source"],"profile")
        resume.save(1,"","Candidate\nEXPERIENCE\n- Built APIs in Python",0)
        self.assertEqual(resume.read(1,self.key)["source"],"base")
        with patch.object(core,"complete_prompt",return_value="Edited draft"):
            preview = resume.preview(1,self.key,"Built APIs in Python")
        self.assertEqual(preview["text"],"Edited draft")
        self.assertEqual(resume.read(1,self.key)["revision"],0)
        resume.save(1,self.key,"Tailored candidate\n- Built APIs in Python",0)
        with self.assertRaises(ValueError):
            resume.save(1,self.key,"Stale",0)
        self.assertIn("EXPERIENCE",resume.read(1)["text"])
        out=resume.export(1,self.key)
        self.assertEqual(Document(out["path"]).paragraphs[0].text,"Tailored candidate")
        other=filter_review.save_profile(1,{"name":"Other"},create=True)["owner"]
        self.assertEqual(resume.read(other,self.key)["text"],"")
        with self.assertRaises(ValueError):
            resume.export(other)
        with self.assertRaises(ValueError):
            resume.read(1,"missing")

    def test_mcp_scope(self):
        with patch.object(mcp_server,"request",return_value={}) as req:
            mcp_server.search_vacancies(owner=3,refresh=True)
            req.assert_called_with("/api/run", {"owner":3,"drafts":False})
            mcp_server.save_cv("Example",1,owner=3,job_id=self.key)
            req.assert_called_with("/api/cv/save",{"owner":3,"job_id":self.key,"revision":1,"text":"Example"})
