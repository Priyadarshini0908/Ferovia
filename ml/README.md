# Ferovia ML (scikit-learn)

Trains the two small models behind `POST /api/ml/predict/`:

* **RandomForestRegressor** (two of them): final titre (g/L) and Yp/s (g/g) of a batch, from its start conditions and its organism's kinetic parameters.
* **IsolationForest**: flags a batch whose observed titre / Yp/s are unusual compared with what the forest predicts for it.

Everything about data, noise, scores and limits is in [`docs/ML_MODEL.md`](../docs/ML_MODEL.md) (the model card).

## Files

| File | What it is |
|---|---|
| `ml/train_model.py` | the whole training and evaluation pipeline (fixed random seeds: same inputs give the same model) |
| `ml/reports/metrics.json` | every number quoted in the model card, written by the last training run |
| `backend/intelligence/ml_model/ferovia_ml.joblib` | the trained bundle that the server loads (about 2 MB) |
| `backend/intelligence/ml_features.py` | feature definitions shared by the trainer and the API, so they cannot drift apart |
| `backend/intelligence/ml_service.py`, `ml_views.py` | loading the bundle and the endpoint |

The model file lives in `backend/` because the server (Render) deploys only that folder.

## Re-train

The trainer reads the organism presets and the existing batches from a database, so first make a scratch one (do not use the live one):

```powershell
cd D:\First_Project\backend
$env:DJANGO_SECRET_KEY = "local-only"; $env:DJANGO_DEBUG = "True"
$env:DATABASE_URL = "sqlite:///D:/scratch/ml.sqlite3"          # any new file
$env:SEED_ADMIN_PASSWORD = "Scratch-Only-1!"; $env:SEED_OPERATOR_PASSWORD = $env:SEED_ADMIN_PASSWORD; $env:SEED_VIEWER_PASSWORD = $env:SEED_ADMIN_PASSWORD
.venv\Scripts\python.exe manage.py migrate --noinput
.venv\Scripts\python.exe manage.py seed_demo
cd ..
backend\.venv\Scripts\python.exe ml\train_model.py --n 4000       # about 17 minutes (the simulator is pure Python)
```

`--no-save` runs everything but writes nothing; `--n 300` is a quick smoke run (numbers will be worse).
scikit-learn 1.10.0 and joblib 1.6.0 are pinned in `backend/requirements.txt`; a model file is only valid for the scikit-learn version that wrote it
(the server refuses a file that does not match the code and answers 503 instead of guessing).

A joblib file is a Python pickle: only load files you made yourself. The one in the repository was produced by `train_model.py`.
