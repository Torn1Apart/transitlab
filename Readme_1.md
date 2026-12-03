# TransitLab

TransitLab is a local lab for exploring exoplanet transits in stellar light curves. It helps students and reviewers compare a period search, a candidate classifier and the underlying observations in the browser. The demo includes one real Kepler light curve and a labeled synthetic catalog for experiments.

## What to try

1. Select HAT-P-7 and switch to the folded, or phase, view. Measurements from different orbits line up around the recurring dip.
2. Find the synthetic object `TL-853615` in the catalog. Compare its period estimate with its known injected period and see why the candidate score falls below the classifier threshold.
3. Import a CSV with `time,flux` columns and run the period search on another light curve. Use 60–3,000 measurements, time in days and positive flux values in consistent units.

## Stack and architecture

The runtime uses the Python standard library and browser HTML, CSS and JavaScript. The exploratory notebook uses Jupyter with Matplotlib.

```text
lab/science.py       Simulation, detrending, phase-bin search, and classification
server.py            Local HTTP server, JSON API, and CSV validation
web/                 Catalog, light-curve charts, phase view, and period spectrum
data/catalog.json     Synthetic holdout curves, model parameters, and metrics
data/kepler/          Public Kepler FITS product, prepared CSV, and provenance
tools/               FITS converter and transit depth sensitivity study
notebooks/           Analysis notebook with saved figures
tests/               Scientific calculations, saved results, and HTTP routes
```

The search removes a slowly varying background, folds observations at candidate periods, and scores box-shaped dips using phase bins and prefix sums. A separate L2-regularized logistic regression model uses features of the signal to score synthetic candidates. The notebook and depth study show why estimating a period and selecting a candidate are distinct tasks.

## Installation and launch

Use Python 3.9 or newer and Git. Replace `<repository-url>` with the clone URL when the repository is published. For a local copy, open PowerShell in the project directory. The app runs without installing Python packages.

```powershell
git clone '<repository-url>' transitlab
cd transitlab
python server.py
```

Open [TransitLab on port 8091](http://127.0.0.1:8091). On Windows, [Start.cmd](Start.cmd) also starts the server. The bundled browser interface is in Russian.

## Configuration

TransitLab uses command-line flags. The local demo requires no API keys or environment variables.

| Flag | Default | Purpose |
|---|---|---|
| `--port` | `8091` | HTTP port on the local machine |
| `--catalog` | `data/catalog.json` | Catalog containing the synthetic observations and metadata |

The server binds to `127.0.0.1`. The Kepler CSV and depth study are read from the bundled `data/` tree.

## API example

Run a new search on a bundled synthetic light curve, then inspect the returned period, epoch, duration and fractional flux depth.

```powershell
$base = 'http://127.0.0.1:8091'
$body = @{
    star_id = 'TL-853615'
    min_period = 2.4
    max_period = 3.2
} | ConvertTo-Json
Invoke-RestMethod "$base/api/analyze" -Method Post -ContentType 'application/json' -Body $body |
    Select-Object period_days, epoch_days, duration_days, depth
```

Use `GET /api/catalog` for the labeled synthetic examples, `GET /api/sample.csv` for the Kepler sample and `POST /api/import` with a JSON `csv` field containing the light curve.

## Data and results

| Experiment | Measured result | Scope |
|---|---|---|
| HAT-P-7 period search | **2.20757 days** vs about **2.20474 days** published, a difference of **0.13%** | One real Kepler Q1 light curve |
| Transit classifier | **Precision 1.000**, **recall 0.688**, **F1 0.815** at a threshold of 0.57 | 48 held-out synthetic stars with 11 true positives, 5 false negatives and no false positives |
| Period recovery | **14 of 16** injected periods recovered within 5% | The transit-positive stars of the same synthetic holdout |
| Depth sensitivity | **11/24** recoveries at 0.2% depth, **23/24** at 0.4% and **24/24** at 0.8% | An independent injection and recovery study on a fixed collection of noisy curves |

The classifier was fitted on 132 synthetic stars and its decision threshold was selected on 36 separate validation stars. The Kepler check compares the search with a known period. Estimating classifier performance on real observations would require independently labeled stars. [Kepler provenance](data/kepler/README.md) · [Synthetic catalog](data/catalog.json) · [Depth study](data/recovery.json) · [Exploratory notebook](notebooks/TransitLab.ipynb)

## Tests and reproduction

Run the tests from the project root to check signal recovery, catalog predictions, input validation and the HTTP API.

```powershell
python -B -m unittest discover -s tests -v
```

The commands below write a fresh synthetic catalog and depth experiment to the system's temporary directory. The FITS converter and original data are included for reproducing the Kepler CSV. [Converter](tools/prepare_kepler.py) · [Kepler input paths and checksum](data/kepler/README.md)

```powershell
python -B -m lab.science --output (Join-Path $env:TEMP 'transitlab-catalog.json')
python -B tools/recovery_study.py --output (Join-Path $env:TEMP 'transitlab-recovery.json')
```
