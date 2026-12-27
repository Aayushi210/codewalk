"""The web app: paste a GitHub link or upload a .zip, then read the guide."""
import tempfile
from pathlib import Path

from fastapi import FastAPI, Form, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse

from codewalk import ai
from codewalk.pipeline import explain
from codewalk.render import render
from codewalk.source import SourceError

MAX_UPLOAD = 50 * 1024 * 1024
HOME = Path(__file__).parent / "templates" / "home.html"

app = FastAPI(title="Codewalk", docs_url=None, redoc_url=None, openapi_url=None)


@app.exception_handler(SourceError)
async def show_problem(request: Request, error: SourceError):
    return JSONResponse({"error": str(error)}, status_code=400)


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    page = HOME.read_text(encoding="utf-8")
    return page.replace("__AI__", "" if ai.available() else "hidden")


@app.post("/guide", response_class=HTMLResponse)
async def make_guide(link: str = Form(""), use_ai: bool = Form(False), file: UploadFile | None = None) -> str:
    """Creates a guide. Only GitHub links and uploads are accepted, never a path on this computer."""
    if file and file.filename:
        with tempfile.TemporaryDirectory() as temp:
            stem = "".join(c for c in Path(file.filename).stem if c.isalnum() or c in "-_ ") or "project"
            archive, size = Path(temp) / f"{stem}.zip", 0
            with archive.open("wb") as out:
                while chunk := await file.read(1024 * 1024):
                    size += len(chunk)
                    if size > MAX_UPLOAD:
                        raise SourceError("This file is larger than 50 MB. Remove folders such as node_modules and try again.")
                    out.write(chunk)
            guide = await run_in_threadpool(explain, str(archive), use_ai)
    elif link.strip().startswith("https://"):
        guide = await run_in_threadpool(explain, link.strip(), use_ai)
    else:
        raise SourceError("Paste a GitHub link that starts with https://, or choose a .zip file.")
    return render(guide)
