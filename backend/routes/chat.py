import logging
import time
from typing import Any, Dict, List, Optional
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

from services import conversation_service

logger = logging.getLogger("techbot.chat")
router = APIRouter(tags=["chat"])

# Conversation memory: session_id -> info about that chat (RAM for now).
# Stage 3 moves this into SQLite.
sessions: Dict[str, dict] = {}


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    reply: str
    products: List[Dict[str, Any]] = []
    options: List[str] = []          # quick-reply buttons
    follow_up: Optional[str] = None  # extra bubble shown after the product cards
    session_id: str
    intent: str
    source: str = "rules"            # "gemini", "rules" or "buttons"


def get_session(session_id: str) -> dict:
    if session_id not in sessions:
        sessions[session_id] = conversation_service.new_session()
    return sessions[session_id]


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    started = time.time()
    session_id = request.session_id or str(uuid4())
    session = get_session(session_id)
    message = request.message.strip()

    try:
        result = conversation_service.handle_turn(message, session)
    except Exception:
        logger.exception("Chat flow crashed")
        result = {
            "intent": "error",
            "reply": "Sorry, something went wrong on my side. Please try again or tap Start over.",
            "products": [],
            "options": ["Start over"],
            "follow_up": None,
            "source": "rules",
        }

    session["history"].append({"role": "user", "content": message})
    session["history"].append({"role": "assistant", "content": result["reply"]})
    session["history"] = session["history"][-20:]

    print(f"[timing] total reply took {time.time() - started:.1f} s")
    print(f"[chat] source={result['source']} intent={result['intent']}")

    return ChatResponse(session_id=session_id, **result)
