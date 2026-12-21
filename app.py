"""Web API and page. Vercel runs `app`; locally: uvicorn app:app --reload"""
import json
import logging
import sys
import time
import uuid
from collections import defaultdict, deque
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, Field

from regassist.agent import ask
from regassist.llm import CHAT_MODEL, Gemini, load_env
from regassist.search import index

load_env()
app = FastAPI(title="Assistant réglementaire paiements")
PAGE = (Path(__file__).parent / "regassist" / "page.html").read_text(encoding="utf-8")
PER_MINUTE = 6  # per visitor and per running instance: a brake, not a guarantee
recent = defaultdict(deque)

log = logging.getLogger("regassist")
log.setLevel(logging.INFO)
if not log.handlers:
    log.addHandler(logging.StreamHandler(sys.stdout))


class Question(BaseModel):
    question: str = Field(min_length=5, max_length=300)


def too_many(visitor):
    now, times = time.time(), recent[visitor]
    while times and now - times[0] > 60:
        times.popleft()
    if len(times) >= PER_MINUTE:
        return True
    times.append(now)
    if len(recent) > 5000:
        recent.clear()
    return False


@app.get("/", response_class=HTMLResponse)
def page():
    return PAGE


@app.get("/api/health")
def health():
    idx = index()
    return {"ok": idx.vectors is not None and len(idx.vectors) == len(idx.chunks),
            "articles": len(idx.articles), "passages": len(idx.chunks), "model": CHAT_MODEL}


@app.post("/api/ask")
def answer(body: Question, request: Request):
    visitor = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    if too_many(visitor):
        return JSONResponse({"erreur": "Trop de questions en une minute. Réessayez un peu plus tard."}, 429)
    llm, started, rid = Gemini(), time.perf_counter(), uuid.uuid4().hex[:12]
    # The question itself is never logged: people paste personal data into boxes like this one.
    event = {"event": "ask", "id": rid, "chars": len(body.question)}
    try:
        result = ask(llm, body.question)
    except Exception as exc:  # the visitor gets a clean message, the log keeps the cause
        event |= {"status": "error", "error": type(exc).__name__, "detail": str(exc)[:160]}
        return JSONResponse({"erreur": "Le modèle ne répond pas pour le moment. Réessayez plus tard.", "id": rid}, 503)
    else:
        articles = index().articles
        sources = [{**c, "titre": articles[c["article"]]["title"], "texte": articles[c["article"]]["text"]}
                   for c in result.get("citations") or [] if c.get("article") in articles]
        event |= {"status": result["statut"], "repairs": result["repairs"], "turns": result["turns"],
                  "articles": [s["article"] for s in sources], "refused_by_check": "motif" in result}
        return {"id": rid, "statut": result["statut"], "reponse": result["reponse"], "sources": sources}
    finally:
        event |= {"seconds": round(time.perf_counter() - started, 2), "calls": llm.calls,
                  "tokens_in": llm.tokens_in, "tokens_out": llm.tokens_out}
        log.info(json.dumps(event, ensure_ascii=False))
