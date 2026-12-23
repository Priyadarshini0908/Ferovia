# Viva preparation: likely questions and honest answers

Short answers. Where a number is quoted, it comes from a real run or a file in the repository (see the README "Tests" table and `docs/ML_MODEL.md`).

## What is this project?
Ferovia follows a fermentation batch through its whole life: Planned, Prepared (upstream records complete), Running, Completed, Downstream (purification steps), Released (after final product QC). The server enforces the order and the roles; a batch cannot be started without its media lot numbers, sterilisation record, seed train, probe calibrations and strain, and cannot be released with unverified samples or missing QC. It has a Django API, a Flutter phone app and a web app.

## AI versus ML: what is which?
* **AFIE** (Automated Fermentation Intelligence Engine) is a **rule-based expert system**: fixed thresholds per parameter and organism. It is not learning from data and it is not machine learning.
* **AI advice** calls a large language model (Anthropic Claude) when an API key is configured; otherwise it uses a deterministic rule-based fallback. The LLM is general-purpose; it was not trained or fine-tuned by us, and its text is advice, not a measurement.
* **ML** is the scikit-learn model: two random forests (final titre, Yp/s) and an isolation forest (is this batch unusual). We trained it ourselves. It is a **surrogate of our own kinetic simulator**, trained on simulated data.
* The **Kinetic Simulator** is a mechanistic model (differential equations), neither AI nor ML.

## How good is the ML model, honestly?
On 600 held-out *simulated* batches: titre R² 0.90 (MAE 5.3 g/L), Yp/s R² 0.96. That only says it imitates the simulator. On the app's own demo batches it is poor (titre R² −1.0), on a preset organism left out of training it is worse than the average (negative R²). The anomaly detector has a 6.5 % false-alarm rate and misses mild faults. It must not be used for release decisions or process control. Details and numbers: `docs/ML_MODEL.md`.

## Why is the app not connected to live sensors?
Because there is no bioreactor attached to this project, and connecting to one needs a validated interface (OPC UA or a vendor SCADA/historian), network segmentation and qualification, which are outside a college project. Readings enter by hand or CSV import. The data model (readings with time, temperature, pH, dissolved oxygen) is what a sensor feed would write into; an ingest endpoint would be the next step. We did not fake a live feed.

## Where does the demo data come from?
It is **synthetic**. `seed_demo` creates demo accounts (with `@ferovia.local` addresses and passwords from environment variables, never in the repository), a few batches in every lifecycle status, and 14 "golden batch" curves from `backend/batches/seed_series.py` (logistic growth shapes tuned to look plausible, with noise). There are no measurements from a real plant. The live database may also contain batches that people typed in during testing; one of them (SCE-001) contains an impossible lab sample, which `manage.py audit_samples` detects.

## What is the kinetic model based on?
Monod growth (Monod 1949), Luedeking-Piret product formation (1959), the Rosso cardinal temperature model (1993) and Pirt's maintenance term (1965), plus a lag factor and first-order death, integrated with fourth-order Runge-Kutta. References with full titles are in `docs/SCIENCE.md`. The numeric parameter values of the organism presets are typical defaults, **not fitted to data and not individually cited**, and the model has no pH or oxygen effect, no substrate inhibition and no fed-batch.

## What does the app not do?
* No live sensor connection, no control of equipment (it only records and advises).
* Not validated for GMP use. It has role-based access, an activity log, QC sign-off (who verified a sample and when), but it is **not** 21 CFR Part 11 compliant (no certified electronic signatures, no audited time source, no validation package).
* Fed-batch and continuous processes are not modelled.
* The Kotlin Android app is not adapted to the new lifecycle gates; the Flutter app is the phone app.
* Alert thresholds (the organism temperature, pH and DO limits) and Sample defaults (the OD600-to-biomass factor) are edited in Settings, as views of the organism records.
* Prediction of real titres: not claimed.

## Known limitations
* Render free tier: the backend sleeps after inactivity (first request takes about a minute) and its Postgres has **no backups**; a manual `dumpdata` backup was taken before the lifecycle migration and is stored off the laptop.
* The Flutter app lacks a few web features (envelope chart, glossary, organism/date filters, CSV batch import, organism presets editor): `docs/FEATURE_PARITY.md`.
* Four Android E2E (Kotlin app) tests fail on the main branch (alert badge and change-password cases); the CI gate passes with them, they are listed in the README.
* Selenium tests that need HTTPS-only behaviour are skipped locally and run against the live site.

## How did you test it, and what do the numbers mean?
Backend pytest (API, permissions, lifecycle gates, ML), Flutter widget tests with a fake backend, Selenium against the web app (local and live), a JavaScript login suite, an Appium suite for the Kotlin app, a k6 load test and a security review with a catalogue of attack cases. Each figure is in the README with the date of the run; a failing test was never removed to get a green result.

## Why can an Admin not verify samples (segregation of duties)?
Whoever configures the system should not also sign off the data. QC verification needs `qc.verify`, which Admin does not hold. Release needs `batch.release`. The server returns 403 (not 400) for roles that may never take a step.

## Security questions
JWT access and refresh tokens with blacklisting on logout, permission codes checked on every request, throttling, security headers, no secrets in the repository (Gitleaks scan; credentials live in environment variables on Render and GitHub). The live database address is never committed.

## What would you do next?
Sensor ingestion endpoint, fit the kinetic parameters to real batch data and cite the sources, validate the ML model on real batches (or drop it), adapt or retire the Kotlin app, finish Flutter parity, back up the production database automatically (paid tier or scheduled dump).
