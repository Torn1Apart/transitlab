import json
import threading
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from server import Handler, InputError, ROOT, Workbench, parse_csv


class WorkbenchHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workbench = Workbench(ROOT / "data" / "catalog.json")
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, workbench=workbench))
        cls.worker = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.worker.join()
        cls.server.server_close()

    def post(self, path, payload):
        request = Request(self.url + path, data=json.dumps(payload).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=10) as response:
            return json.load(response)

    def test_real_observation_through_csv_import(self):
        with urlopen(self.url + "/api/sample.csv", timeout=10) as handle:
            raw = handle.read().decode()
        result = self.post("/api/import", {"csv": raw})
        self.assertEqual(len(result["points"]), 1434)
        self.assertIsNone(result["probability"])
        self.assertIsNone(result["truth"])
        self.assertLess(abs(result["period_days"] - 2.204735), 0.025)

    def test_catalog_search_matches_exported_result(self):
        with urlopen(self.url + "/api/catalog", timeout=10) as response:
            catalog = json.load(response)
        star = catalog["stars"][0]
        result = self.post("/api/analyze", {"star_id": star["id"]})
        self.assertEqual(result["period_days"], star["period_days"])
        self.assertEqual(result["spectrum"], star["spectrum"])

    def test_recovery_summary_keeps_denominators(self):
        with urlopen(self.url + "/api/recovery", timeout=10) as response:
            report = json.load(response)
        self.assertNotIn("records", report)
        self.assertEqual([row["matches"] for row in report["summary"]], [0, 11, 23, 24, 24])
        for row in report["summary"]:
            self.assertEqual(row["total"], 24)
            self.assertEqual(row["fraction"], row["matches"] / row["total"])
            self.assertLessEqual(row["wilson95"][0], row["fraction"])
            self.assertGreaterEqual(row["wilson95"][1], row["fraction"])

    def test_bad_input_is_reported_as_json(self):
        for payload in ({"min_period": 4, "max_period": 3}, {"star_id": []}, {"min_period": True}):
            with self.subTest(payload=payload), self.assertRaises(HTTPError) as error:
                self.post("/api/analyze", payload)
            self.assertEqual(error.exception.code, 400)
            with error.exception as response:
                self.assertTrue(json.load(response)["error"])

    def test_csv_sorts_and_normalizes_positive_flux(self):
        raw = "\ufefftime,flux\n" + "\n".join(f"{i},{2 + i}" for i in reversed(range(61)))
        points = parse_csv(raw)
        self.assertEqual(points[30], [30.0, 1.0])
        self.assertEqual(points[0][0], 0.0)
        with self.assertRaises(InputError):
            parse_csv(raw + "\n10,2")
        with self.assertRaises(InputError):
            parse_csv(raw.replace("60,62", "60,nan"))
