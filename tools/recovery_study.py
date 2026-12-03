import argparse
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if __package__ in (None, ""):
    sys.path.insert(0, str(ROOT))

from lab.science import MAX_PERIOD, MIN_PERIOD, PERIOD_TOLERANCE, analyze, simulate


SEED = 917431
DEPTHS = (0.0, 0.002, 0.004, 0.008, 0.016)
PAIRS = 24
DUTY_CYCLE = 0.07


def inject(points, period, epoch, depth):
    injected = []
    for time, flux in points:
        phase = (time - epoch + period / 2) % period - period / 2
        radius = abs(phase) / (period * DUTY_CYCLE / 2)
        overlap = min(1.0, max(0.0, (1 - radius) / 0.22))
        injected.append([time, flux * (1 - depth * overlap)])
    return injected


def wilson_interval(successes, total):
    z = 1.95996398454
    fraction = successes / total
    denom = 1 + z * z / total
    center = (fraction + z * z / (2 * total)) / denom
    delta = z * math.sqrt(fraction * (1 - fraction) / total + z * z / (4 * total**2)) / denom
    return [max(0.0, center - delta), min(1.0, center + delta)]


def run_study(seed=SEED, pairs=PAIRS):
    if not 2 <= pairs <= 500:
        raise ValueError("choose 2 to 500 independent quiet curves")
    rng = random.Random(seed)
    noise_seeds = rng.sample(range(1_000_000, 2_000_000), pairs)
    records = []
    counts = [0] * len(DEPTHS)
    for number, noise_seed in enumerate(noise_seeds, 1):
        quiet, _ = simulate(noise_seed, "quiet")
        period = rng.uniform(1.1, 4.9)
        epoch = rng.uniform(0, period)
        results = []
        for index, depth in enumerate(DEPTHS):
            light_curve = inject(quiet, period, epoch, depth)
            found = analyze(light_curve, MIN_PERIOD, MAX_PERIOD)["period_days"]
            relative_error = abs(found / period - 1)
            recovered = relative_error <= PERIOD_TOLERANCE
            counts[index] += recovered
            results.append({"depth": depth, "found_period_days": found,
                            "relative_error": relative_error, "within_tolerance": recovered})
        records.append({"pair": number, "noise_seed": noise_seed, "period_days": period,
                        "epoch_days": epoch, "points": len(quiet), "results": results})
    return {
        "seed": seed, "pairs": pairs, "depths": DEPTHS, "period_tolerance": PERIOD_TOLERANCE,
        "injected_period_range_days": [1.1, 4.9],
        "search_period_range_days": [MIN_PERIOD, MAX_PERIOD], "duty_cycle": DUTY_CYCLE,
        "summary": [
            {"depth": depth, "matches": count, "total": pairs, "fraction": count / pairs,
             "wilson95": wilson_interval(count, pairs)}
            for depth, count in zip(DEPTHS, counts)
        ],
        "records": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--pairs", type=int, default=PAIRS)
    parser.add_argument("--output", type=Path, default=ROOT / "data" / "recovery.json")
    args = parser.parse_args()
    if not 2 <= args.pairs <= 500:
        parser.error("--pairs must be between 2 and 500")
    result = run_study(args.seed, args.pairs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=args.output.parent, delete=False,
                                         encoding="utf-8", newline="\n") as writer:
            temp = Path(writer.name)
            json.dump(result, writer, separators=(",", ":"), allow_nan=False)
            writer.write("\n")
        os.replace(temp, args.output)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
    for row in result["summary"]:
        print(f"Depth {row['depth']:5.2%}: {row['matches']:2d}/{row['total']} within tolerance")


if __name__ == "__main__":
    main()
