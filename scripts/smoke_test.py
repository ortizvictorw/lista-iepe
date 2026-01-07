import importlib
import sys

modules_to_check = [
    "fastapi",
    "uvicorn",
    "pydantic_settings",
    "httpx",
    "langchain",
]

print("Checking imports...")
for m in modules_to_check:
    try:
        importlib.import_module(m)
        print(f"OK: {m}")
    except Exception as e:
        print(f"FAILED: {m} -> {e}")

# Try to import the project FastAPI app if it exists
try:
    app_module = importlib.import_module("app.main")
    app_obj = getattr(app_module, "app", None)
    if app_obj is None:
        print("No `app` object found in app.main")
    else:
        print("Found FastAPI `app` in app.main")
except Exception as e:
    print(f"Could not import app.main -> {e}")
