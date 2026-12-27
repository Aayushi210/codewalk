"""The web app: paste a GitHub link or upload a .zip, then read the guide."""
import tempfile
from pathlib import Path

from typing import Literal

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from codewalk import ai
from codewalk.pipeline import explain
from codewalk.render import render
from codewalk.source import SourceError

MAX_UPLOAD = 50 * 1024 * 1024
HOME = Path(__file__).parent / "templates" / "home.html"

app = FastAPI(title="Codewalk", docs_url=None, redoc_url=None, openapi_url=None)
# Only pages opened from this computer may use the app, so another website cannot spend the API key.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
MAX_QUESTION = 260_000


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class Question(BaseModel):
    messages: list[Turn] = Field(min_length=1, max_length=20)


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
    guide["ask"] = ai.available()       # tells the page that its chat can use Claude
    return render(guide)


@app.post("/ask")
async def answer(question: Question, request: Request) -> dict:
    """Sends a chat question to Claude. JSON only, which other websites are not allowed to send."""
    if not request.headers.get("content-type", "").startswith("application/json"):
        raise HTTPException(415, "Send JSON")
    if sum(len(turn.content) for turn in question.messages) > MAX_QUESTION:
        raise HTTPException(413, "This question is too long")
    try:
        text = await run_in_threadpool(ai.ask, [turn.model_dump() for turn in question.messages])
    except ai.AIError as error:
        raise HTTPException(502, str(error))
    return {"text": text}
