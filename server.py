# Literal limits a field to a fixed set of accepted string values.
from typing import Literal
from time import perf_counter

from fastapi import FastAPI
from pydantic import BaseModel

# Reuse PT's existing inference/memory logic from main.py.
from main import builder
# These speech imports belong to the unreachable block below the first return.
from main import speak

from piper import PiperVoice
from pathlib import Path

# FastAPI discovers this application when running "fastapi dev server.py".
app = FastAPI()

# Compile once when server.py is imported.
graph = builder.compile()

class ChatRequest(BaseModel):
    # Validate incoming JSON and restrict agent names before calling PT.
    # FastAPI uses this model to parse the POST body. Missing required fields or
    # invalid types/agent names produce a validation response before chat() runs.
    # message is required; the other fields take these defaults when omitted.
    message: str
    
    # Whether the orb's microphone was active just before sending this request.
    listening: bool = False
    
    # A coarse Windows hint supplied by the orb's listening_context() function.
    desktop_context: Literal["unknown", "youtube", "direct3d_fullscreen"] = "unknown"
    
    # The specialist selected in the orb's agent menu.
    agent: Literal["general", "personal", "academic", "trading", "idle"] = "general"

    wasIdle: bool = False # if Agent is general but wasIdle is true ->  Process raw text and reply to user query concurrently


@app.post("/chat")
# Register chat() as the handler for HTTP POST requests to /chat.
# The JSON fields become attributes of the validated ChatRequest object.
def chat(request: ChatRequest):

    if request.agent != "idle":
        if request.wasIdle:
            return { "reply": "None", "commands": [] } # missing block

        result = graph.invoke(
            {
                "messages": [
                    {"role": "user", "content": request.message}
                ],
                "ui_commands": [],
                "tool_rounds": 0,
            },
            {
                "configurable": {
                    "agent": request.agent,
                    "listening": request.listening,
                    "desktop_context": request.desktop_context,
                }
            },
        )

        request.wasIdle = False

        return {
            "reply": result["messages"][-1].content,
            "commands": result.get("ui_commands", []),
        }