# PGAI Voice Bot Challenge — Submission

An automated "patient" voice bot that calls Pretty Good AI's test line
(`+1-805-439-8008`), holds a natural spoken conversation across a set of
scheduling/refill/info/edge-case scenarios, records + transcribes each call,
and drafts a bug report from what it finds.

See [`ARCHITECTURE.md`](./ARCHITECTURE.md) for design rationale.

## Stack

- **Telephony**: Twilio Programmable Voice (outbound calls + Media Streams + call recording)
- **Patient voice**: OpenAI Realtime API (speech-to-speech, `g711_ulaw` audio — same
  format Twilio uses, so no resampling in the bridge)
- **Bridge server**: FastAPI + WebSockets
- **Bug drafting**: Claude (Anthropic API), reviewing transcripts against a fixed rubric

## Prerequisites

- Python 3.10+
- A Twilio account with a purchased phone number (used as the *only* caller
  number for every test call — required by the assessment)
- OpenAI API key with Realtime API access
- Anthropic API key (only needed for the optional bug-drafting script)
- [ngrok](https://ngrok.com/) (free account) to expose the local bridge server

## Setup

```bash
git clone <this-repo>
cd pgai-voicebot
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# fill in .env with your Twilio SID/token/number, OpenAI key, Anthropic key
```

Start ngrok pointed at the bridge server's port:

```bash
ngrok http 8000
```

Copy the `https://xxxx.ngrok-free.app` URL ngrok gives you into `PUBLIC_BASE_URL`
in `.env` (no trailing slash).

## Running

**1. Start the bridge server** (keep this running in one terminal):

```bash
uvicorn app.server:app --port 8000
```

**2. Place calls**, one scenario at a time or all at once (in a second terminal):

```bash
python scripts/call_runner.py --list                 # see all scenario ids
python scripts/call_runner.py simple_scheduling       # run one
python scripts/call_runner.py --all                   # run every scenario, back to back
```

Each call places a real outbound call to `+1-805-439-8008` from your Twilio
number, streams audio live to/from the OpenAI Realtime "patient", waits for
the call to finish, and downloads the recording. Outputs land in `/calls`:

```
calls/
  20260101-120500_simple_scheduling_CAxxxxxxxx.transcript.txt
  20260101-120500_simple_scheduling_CAxxxxxxxx.mp3
  ...
```

**3. Draft the bug report** from the collected transcripts:

```bash
python scripts/bug_analyzer.py > calls/bug_report_draft.md
```

Review the draft by hand — listen to the audio for anything flagged, edit
wording, drop nitpicks, keep what's real — then finalize as `bug_report.md`.

## Notes

- `record=True` with `recording_channels="dual"` is used so agent/patient
  audio can be separated later if needed for finer analysis.
- If a call fails to connect (no-answer/busy/failed), `call_runner.py` skips
  the recording download and logs the status — rerun that scenario.
- All calls use the single Twilio number configured in `TWILIO_CALLER_NUMBER`,
  per the assessment's requirement.
