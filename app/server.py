"""
Bridge server.

Two responsibilities:
1. GET/POST /twiml/{scenario_id} — returns TwiML telling Twilio to open a
   Media Stream back to this server's /media-stream/{scenario_id} websocket.
2. WS /media-stream/{scenario_id} — the actual audio bridge: Twilio <-> OpenAI
   Realtime. Also writes the transcript file as the call happens.

Run with: uvicorn app.server:app --port 8000
(Expose it publicly with ngrok; see README.)
"""

import base64
import json
import os
import uuid
from datetime import datetime

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse

from app.scenarios import get_scenario
from app.realtime_session import RealtimeSession

load_dotenv()

app = FastAPI()

CALLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "calls")
os.makedirs(CALLS_DIR, exist_ok=True)


@app.api_route("/twiml/{scenario_id}", methods=["GET", "POST"])
async def twiml(scenario_id: str):
    # Validates the scenario exists before Twilio commits to the stream.
    get_scenario(scenario_id)
    public_base = os.environ["PUBLIC_BASE_URL"].replace("https://", "").replace("http://", "")
    stream_url = f"wss://{public_base}/media-stream/{scenario_id}"
    twiml_body = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <Stream url="{stream_url}" />
  </Connect>
</Response>"""
    return PlainTextResponse(content=twiml_body, media_type="text/xml")


@app.websocket("/media-stream/{scenario_id}")
async def media_stream(websocket: WebSocket, scenario_id: str):
    await websocket.accept()
    scenario = get_scenario(scenario_id)

    call_uid = uuid.uuid4().hex[:8]
    date_str = datetime.now().strftime("%Y%m%d-%H%M%S")
    transcript_path = os.path.join(
        CALLS_DIR, f"{date_str}_{scenario.id}_{call_uid}.transcript.txt"
    )
    with open(transcript_path, "w") as f:
        f.write(f"Scenario: {scenario.id} ({scenario.category})\n")
        f.write(f"Description: {scenario.description}\n")
        f.write(f"Started: {datetime.now().isoformat()}\n")
        f.write("-" * 60 + "\n")

    session = RealtimeSession(scenario, call_sid="pending", transcript_path=transcript_path)
    await session.connect()

    stream_sid_holder = {"sid": None}

    async def send_audio_to_twilio(mulaw_b64: str):
        if stream_sid_holder["sid"] is None:
            return
        await websocket.send_text(json.dumps({
            "event": "media",
            "streamSid": stream_sid_holder["sid"],
            "media": {"payload": mulaw_b64},
        }))

    import asyncio
    receive_task = asyncio.create_task(session.receive_loop(send_audio_to_twilio))

    try:
        while True:
            raw = await websocket.receive_text()
            msg = json.loads(raw)
            event = msg.get("event")

            if event == "start":
                stream_sid_holder["sid"] = msg["start"]["streamSid"]
                call_sid = msg["start"].get("callSid", "unknown")
                session.call_sid = call_sid
                # Rename the transcript file to include the CallSid so the
                # call-runner script can later match it to the downloaded
                # recording (which is keyed by CallSid via Twilio's API).
                new_path = os.path.join(
                    CALLS_DIR, f"{date_str}_{scenario.id}_{call_sid}.transcript.txt"
                )
                os.rename(transcript_path, new_path)
                transcript_path = new_path
                session.transcript_path = new_path

            elif event == "media":
                payload = msg["media"]["payload"]  # base64 mulaw from Twilio
                await session.push_caller_audio(payload)

            elif event == "stop":
                break

    except WebSocketDisconnect:
        pass
    finally:
        receive_task.cancel()
        await session.close()
        with open(transcript_path, "a") as f:
            f.write("-" * 60 + "\n")
            f.write(f"Ended: {datetime.now().isoformat()}\n")


@app.get("/health")
async def health():
    return {"status": "ok"}
