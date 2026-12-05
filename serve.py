"""
Production server: ONE service that runs both the API and the website.

    /api/...   -> the FastAPI app (api/main.py), e.g. /api/health, /api/employers
    everything else -> the built React website (web/dist), so /companies/5 works on refresh

Run locally (after `cd web && npm run build`):
    uvicorn serve:app --port 8000
On Render this is started by the Dockerfile.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from api import db
from api.main import app as api_app

DIST = Path(__file__).parent / "web" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield               # the database pool opens on the first request
    db.close()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/api", api_app)

if (DIST / "assets").exists():
    # files with a hash in their name never change -> browsers may cache them
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def website(path: str):
    """Serve a real file if it exists (favicon, photo...), else the React app (it handles the page)."""
    file = (DIST / path).resolve()
    if path and file.is_file() and DIST.resolve() in file.parents:
        return FileResponse(file)
    index = DIST / "index.html"
    if not index.exists():
        return {"detail": "Website not built. Run: cd web && npm run build"}
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
