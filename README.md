# ChatFree — Quick setup

Activate the project's virtualenv and install pinned dependencies:

```bash
source ./.venv/bin/activate
python -m pip install -r requirements.txt
```

To run the app (example) with Uvicorn:

```bash
uvicorn app.main:app --reload
```

Run a quick smoke test that imports FastAPI and the project modules:

```bash
python scripts/smoke_test.py
```
