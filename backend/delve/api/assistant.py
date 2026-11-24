"""Ask Delve (F8): `POST /assistant/ask` streams Server-Sent Events; `GET /assistant/history`."""

import json
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select

from delve.api.common import log_event
from delve.core import ratelimit
from delve.core.deps import CurrentUser, Db
from delve.db.models import RagLog
from delve.db.session import SessionLocal
from delve.rag import service

router = APIRouter(tags=["assistant"])
log = logging.getLogger("delve.rag")


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    local: bool = False  # "Regenerate with local model": skip hosted providers


class HistoryItem(BaseModel):
    id: uuid.UUID
    question: str
    answer: str | None
    provider: str | None
    model: str | None
    abstained: bool
    ts: datetime


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.post(
    "/assistant/ask",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
def ask(body: AskIn, request: Request, db: Db, me: CurrentUser) -> StreamingResponse:
    ratelimit.check("assistant", str(me.id), 10, 60)
    log_event(db, request, me, "ask", query=body.question.strip()[:300])
    db.commit()
    user_id = me.id

    def events():
        # own session: the request's session closes when the endpoint returns, before streaming
        with SessionLocal() as s:
            try:
                for event, data in service.ask(s, body.question, user_id, local_only=body.local):
                    yield _sse(event, data)
            except Exception:
                log.exception("ask failed")
                yield _sse("error", {"message": "Ask Delve failed. Try again."})

    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


@router.get("/assistant/history")
def history(db: Db, me: CurrentUser) -> list[HistoryItem]:
    rows = db.scalars(
        select(RagLog).where(RagLog.user_id == me.id).order_by(RagLog.ts.desc()).limit(20)
    )
    return [HistoryItem.model_validate(r, from_attributes=True) for r in rows]
