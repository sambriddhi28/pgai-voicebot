"""
Wraps a single OpenAI Realtime API session for one phone call.

Audio format note: Twilio Media Streams send/receive base64-encoded mulaw
(g711_ulaw) audio at 8kHz. OpenAI's Realtime API can be configured to speak
that exact same format directly, so we do zero audio conversion -- we just
pass base64 payloads straight through in both directions. This keeps the
bridge simple and avoids latency/quality loss from resampling.
"""

import asyncio
import json
import os
import time
from datetime import datetime, timezone

import websockets

OPENAI_REALTIME_URL = "wss://api.openai.com/v1/realtime"


class RealtimeSession:
    def __init__(self, scenario, call_sid: str, transcript_path: str):
        self.scenario = scenario
        self.call_sid = call_sid
        self.transcript_path = transcript_path
        self.ws = None
        self.transcript_lines: list[str] = []
        self._closed = False

    async def connect(self):
        # GA Realtime API model. "gpt-realtime" is the base GA model; you can
        # also pin a specific point release like "gpt-realtime-2.1" if your
        # account has access.
        model = os.environ.get("OPENAI_REALTIME_MODEL", "gpt-realtime")
        api_key = os.environ["OPENAI_API_KEY"]
        url = f"{OPENAI_REALTIME_URL}?model={model}"
        # NOTE: as of the May 2026 GA release, the "OpenAI-Beta: realtime=v1"
        # header is no longer sent -- including it (or connecting to the old
        # beta shape) now gets rejected with error code
        # "beta_api_shape_disabled".
        self.ws = await websockets.connect(
            url,
            extra_headers={
                "Authorization": f"Bearer {api_key}",
            },
            max_size=None,
        )
        await self._configure_session()
        # Kick the bot off -- it should be the one to speak first since it "answered"
        # the call, matching how a real caller starts talking once connected.
        await self.ws.send(json.dumps({"type": "response.create"}))

    async def _configure_session(self):
        # GA session shape: session.type is required, output audio config
        # moved under session.audio.output, input config (format, VAD,
        # transcription) moved under session.audio.input. Audio format uses
        # "audio/pcmu" for 8kHz G.711 mu-law -- the exact format Twilio Media
        # Streams use, so no resampling is needed anywhere in the bridge.
        session_update = {
            "type": "session.update",
            "session": {
                "type": "realtime",
                "output_modalities": ["audio"],
                "instructions": self.scenario.instructions,
                "audio": {
                    "input": {
                        "format": {"type": "audio/pcmu"},
                        "transcription": {"model": "whisper-1"},
                        "turn_detection": {
                            "type": "server_vad",
                            "threshold": 0.5,
                            "prefix_padding_ms": 300,
                            "silence_duration_ms": 500,
                        },
                    },
                    "output": {
                        "format": {"type": "audio/pcmu"},
                        "voice": os.environ.get("OPENAI_VOICE", "alloy"),
                    },
                },
            },
        }
        await self.ws.send(json.dumps(session_update))

    def _log(self, speaker: str, text: str):
        ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
        line = f"[{ts}] {speaker}: {text.strip()}"
        self.transcript_lines.append(line)
        # flush progressively so a crash mid-call doesn't lose everything
        with open(self.transcript_path, "a") as f:
            f.write(line + "\n")

    async def push_caller_audio(self, mulaw_b64: str):
        """Audio from Twilio (the practice's AI agent speaking) -> OpenAI input."""
        if self._closed:
            return
        await self.ws.send(json.dumps({
            "type": "input_audio_buffer.append",
            "audio": mulaw_b64,
        }))

    async def receive_loop(self, on_bot_audio):
        """Consume events from OpenAI and forward outbound audio to Twilio via callback."""
        try:
            async for raw in self.ws:
                event = json.loads(raw)
                etype = event.get("type")

                if etype == "response.output_audio.delta":
                    await on_bot_audio(event["delta"])  # base64 mulaw chunk

                elif etype == "response.output_audio_transcript.done":
                    # what OUR bot (the simulated patient) said
                    self._log("PATIENT (bot)", event.get("transcript", ""))

                elif etype == "conversation.item.input_audio_transcription.completed":
                    # what the OTHER side (practice's AI agent) said
                    self._log("AGENT (practice)", event.get("transcript", ""))

                elif etype == "error":
                    self._log("SYSTEM/ERROR", json.dumps(event))

        except websockets.exceptions.ConnectionClosed:
            pass

    async def close(self):
        self._closed = True
        if self.ws:
            await self.ws.close()