"""FastAPI app, AVJNS endpoints (SUPER PROMPT §8).

  POST /api/chat          run the supervisor loop for one turn (streams reply +
                          metadata trailer with classification/risk/guidance/trace)
  GET  /api/health
  POST /api/admin/ingest  (local only) re-embed + upsert the KB
"""
from __future__ import annotations

import asyncio
import json
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse

from . import supervisor
from .config import get_settings
from .state import ChatRequest, ChatResponse

app = FastAPI(
    title="AVJNS, Anonymous Victim-Centered Justice Navigation System",
    description=(
        "Anonymous, victim-centered legal NAVIGATION assistant for Sri Lanka. "
        "General information only, not legal advice, not an emergency service."
    ),
    version="0.1.0",
)

# CORS for the static preview + (deferred) Next.js frontend.
# Origins come from AVJNS_CORS_ORIGINS (defaults to local dev origins); methods
# are limited to what the API actually serves. A wildcard origin is allowed for
# convenience but disables credentialed requests (browsers forbid "*" + creds).
_cors_origins = get_settings().cors_origin_list
_cors_wildcard = _cors_origins == ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=not _cors_wildcard,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
async def health() -> dict:
    s = get_settings()
    return {
        "status": "ok",
        "groq_configured": s.groq_configured,
        "supabase_configured": s.supabase_configured,
        "model": s.groq_model,
    }


def _run_turn_sync(req: ChatRequest) -> ChatResponse:
    """Run the (sync, network-bound) supervisor loop off the event loop."""
    return supervisor.run_turn(req.messages, language=req.language, action=req.action)


# Human-readable labels for the live-progress phases the UI shows while the
# (multi-second) pipeline runs. Keyed by the trace step names the supervisor
# logs. Unlisted / internal steps are simply not surfaced.
_PHASE_LABELS = {
    "safety": "Checking your safety",
    "triage": "Understanding your situation",
    "risk": "Assessing risk",
    "intake": "Thinking about what to ask",
    "retrieval#1": "Looking up the relevant law",
    "retrieval#2": "Searching more widely",
    "retrieval#3": "Searching more widely",
    "retrieval:fallback": "Double-checking sources",
    "guidance:reply": "Preparing your guidance",
    "guidance:revise": "Refining the reply",
    "critic": "Reviewing for safety and accuracy",
    "crisis": "Focusing on your safety right now",
    "navigation:draft_complaint": "Drafting your complaint",
    "fast-path:chitchat": "Saying hello",
}

_PHASE_MARKER = b"__AVJNS_PHASE__"


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Run one supervisor turn. Streams live progress phases, then the reply
    text, then a metadata trailer.

    Wire format (simple newline protocol):
      __AVJNS_PHASE__<label>\\n           (zero or more, as agents run)
      <reply text chunks...>
      \\n\\n__AVJNS_META__\\n<json: {classification, risk, final_guidance, trace}>
    """
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")

    async def gen() -> AsyncIterator[bytes]:
        # The supervisor loop is synchronous + network-bound (Groq/Supabase) and
        # takes several seconds. Run it in a worker thread and push each agent
        # step onto a queue as it happens, so we can stream "phase" updates to
        # the UI live instead of showing a blank spinner for the whole turn.
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        _DONE = object()
        seen_labels: set[str] = set()

        def on_step(step: str) -> None:
            label = _PHASE_LABELS.get(step)
            if label and label not in seen_labels:
                seen_labels.add(label)
                loop.call_soon_threadsafe(queue.put_nowait, ("phase", label))

        def worker() -> None:
            try:
                res = supervisor.run_turn(
                    req.messages, language=req.language, action=req.action,
                    on_step=on_step,
                )
                loop.call_soon_threadsafe(queue.put_nowait, ("result", res))
            except Exception as e:  # noqa: BLE001 - surface as a graceful reply
                loop.call_soon_threadsafe(queue.put_nowait, ("error", e))
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, _DONE)

        task = asyncio.get_event_loop().run_in_executor(None, worker)

        result: ChatResponse | None = None
        error: Exception | None = None
        # Drain phase events live until the worker signals done.
        while True:
            item = await queue.get()
            if item is _DONE:
                break
            kind, payload = item
            if kind == "phase":
                yield _PHASE_MARKER + payload.encode("utf-8") + b"\n"
            elif kind == "result":
                result = payload
            elif kind == "error":
                error = payload
        await task  # ensure the executor future is retired

        if error is not None or result is None:
            # Graceful fallback: never leak a 500 into the stream.
            fallback = (
                "I'm sorry, something went wrong while preparing your reply. "
                "Please try again. If this keeps happening, and you are in "
                "immediate danger, contact your local emergency services or a "
                "trusted person now."
            )
            yield fallback.encode("utf-8")
            yield b"\n\n__AVJNS_META__\n"
            yield json.dumps({"trace": ["error"], "action_menu": []}).encode("utf-8")
            return

        # Stream the reply in small chunks for a streaming-UI feel.
        text = result.reply
        step = 48
        for i in range(0, len(text), step):
            yield text[i : i + step].encode("utf-8")
            await asyncio.sleep(0)  # cooperative yield
        meta = {
            "classification": result.classification.model_dump(),
            "risk": result.risk.model_dump(),
            "final_guidance": (
                result.final_guidance.model_dump()
                if result.final_guidance
                else None
            ),
            "trace": result.trace,
            # agentic UI additions
            "intake_question": (
                result.intake_question.model_dump()
                if result.intake_question else None
            ),
            "action_menu": [a.model_dump() for a in result.action_menu],
            "reporting_step": (
                result.reporting_step.model_dump()
                if result.reporting_step else None
            ),
            "complaint": (
                result.complaint.model_dump() if result.complaint else None
            ),
            "phase": result.phase,
        }
        yield b"\n\n__AVJNS_META__\n"
        yield json.dumps(meta, ensure_ascii=False).encode("utf-8")

    return StreamingResponse(
        gen(),
        media_type="text/plain; charset=utf-8",
        headers={
            # Disable proxy/CDN buffering so the live progress phases reach the
            # browser incrementally instead of being held and delivered all at
            # once. "X-Accel-Buffering: no" is honoured by nginx-style proxies;
            # no-cache + no-transform stop intermediaries from buffering or
            # rewriting the stream.
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )


@app.post("/api/chat/json", response_model=ChatResponse)
async def chat_json(req: ChatRequest) -> ChatResponse:
    """Non-streaming variant, convenient for tests and non-streaming clients."""
    if not req.messages:
        raise HTTPException(status_code=400, detail="messages must not be empty")
    return await asyncio.to_thread(_run_turn_sync, req)


@app.post("/api/admin/ingest")
async def admin_ingest() -> JSONResponse:
    """Re-embed + upsert the KB. Local only, gated by env flag (§8)."""
    s = get_settings()
    if not s.enable_admin_ingest:
        raise HTTPException(
            status_code=403,
            detail="Admin ingest disabled. Set AVJNS_ENABLE_ADMIN_INGEST=true locally.",
        )
    from scripts.ingest_kb import ingest

    count = await asyncio.to_thread(ingest)
    return JSONResponse({"ingested": count})
