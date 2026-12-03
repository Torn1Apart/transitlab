import json
import math
import unittest
from pathlib import Path

from lab.science import (
    MAX_PERIOD, MIN_PERIOD, PERIOD_TOLERANCE, SEED, _scan, analyze, fit_classifier,
    metrics, probability, simulate,
)


class PhotometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(__file__).resolve().parents[1] / "data" / "catalog.json"
        cls.catalog = json.loads(path.read_text(encoding="utf-8"))

    def test_shifted_trapezoid_recovers_period_epoch_and_fractional_depth(self):
        period, epoch = 2.35, 100.27
        points = []
        for i in range(510):
            if 125 <= i <= 143:
                continue
            time = 100 + 0.046 * i
            distance = abs(((time - epoch + period / 2) % period) - period / 2)
            drop = 0.014 * min(1, max(0, (0.09 - distance) / 0.02))
            flux = 12 * (1 + 0.001 * math.sin(i / 90) - drop)
            points.append((time, flux))
        estimate = analyze(list(reversed(points)), 1.6, 3.0)
        self.assertLess(abs(estimate["period_days"] - period), 0.025)
        fitted_phase = ((estimate["epoch_days"] - epoch + period / 2) % period) - period / 2
        self.assertLess(abs(fitted_phase), 0.08)
        self.assertGreater(estimate["depth"], 0.009)
        self.assertLess(estimate["depth"], 0.017)
        self.assertLess(estimate["duration_days"], 0.25)
        self.assertEqual(estimate["spectrum"], sorted(estimate["spectrum"]))

    def test_bad_observations_and_invalid_search_ranges(self):
        times = [[i * 0.046, 1.0] for i in range(70)]
        for points in (times[:59], times + [times[0]], times + [[100, 0]],
                       times + [[100, float("nan")]], times + [[float("inf"), 1]]):
            with self.subTest(last=points[-1]), self.assertRaises(ValueError):
                analyze(points)
        with self.assertRaises(ValueError):
            analyze(times, 3.0, 1.0)
        flat = analyze(times)
        self.assertEqual(flat["depth"], 0)
        self.assertTrue(all(score == 0 for _, score in flat["spectrum"]))

    def test_trained_model_predicts_from_features(self):
        rows = [[-2.0, 3], [-1.0, 3], [1.0, 3], [2.0, 3]]
        model = fit_classifier(rows, [0, 0, 1, 1])
        self.assertEqual(model["means"], [0.0, 3.0])
        self.assertEqual(model["scales"][1], 1)
        self.assertLess(probability(model, [-1.5, 3]), 0.2)
        self.assertGreater(probability(model, [1.5, 3]), 0.8)

    def test_catalog_scores_reproduce_from_observations(self):
        meta = self.catalog["meta"]
        record = next(star for star in self.catalog["stars"] if star["truth"] == "transit")
        star_id = int(record["id"].split("-")[1])
        points, period = simulate(SEED * 1_000_000 + star_id, record["truth"])
        self.assertEqual(points, record["points"])
        self.assertEqual(round(period, 8), record["true_period_days"])
        estimate, features = _scan(points, MIN_PERIOD, MAX_PERIOD)
        for key in ("period_days", "epoch_days", "duration_days", "depth", "spectrum"):
            self.assertEqual(estimate[key], record[key])
        self.assertEqual(round(probability(meta["classifier"], features), 7), record["probability"])

    def test_holdout_metrics_use_every_test_star_and_no_harmonic_credit(self):
        stars, meta = self.catalog["stars"], self.catalog["meta"]
        self.assertEqual(len(stars), meta["test_count"])
        self.assertEqual(len(set(star["id"] for star in stars)), len(stars))
        labels = [star["truth"] == "transit" for star in stars]
        computed = metrics(labels, [s["probability"] for s in stars], meta["threshold"])
        for key, value in computed.items():
            self.assertEqual(value, meta[key])
        true_transits = [s for s in stars if s["truth"] == "transit"]
        recovered = sum(abs(s["period_days"] / s["true_period_days"] - 1) <= PERIOD_TOLERANCE
                        for s in true_transits)
        self.assertEqual(meta["period_recovery"], recovered / len(true_transits))
        self.assertEqual(meta["period_recovered_count"], recovered)
        self.assertTrue(all(s["true_period_days"] is None for s in stars if s["truth"] != "transit"))


if __name__ == "__main__":
    unittest.main()
