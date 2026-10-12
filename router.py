import os
import json
import time
from typing import Any, Dict, List, Optional, Literal, Tuple
from builtins import isinstance as istype

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from anthropic import Anthropic

# ----------------------------
# Config
# ----------------------------
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_PRIMARY_MODEL = os.getenv("OLLAMA_PRIMARY_MODEL", "qwen2.5-coder:7b")
OLLAMA_FALLBACK_MODEL = os.getenv("OLLAMA_FALLBACK_MODEL", "llama3.1:8b")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-latest")

# Enable paid escalation (you can wire in real heuristics later)
ENABLE_ANTHROPIC_ESCALATION = os.getenv("ENABLE_ANTHROPIC_ESCALATION", "false").lower() in ("1", "true", "yes")

# Optional timeouts
OLLAMA_TIMEOUT_S = float(os.getenv("OLLAMA_TIMEOUT_S", "60"))
ANTHROPIC_TIMEOUT_S = float(os.getenv("ANTHROPIC_TIMEOUT_S", "60"))

# ----------------------------
# FastAPI
# ----------------------------
app = FastAPI(title="OpenAI-Compatible Multi-Provider Router", version="0.1.0")

# ----------------------------
# Utilities
# ----------------------------
def _nowMs() -> int: return int(time.time() * 1000)

def _extractTextFromMessages(messages: List[Dict[str, Any]]) -> Tuple[str, List[Dict[str, Any]]]:
    """
    Convert OpenAI messages[] into a plain text prompt plus keep structure.
    """
    kept = [{"role": m.get("role", "user"), "content": "".join(blk.get("text", "") if istype(blk, dict) else str(blk) for blk in m.get("content", "")) if istype(m.get("content", ""), list) else m.get("content", "")} for m in messages]
    promptParts = [f"{m['role'].upper()}: {m['content']}" for m in kept]
    return "\n".join(promptParts), kept

def _shouldEscalateToAnthropic(messages: List[Dict[str, Any]], model: Optional[str] = None, temperature: Optional[float] = None) -> bool:
    """
    Placeholder escalation policy.
    Replace with real heuristics later.
    """
    if not ENABLE_ANTHROPIC_ESCALATION: return False

    joined = " ".join((m.get("content") or "") for m in messages if istype(m, dict))
    keywords = ["architecture", "system design", "tradeoffs", "threat model", "security", "prove", "invariant", "edge cases", "refactor"]
    return any(k.lower() in joined.lower() for k in keywords)

def _openaiChatResponse(
    content: str,
    model: str,
    requestId: str,
    provider: str,
    promptTokens: Optional[int] = None,
    completionTokens: Optional[int] = None,
    totalTokens: Optional[int] = None
) -> Dict[str, Any]:
    # Minimal OpenAI-like response for chat/completions
    resp = {
        "id": f"chatcmpl-router-{requestId}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {},
        "x_router": {"provider": provider}
    }
    if promptTokens is not None or completionTokens is not None or totalTokens is not None:
        resp["usage"] = {
            "prompt_tokens": promptTokens,
            "completion_tokens": completionTokens,
            "total_tokens": totalTokens,
        }
    return resp

def _openaiResponsesResponse(content: str, model: str, requestId: str, provider: str) -> Dict[str, Any]:
    # Minimal OpenAI-like response for /v1/responses
    return {
        "id": f"resp-router-{requestId}",
        "object": "response",
        "created": int(time.time()),
        "model": model,
        "output": [
            {
                "id": f"out-{requestId}",
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": content}]
            }
        ],
        "x_router": {"provider": provider}
    }

# ----------------------------
# Backend calls
# ----------------------------
async def _callOllamaChat(messages: List[Dict[str, Any]], model: str, temperature: float, maxTokens: Optional[int]) -> str:
    """
    Uses Ollama's /api/chat endpoint (common in recent Ollama).
    If your Ollama differs, adjust this.
    """
    url = f"{OLLAMA_BASE_URL}/api/chat"
    payload = {
        "model": model,
        "messages": [{"role": m["role"], "content": m["content"]} for m in messages],
        "stream": False,
        "options": {k: v for k, v in {"temperature": temperature, "num_predict": maxTokens}.items() if v is not None},
    }

    async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT_S) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()

    return data["message"]["content"]

async def _callAnthropic(messages: List[Dict[str, Any]], model: str, temperature: float, maxTokens: Optional[int]) -> str:
    """
    Calls Anthropic using the official SDK.
    """
    if not ANTHROPIC_API_KEY: raise RuntimeError("ANTHROPIC_API_KEY not configured")

    client = Anthropic(api_key=ANTHROPIC_API_KEY)
    mapped = [{"role": m.get("role", "user") if m.get("role") in ("user", "assistant") else "user", "content": m.get("content", "")} for m in messages]

    resp = await client.messages.create(
        model=model,
        max_tokens=maxTokens or 1024,
        temperature=temperature if temperature is not None else 0.2,
        messages=mapped,
    )
    return "".join(getattr(blk, "text", blk.get("text", "") if istype(blk, dict) else "") for blk in resp.content if getattr(blk, "type", None) == "text" or (istype(blk, dict) and blk.get("type") == "text")).strip()

# ----------------------------
# Request models (partial)
# ----------------------------
class ChatCompletionsRequest(BaseModel):
    model: Optional[str] = None
    messages: List[Dict[str, Any]]
    temperature: Optional[float] = 0.2
    max_tokens: Optional[int] = None

class ResponsesRequest(BaseModel):
    model: Optional[str] = None
    input: Any = None
    temperature: Optional[float] = 0.2
    max_output_tokens: Optional[int] = None

# ----------------------------
# /v1/chat/completions
# ----------------------------
@app.post("/v1/chat/completions")
async def chat_completions(req: Request, body: ChatCompletionsRequest):
    requestId = str(_nowMs())
    payload = body.model_dump()
    messages = payload.get("messages", [])
    temp = payload.get("temperature") if payload.get("temperature") is not None else 0.2
    maxTokens = payload.get("max_tokens")
    useAnth = _shouldEscalateToAnthropic(messages=messages, model=payload.get("model"), temperature=temp)

    if useAnth:
        try:
            content = await _callAnthropic(messages=messages, model=ANTHROPIC_MODEL, temperature=temp, maxTokens=maxTokens)
            return JSONResponse(_openaiChatResponse(content=content, model=ANTHROPIC_MODEL, requestId=requestId, provider="anthropic"))
        except Exception: pass

    try:
        content = await _callOllamaChat(messages=messages, model=OLLAMA_PRIMARY_MODEL, temperature=temp, maxTokens=maxTokens)
        return JSONResponse(_openaiChatResponse(content=content, model=OLLAMA_PRIMARY_MODEL, requestId=requestId, provider="ollama"))
    except Exception:
        content = await _callOllamaChat(messages=messages, model=OLLAMA_FALLBACK_MODEL, temperature=temp, maxTokens=maxTokens)
        return JSONResponse(_openaiChatResponse(content=content, model=OLLAMA_FALLBACK_MODEL, requestId=requestId, provider="ollama"))

# ----------------------------
# /v1/responses
# ----------------------------
def _parseResponsesInputToMessages(inputObj: Any) -> List[Dict[str, Any]]:
    """
    Attempts to interpret common /v1/responses payload shapes.
    """
    if inputObj is None: return [{"role": "user", "content": ""}]
    if istype(inputObj, str): return [{"role": "user", "content": inputObj}]
    if istype(inputObj, dict):
        if "messages" in inputObj and istype(inputObj["messages"], list): return inputObj["messages"]
        return [{"role": "user", "content": json.dumps(inputObj)}]

    if istype(inputObj, list):
        messages = []
        for item in inputObj:
            if istype(item, dict):
                role = item.get("role", "user")
                content = item.get("content", "")
                if istype(content, list):
                    content = "".join(str(blk.get("text", "")) for blk in content if istype(blk, dict) and ("text" in blk or blk.get("type") == "output_text"))
                if not content: content = item.get("text", "")
                messages.append({"role": role, "content": content})
            else:
                messages.append({"role": "user", "content": str(item)})
        return messages
    return [{"role": "user", "content": str(inputObj)}]

@app.post("/v1/responses")
async def responses(req: Request, body: ResponsesRequest):
    requestId = str(_nowMs())
    payload = body.model_dump()
    temp = payload.get("temperature") if payload.get("temperature") is not None else 0.2
    maxTokens = payload.get("max_output_tokens")
    messages = _parseResponsesInputToMessages(payload.get("input"))
    useAnth = _shouldEscalateToAnthropic(messages=messages, model=payload.get("model"), temperature=temp)

    if useAnth:
        try:
            content = await _callAnthropic(messages=messages, model=ANTHROPIC_MODEL, temperature=temp, maxTokens=maxTokens)
            return JSONResponse(_openaiResponsesResponse(content=content, model=ANTHROPIC_MODEL, requestId=requestId, provider="anthropic"))
        except Exception: pass

    try:
        content = await _callOllamaChat(messages=messages, model=OLLAMA_PRIMARY_MODEL, temperature=temp, maxTokens=maxTokens)
        return JSONResponse(_openaiResponsesResponse(content=content, model=OLLAMA_PRIMARY_MODEL, requestId=requestId, provider="ollama"))
    except Exception:
        content = await _callOllamaChat(messages=messages, model=OLLAMA_FALLBACK_MODEL, temperature=temp, maxTokens=maxTokens)
        return JSONResponse(_openaiResponsesResponse(content=content, model=OLLAMA_FALLBACK_MODEL, requestId=requestId, provider="ollama"))