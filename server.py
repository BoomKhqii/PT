# Literal limits a field to a fixed set of accepted string values.
from typing import Literal
from time import perf_counter

from fastapi import FastAPI
from pydantic import BaseModel, Field

# Reuse PT's existing inference/memory logic from main.py.
from main import builder
# These speech imports belong to the unreachable block below the first return.
from main import speak

from piper import PiperVoice
from pathlib import Path

from concurrent.futures import ThreadPoolExecutor # For running the trigger in a separate thread

from apps.desktop.idle_contract import (
    ExtractionError, Recording, build_idle_input, normalize_result, parse_result, source_lines,
)
from fastapi import FastAPI, HTTPException

from langchain_core.messages import AIMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import MessagesState, StateGraph, START, END
from langchain_core.runnables import RunnableConfig

from contextlib import asynccontextmanager
from main import builder, checkpoint_path

@asynccontextmanager
async def lifespan(app: FastAPI): # attaching the checkpointer to the app state so it can be accessed in the chat endpoint
    with SqliteSaver.from_conn_string(str(checkpoint_path)) as checkpointer:
        app.state.graph = builder.compile(checkpointer=checkpointer)
        yield

app = FastAPI(lifespan=lifespan)

# Keep passive extraction separate from conversation history.
idle_graph = builder.compile()

def validate_idle_result(content, lines):
    return normalize_result(parse_result(content), lines)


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
    
    thread_id: str
    meeting_id: str | None = None
    recording: Recording | None = None
    extraction_attempt: int = Field(default=1, ge=1, le=3, strict=True)

@app.post("/chat")
# Register chat() as the handler for HTTP POST requests to /chat.
# The JSON fields become attributes of the validated ChatRequest object.
def chat(request: ChatRequest):

    state = {
        "messages": [
            {"role": "user", "content": request.message}
        ],
        "ui_commands": [],
        "tool_rounds": 0,
    }

    pt_config = {
        "configurable": {
            "thread_id": request.thread_id,
            "agent": request.agent,
            "listening": request.listening,
            "desktop_context": request.desktop_context,
        }
    }

    idle_extraction_config = {
        "configurable": {
            "thread_id": request.thread_id,
            "agent": "idle",
            "listening": request.listening,
            "desktop_context": request.desktop_context,
        }
    }

    with ThreadPoolExecutor(max_workers=3) as worker:
        if request.agent != "idle":
            main_job = worker.submit(
                app.state.graph.invoke,
                state,
                pt_config,
            )
            
            result_main = main_job.result()

            response = {
                "reply": result_main["messages"][-1].content,
                "commands": result_main.get("ui_commands", []),
            }

            return response

        if request.agent == "idle":
            lines = source_lines(request.message)
            recording = request.recording.model_dump() if request.recording else None
            state["messages"][0]["content"] = build_idle_input(
                lines, request.meeting_id, recording, request.extraction_attempt
            )
            idle_job = worker.submit(
                idle_graph.invoke,
                state,
                idle_extraction_config,
            )

            try:
                result_idle = idle_job.result()
                idle_content = result_idle["messages"][-1].content
                extracted = validate_idle_result(idle_content, lines)

            except Exception as error:
                reason = str(error) if isinstance(error, ExtractionError) else type(error).__name__
                print(f"Idle extraction rejected: {reason}")
                raise HTTPException(status_code=502, detail={"idle_error": reason}) from None

            return {"idle": extracted}

