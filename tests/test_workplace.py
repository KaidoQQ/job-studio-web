import unittest

from job_studio import workplace
from job_studio.filter_review import DEFAULT


class WorkplaceTests(unittest.TestCase):
    def test_scoped_badges_and_legacy_locations(self):
        args = ("https://justjoin.it/job-offer/x", "Analyst", "Requirements:\n- SQL",
                '{"address":{"addressLocality":"Warszawa","addressCountry":"PL"}}')
        place = workplace.extract(*args, page="Other\nHybrid\nJob description\nRemote")
        self.assertEqual((place["location"], place["work_mode"]), ("Warszawa, PL", "hybrid"))
        self.assertEqual(workplace.extract(*args)["work_mode"], "")
        self.assertEqual(workplace.extract(*args, structured_mode="TELECOMMUTE")["work_mode"], "remote")

    def test_old_ats_cards_drop_whitespace_and_navigation(self):
        place = workplace.extract("https://careers.n-ix.com/jobs/x", "Engineer",
                                  "Search Jobs\n" + "\n \t" * 100 + "Engineer\nUkraine\nWork type:\nOffice/Remote\nDuties\nEasy apply\nCookies",
                                  "See posting")
        self.assertEqual(place["description"], "Engineer\nUkraine\nWork type:\nOffice/Remote\nDuties")
        self.assertEqual(place["work_mode"], "office_remote")
        self.assertEqual(place["location"], "Ukraine")
        data = workplace.extract("https://example.peopleforce.io/careers/x", "Analyst",
                                 "Jobs\nAnalyst\n\n- Hybrid work in Warsaw\nApply now\nShare", "")
        self.assertEqual(data, dict(work_mode="hybrid", location="Warsaw", description="- Hybrid work in Warsaw"))

    def test_city_priorities_and_unknowns(self):
        cfg = {**DEFAULT, "office_cities": "Краков, Kraków", "hybrid_cities": "Kraków, Warsaw", "unknown": False}
        for city, mode, expected in [("Krakow, PL","office",0), ("Warszawa","office",None),
                                     ("Warszawa","hybrid",2), ("Gdańsk","hybrid",None),
                                     ("Warsaw","remote",1), ("Warsaw","",None)]:
            self.assertEqual(workplace.priority({"location":city, "work_mode":mode}, cfg), expected)
