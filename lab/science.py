import argparse
import bisect
import json
import math
import os
import random
import statistics
import tempfile
from pathlib import Path


SEED = 20261128
MIN_PERIOD = 0.7
MAX_PERIOD = 5.5
BINS = 48
WIDTHS = (2, 3, 4)
TRIALS = 301
PERIOD_TOLERANCE = 0.05
SIZES = (132, 36, 48)
CLASSES = ("transit", "variable", "quiet")
MEDIAN = statistics.median
FEATURE_NAMES = ("box_snr", "depth_noise", "event_support", "repeat_fraction",
                 "odd_even_difference", "peak_ratio", "variability", "duty_cycle")


def simulate(seed, truth):
    """Simulate one star's flux, with the label and injected period kept separately."""
    rng = random.Random(seed)
    period = rng.uniform(0.95, 5.05)
    epoch = rng.uniform(0, period)
    duration = period * rng.uniform(0.045, 0.095)
    depth = math.exp(rng.uniform(math.log(0.0018), math.log(0.025)))
    noise = rng.uniform(0.0008, 0.0038)
    rotation = rng.uniform(6, 12)
    slow_amp = rng.uniform(0.001, 0.004)
    modulation = rng.uniform(0.002, 0.014)
    waveform = rng.choice(("sine", "sine", "eclipsing"))
    gap1, gap2 = rng.uniform(3, 7), rng.uniform(12, 16)
    observations = []
    red_noise = 0.0
    for index in range(460):
        time = (index + 0.5 + rng.uniform(-0.11, 0.11)) * 0.046
        if gap1 < time < gap1 + 0.63 or gap2 < time < gap2 + 0.96 or rng.random() < 0.09:
            continue
        red_noise = 0.65 * red_noise + rng.gauss(0, noise * 0.23)
        flux = 1.0 + slow_amp * math.sin(math.tau * time / rotation) + red_noise
        phase = ((time - epoch) / period + 0.5) % 1 - 0.5
        if truth == "transit":
            distance = abs(phase) * period / (duration / 2)
            flux -= depth * min(1.0, max(0.0, (1 - distance) / 0.22))
        elif truth == "variable":
            if waveform == "eclipsing":
                first = max(0, 1 - abs(phase) / 0.095)
                second = max(0, 1 - (0.5 - abs(phase)) / 0.08)
                flux -= modulation * (first + 0.62 * second)
            else:
                flux += modulation * (math.sin(math.tau * phase) + 0.25 * math.cos(2 * math.tau * phase))
        flux += rng.gauss(0, noise)
        if rng.random() < 0.004:
            flux += rng.choice((-1, 1)) * noise * rng.uniform(2, 5)
        observations.append([round(time, 6), round(flux, 7)])
    return observations, period if truth == "transit" else None


def _prepare(points, max_period):
    if not 60 <= len(points) <= 3000:
        raise ValueError("provide between 60 and 3000 observations")
    try:
        pairs = sorted((float(time), float(flux)) for time, flux in points)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("each observation must contain a time and a flux") from error
    if any(not math.isfinite(t) or not math.isfinite(f) or f <= 0 for t, f in pairs):
        raise ValueError("times and fluxes must be finite and fluxes must be positive")
    first = pairs[0][0]
    times = [t - first for t, _ in pairs]
    cadence = [b - a for a, b in zip(times, times[1:])]
    if min(cadence) <= 0 or not math.isfinite(times[-1]) or times[-1] > 10_000_000:
        raise ValueError("provide distinct observation times spanning at most ten million days")
    flux = [f for _, f in pairs]
    radius = max(6 * MEDIAN(cadence), 0.15 * max_period)
    corrected = []
    for i, t in enumerate(times):
        left = max(i - 30, bisect.bisect_left(times, t - radius))
        right = min(i + 31, bisect.bisect_right(times, t + radius))
        corrected.append(flux[i] / MEDIAN(flux[left:right]) - 1)
    if any(not math.isfinite(x) or abs(x) > 1e6 for x in corrected):
        raise ValueError("flux dynamic range is too large for normalized photometry")
    noise = max(1e-8, MEDIAN(abs(b - a) for a, b in zip(corrected, corrected[1:])) / 0.95387)
    return first, times, corrected, noise


def _box(times, flux, period, total, noise):
    counts, sums = [0] * BINS, [0.0] * BINS
    for t, f in zip(times, flux):
        i = min(BINS - 1, int((t % period) * BINS / period))
        sums[i] += f
        counts[i] += 1
    sum_prefix, count_prefix = [0.0], [0]
    for i in range(BINS + max(WIDTHS)):
        sum_prefix.append(sum_prefix[-1] + sums[i % BINS])
        count_prefix.append(count_prefix[-1] + counts[i % BINS])
    n = len(times)
    best = (0.0, 0.0, 0.0, WIDTHS[0] / BINS)
    for width in WIDTHS:
        for start in range(BINS):
            end = start + width
            inside = count_prefix[end] - count_prefix[start]
            if inside < 4 or inside > n - 4:
                continue
            window = sum_prefix[end] - sum_prefix[start]
            depth = (total - window) / (n - inside) - window / inside
            score = depth * math.sqrt(inside * (n - inside) / n) / noise
            if score > best[0]:
                best = (score, depth, ((start + width / 2) / BINS) % 1, width / BINS)
    return best


def _scan(points, min_period, max_period):
    if not (0.05 <= min_period < max_period <= 1000.0):
        raise ValueError("period range must satisfy 0.05 <= min < max <= 1000 days")
    first, times, flux, noise = _prepare(points, max_period)
    total = sum(flux)
    low_frequency, high_frequency = 1 / max_period, 1 / min_period
    step = (high_frequency - low_frequency) / (TRIALS - 1)
    periods = [1 / (low_frequency + i * step) for i in range(TRIALS)]
    trials = [(p, _box(times, flux, p, total, noise)) for p in periods]
    coarse_period, _ = max(trials, key=lambda trial: trial[1][0])
    for k in range(-7, 8):
        frequency = 1 / coarse_period + step * k / 8
        if k and low_frequency < frequency < high_frequency:
            period = 1 / frequency
            trials.append((period, _box(times, flux, period, total, noise)))
    period, (score, depth, phase, duty) = max(trials, key=lambda trial: trial[1][0])
    trials.sort(key=lambda trial: trial[0])
    epoch = phase * period
    events = {}
    for t, f in zip(times, flux):
        cycle = round((t - epoch) / period)
        if abs(t - epoch - cycle * period) <= period * duty / 2:
            events.setdefault(cycle, []).append(-f)
    event_depths = {k: sum(v) / len(v) for k, v in events.items()}
    repeated = sum(level > noise / 2 for level in event_depths.values())
    odd = [v for k, v in event_depths.items() if k % 2]
    even = [v for k, v in event_depths.items() if not k % 2]
    parity = abs(MEDIAN(odd) - MEDIAN(even)) / max(noise, depth) if odd and even else 0.0
    separated_scores = [out[0] for p, out in trials if abs(p - period) > 0.04 * period]
    features = [math.log1p(score), math.log1p(depth / noise), math.log1p(len(events)),
                repeated / max(1, len(events)), min(5.0, parity),
                score / max(1.0, max(separated_scores, default=0.0)),
                math.log1p(statistics.pstdev(flux) / noise), duty]
    result = {
        "period_days": round(period, 8), "epoch_days": round(first + epoch, 8),
        "duration_days": round(period * duty, 8), "depth": round(depth, 8),
        "spectrum": [[round(p, 8), round(out[0], 5)] for p, out in trials],
    }
    return result, features


def analyze(points, min_period=MIN_PERIOD, max_period=MAX_PERIOD):
    """Search an observed light curve. Epoch is the fitted mid-transit time."""
    return _scan(points, float(min_period), float(max_period))[0]


def _sigmoid(x):
    return 1 / (1 + math.exp(-max(-40.0, min(40.0, x))))


def fit_classifier(rows, labels):
    """Fit standardized L2 logistic regression using full-batch gradient descent."""
    cols = list(zip(*rows))
    means = [statistics.mean(col) for col in cols]
    scales = [statistics.pstdev(col) or 1.0 for col in cols]
    standardized = [[(x - m) / s for x, m, s in zip(row, means, scales)] for row in rows]
    weights = [0.0] * len(means)
    bias = 0.0
    for _ in range(350):
        grad = [0.0] * len(weights)
        bias_grad = 0.0
        for row, y in zip(standardized, labels):
            error = _sigmoid(bias + sum(w * x for w, x in zip(weights, row))) - y
            bias_grad += error
            for j, x in enumerate(row):
                grad[j] += error * x
        for j, w in enumerate(weights):
            weights[j] -= 0.18 * (grad[j] / len(rows) + 0.012 * w)
        bias -= 0.18 * bias_grad / len(rows)
    return {"means": means, "scales": scales, "weights": weights, "bias": bias}


def probability(model, row):
    z = model["bias"] + sum(w * (x - m) / s for w, x, m, s in
                            zip(model["weights"], row, model["means"], model["scales"]))
    return _sigmoid(z)


def metrics(labels, scores, threshold):
    outcomes = {"tp": 0, "tn": 0, "fp": 0, "fn": 0}
    for actual, score in zip(labels, scores):
        predicted = score >= threshold
        key = ("tp" if actual else "fp") if predicted else ("fn" if actual else "tn")
        outcomes[key] += 1
    tp, fp, fn = outcomes["tp"], outcomes["fp"], outcomes["fn"]
    return {"confusion": outcomes, "precision": tp / max(1, tp + fp),
            "recall": tp / max(1, tp + fn), "f1": 2 * tp / max(1, 2 * tp + fp + fn)}


def build_catalog(seed=SEED):
    rng = random.Random(seed)
    ids = rng.sample(range(100000, 999999), sum(SIZES))
    samples = []
    offset = 0
    for size in SIZES:
        truths = list(CLASSES) * (size // len(CLASSES))
        rng.shuffle(truths)
        split = []
        for j, truth in enumerate(truths):
            star_id = ids[offset + j]
            points, injected = simulate(seed * 1_000_000 + star_id, truth)
            result, row = _scan(points, MIN_PERIOD, MAX_PERIOD)
            record = {"id": f"TL-{star_id}", "truth": truth, "points": points,
                      "true_period_days": round(injected, 8) if injected else None, **result}
            split.append((record, row, int(truth == "transit")))
        samples.append(split)
        offset += size
    train, validation, test = samples
    model = fit_classifier([row for _, row, _ in train], [y for _, _, y in train])
    validation_scores = [round(probability(model, row), 7) for _, row, _ in validation]
    validation_labels = [y for _, _, y in validation]
    thresholds = [i / 100 for i in range(10, 91)]
    threshold = max(thresholds, key=lambda t: (metrics(validation_labels, validation_scores, t)["f1"],
                                                -abs(t - 0.5), t))
    stars = []
    recovered = 0
    for record, row, y in test:
        record["probability"] = round(probability(model, row), 7)
        stars.append(record)
        if y and abs(record["period_days"] / record["true_period_days"] - 1) <= PERIOD_TOLERANCE:
            recovered += 1
    labels = [y for _, _, y in test]
    meta = {"seed": seed, "train_count": len(train), "validation_count": len(validation),
            "test_count": len(test), "threshold": threshold,
            "period_recovery": recovered / sum(labels), "period_tolerance": PERIOD_TOLERANCE,
            "period_recovered_count": recovered, "test_transits": sum(labels),
            "min_period_days": MIN_PERIOD, "max_period_days": MAX_PERIOD,
            "features": list(FEATURE_NAMES), "classifier": model,
            **metrics(labels, [s["probability"] for s in stars], threshold)}
    return {"meta": meta, "stars": stars}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("data/catalog.json"))
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()
    catalog = build_catalog(args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=args.output.parent, encoding="utf-8",
                                         newline="\n", delete=False) as writer:
            temp = Path(writer.name)
            json.dump(catalog, writer, separators=(",", ":"), allow_nan=False)
            writer.write("\n")
        os.replace(temp, args.output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    print(f"Saved {len(catalog['stars'])} holdout stars to {args.output}")
    print(json.dumps(catalog["meta"], indent=2))


if __name__ == "__main__":
    main()
