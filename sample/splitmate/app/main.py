"""Starts SplitMate: creates the web app, connects the routes and serves the page."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.routes import expenses, groups
from app.storage.database import create_tables

WEB_FOLDER = Path(__file__).parent.parent / "web"


def create_app() -> FastAPI:
    """Builds the app. The API is registered first, so the web page never hides it."""
    create_tables()
    app = FastAPI(title="SplitMate")
    app.include_router(groups.router, prefix="/api")
    app.include_router(expenses.router, prefix="/api")
    app.mount("/", StaticFiles(directory=WEB_FOLDER, html=True), name="web")
    return app


app = create_app()
