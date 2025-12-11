
from fastapi import FastAPI, Depends
from pydantic import BaseModel
from agent import security_agent
from tools import start_call_log, get_call_log
from auth import verify_jwt
from langchain_core.messages import HumanMessage, AIMessage
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
import logging
import json
from pathlib import Path
from datetime import datetime
from typing import Optional

# Configure logging for debug statements
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)
logger.debug("Starting AI Security Assistant backend")

class HistoryItem(BaseModel):
    role: str
    text: str


class Prompt(BaseModel):
    message: str
    history: list[HistoryItem] | None = None

app = FastAPI()


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/api/ai-assistant")
async def ai_assistant(payload: Prompt, user=Depends(verify_jwt)):
    logger.debug(f"Received request from user: {user}")
    logger.debug(f"Payload message: {payload.message}")

    # Build message list (include history if provided) then invoke the agent.
    # The agent may return:
    # - an async generator / async iterator (streaming chunks)
    # - a sync iterable of chunks
    # - a single response object / string
    messages_for_agent = []
    # include history if present, but trim to the last 5 user-assistant turns (approx last 10 messages)
    try:
        if payload.history:
            # keep only the last 10 messages (or last 5 turns)
            trimmed = payload.history[-10:]
            for h in trimmed:
                if h.role and h.role.lower() == 'assistant':
                    messages_for_agent.append(AIMessage(content=h.text))
                else:
                    messages_for_agent.append(HumanMessage(content=h.text))
    except Exception:
        # fallback: ignore malformed history
        logger.debug("Malformed history; skipping")

    # add the current user message at the end
    messages_for_agent.append(HumanMessage(content=payload.message))

    # premodel hook: you could modify messages_for_agent here before invoking the agent
    # e.g., system prompt insertion, filtering, or salience boosting
    # Example (no-op placeholder):
    # messages_for_agent.insert(0, HumanMessage(content="[context curated by premodel hook]"))

    response = security_agent.invoke({
        "messages": messages_for_agent
    })

    logger.debug(f"Agent response (raw): {response}")

    async def stream_generator():
        # If the response is an async iterator/generator, stream from it
        try:
            def _extract_text(item):
                # Prefer common keys used for text content
                if item is None:
                    return ""
                if isinstance(item, (str, bytes)):
                    return item if isinstance(item, str) else item.decode('utf-8', errors='replace')
                if isinstance(item, dict):
                    # common fields: 'output', 'text', 'response', 'content'
                    for k in ("output", "text", "response", "content", "message"):
                        if k in item and item[k] is not None:
                            val = item[k]
                            return val if isinstance(val, str) else str(val)
                    # sometimes nested under 'choices' or 'messages'
                    if "choices" in item and isinstance(item["choices"], (list, tuple)) and len(item["choices"]):
                        c = item["choices"][0]
                        return _extract_text(c)
                    if "messages" in item and isinstance(item["messages"], (list, tuple)) and len(item["messages"]):
                        m = item["messages"][0]
                        return _extract_text(m)
                    return str(item)
                # Fallback
                return str(item)

            if hasattr(response, "__aiter__"):
                async for chunk in response:
                    text = _extract_text(chunk)
                    logger.debug(f"Streaming chunk (async): {text}")
                    yield text
                return

            # If it's a sync iterator (but not a plain string/bytes), iterate
            if hasattr(response, "__iter__") and not isinstance(response, (str, bytes, dict)):
                for chunk in response:
                    text = _extract_text(chunk)
                    logger.debug(f"Streaming chunk (sync): {text}")
                    yield text
                return

            # Fallback: single value (string, dict, etc.) — send as one chunk
            single = response
            # If it's a dict or has a `.content` attribute, try to extract a string
            text = _extract_text(single)

            logger.debug(f"Streaming single response chunk: {text}")
            yield text
        except Exception as exc:
            logger.exception("Error while streaming response")
            yield f"\n[stream error] {exc}"

    # Return a streaming response. Frontend can consume incrementally.
    return StreamingResponse(stream_generator(), media_type="text/plain")


@app.post("/api/ai-assistant/json")
async def ai_assistant_json(payload: Prompt, user=Depends(verify_jwt)):
    """Invoke the agent synchronously and return structured JSON with tool-call trace.

    This endpoint is useful for testing tool-calling behavior: it returns the assistant
    output and a `tool_calls` array describing which tools were invoked and their outputs.
    """
    logger.debug(f"JSON request from user: {user}")
    logger.debug(f"Payload message: {payload.message}")

    # Start per-request call log
    start_call_log()

    messages_for_agent = []
    try:
        if payload.history:
            trimmed = payload.history[-10:]
            for h in trimmed:
                if h.role and h.role.lower() == 'assistant':
                    messages_for_agent.append(AIMessage(content=h.text))
                else:
                    messages_for_agent.append(HumanMessage(content=h.text))
    except Exception:
        logger.debug("Malformed history; skipping")

    messages_for_agent.append(HumanMessage(content=payload.message))

    # Invoke the agent — agent may be async/streaming; collect fully into a string
    assistant_acc = ""
    try:
        response = security_agent.invoke({"messages": messages_for_agent})

        # reuse the extractor logic from the streaming generator above
        def _extract_text(item):
            if item is None:
                return ""
            if isinstance(item, (str, bytes)):
                return item if isinstance(item, str) else item.decode('utf-8', errors='replace')
            if isinstance(item, dict):
                for k in ("output", "text", "response", "content", "message"):
                    if k in item and item[k] is not None:
                        val = item[k]
                        return val if isinstance(val, str) else str(val)
                if "choices" in item and isinstance(item["choices"], (list, tuple)) and len(item["choices"]):
                    c = item["choices"][0]
                    return _extract_text(c)
                if "messages" in item and isinstance(item["messages"], (list, tuple)) and len(item["messages"]):
                    m = item["messages"][0]
                    return _extract_text(m)
                return str(item)
            return str(item)

        # async iterator
        if hasattr(response, "__aiter__"):
            async for chunk in response:
                assistant_acc += _extract_text(chunk)
        elif hasattr(response, "__iter__") and not isinstance(response, (str, bytes, dict)):
            for chunk in response:
                assistant_acc += _extract_text(chunk)
        else:
            assistant_acc = _extract_text(response)

    except Exception as exc:
        logger.exception("Agent invocation failed")
        return {"ok": False, "error": str(exc)}

    # gather tool call log
    try:
        tool_calls = get_call_log()
    except Exception:
        tool_calls = []

    logger.debug(f"Assistant output (collected): {assistant_acc}")
    logger.debug(f"Tool calls: {tool_calls}")

    return {"ok": True, "assistant": assistant_acc, "tool_calls": tool_calls}


class FeedbackPayload(BaseModel):
    feedback: str
    question: Optional[str] = None
    response: Optional[str] = None


@app.post("/api/feedback")
async def submit_feedback(payload: FeedbackPayload, user=Depends(verify_jwt)):
    """Store user feedback (up/down) with optional question and response text.

    Appends a JSON line to `backend/feedback.jsonl` with timestamp and user info.
    """
    try:
        user_serializable = user
        try:
            json.dumps(user_serializable)
        except Exception:
            user_serializable = str(user)

        entry = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "user": user_serializable,
            "feedback": payload.feedback,
            "question": payload.question,
            "response": payload.response,
        }

        store_path = Path(__file__).resolve().parent / "feedback.jsonl"
        with open(store_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")

        logger.debug(f"Stored feedback: {entry}")
        return {"ok": True}
    except Exception as exc:
        logger.exception("Failed to store feedback")
        return {"ok": False, "error": str(exc)}