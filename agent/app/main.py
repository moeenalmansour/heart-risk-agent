from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Response
from fastapi.responses import FileResponse, JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel, Field

from app.agent import Agent
from app.config import load_settings
from app.rag import Retriever, load_chunks
from app.telemetry import setup_tracing

STATIC = Path(__file__).parent / "static"


class Message(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    message: str = Field(max_length=20000)
    history: list[Message] = Field(default_factory=list, max_length=50)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    app.state.settings = settings
    app.state.agent = Agent(settings, Retriever(load_chunks()))
    yield


setup_tracing("heart-agent")
app = FastAPI(title="HeartCheck Agent", lifespan=lifespan)


@app.get("/")
def chat_page():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    return {"status": "ready", "chunks": len(app.state.agent.retriever.chunks)}


@app.get("/status")
def status():
    """Which dependencies can we reach right now? Useful when diagnosing a fault."""
    settings = app.state.settings
    checks = {
        "llm": f"{settings.llm_base_url}/models",
        "risk_api": f"{settings.risk_api_url}/ready",
    }
    result = {"model": settings.llm_model, "prompt_style": settings.prompt_style,
              "answer_mode": settings.answer_mode}
    for name, url in checks.items():
        try:
            result[name] = "up" if httpx.get(url, timeout=3).status_code == 200 else "down"
        except httpx.HTTPError:
            result[name] = "down"
    return result


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/chat")
def chat(request: ChatRequest):
    history = [m.model_dump() for m in request.history]
    result = app.state.agent.run(request.message, history)
    body = {
        "answer": result.answer,
        "outcome": result.outcome,
        "blocked_reason": result.blocked_reason,
        "prediction": result.prediction,
        "tools": [c["name"] for c in result.tool_calls],
        "pii_removed": result.pii_found,
        "usage": {
            "llm_calls": result.llm_calls,
            "prompt_tokens": result.prompt_tokens,
            "completion_tokens": result.completion_tokens,
        },
        "latency_seconds": result.latency_seconds,
        "trace_id": result.trace_id,
    }
    return JSONResponse(body, status_code=503 if result.outcome == "error" else 200)
