"""SmartDoc AI: ask questions about your own class records."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..db import DB
from ..deps import audit, portal_user
from ..schemas import AskIn
from ..services import nlq

router = APIRouter(prefix="/api/assistant")


@router.post("/ask")
def ask(body: AskIn, user: dict = Depends(portal_user), conn: sqlite3.Connection = DB):
    try:
        result = nlq.answer(conn, user["faculty_id"], body.prompt.strip())
    except nlq.NLQError as err:
        raise HTTPException(422, str(err)) from None
    audit(conn, user["faculty_id"], "AI_QUERY", detail={"question": body.prompt[:200], "sql": result["sql"]})
    return result
