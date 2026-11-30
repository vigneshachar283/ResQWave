"""Separate mock-demo server; does not modify or require edits to app.main.

Run alongside existing backend:
  uvicorn app.main:app --app-dir backend --port 8000
  uvicorn app.demo_server:app --app-dir backend --port 8001

Then call the new mock demo endpoint on :8001. Existing app on :8000 is untouched.
Same-process :8001 events use its own in-memory bus; it does not write DB or drive :8000 WS.
Use `python -m app.demo` against :8000 for current-app events without changing app.main.
"""
from app.main import app  # re-export existing FastAPI app object for compatibility
from app.demo import demo_router

app.include_router(demo_router)
