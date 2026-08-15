# Architecture

## Overview

The system has three moving pieces. A **call runner** (`scripts/call_runner.py`)
uses the Twilio REST API to place an outbound call from our number to the
assessment's test line, pointing Twilio at a **bridge server**
(`app/server.py`) that we expose locally via ngrok. When Twilio connects, it
opens a bidirectional **Media Stream** (raw audio over WebSocket) to that
server. The bridge server forwards that audio, unmodified, into an **OpenAI
Realtime API** session configured with a scenario-specific "patient" persona,
and streams the Realtime API's spoken responses straight back to Twilio. The
Realtime API also emits transcription events for both sides of the
conversation (its own speech, and Whisper transcription of what it hears),
which the bridge server writes to a transcript file as the call happens.
After the call ends, the call runner downloads Twilio's recording and pairs
it with the transcript. A separate script then feeds every transcript to
Claude with a fixed rubric to draft candidate bug entries for manual review.

## Key design choices

**Speech-to-speech (OpenAI Realtime) instead of a manual STT → LLM → TTS
pipeline.** A chained pipeline adds two conversions and round-trip latency at
every turn, which shows up as unnatural pauses and worse turn-taking — exactly
what the evaluation criteria weight most heavily ("natural conversational
voice interaction," "sensible turn-taking"). The Realtime API handles voice
activity detection, barge-in, and response generation in one persistent
session, so pacing is close to a real phone call with far less glue code. The
tradeoff is less fine-grained control over intermediate text (we can't easily
inspect/modify what the model is "about to say" before it speaks), but for a
bot whose whole job is to *sound* like a real caller, that tradeoff is worth
it.

**No audio resampling in the bridge.** Twilio Media Streams use 8kHz mulaw
(`g711_ulaw`); OpenAI's Realtime API can be configured to accept and emit that
exact format. Passing base64 payloads straight through avoids a whole class of
audio-quality bugs (clipping, resampling artifacts) that would otherwise hurt
the "clear audio quality" criterion, and it keeps the bridge server small
enough to be easy to read.

**Scenario-as-system-prompt, not a hardcoded dialogue tree.** Each scenario
(`app/scenarios.py`) is a persona + goal + constraints written in natural
language, not a scripted turn sequence. This lets the bot actually react to
whatever the practice's agent says — including going off-script to push back
on wrong answers or handle unexpected turns — which produces the kind of
"testing our AI, be creative about finding its limits" behavior the challenge
asks for, rather than a benchmark runner that talks past the agent.

**Transcripts captured live from Realtime API events, not re-transcribed after
the fact.** Both sides' speech-to-text comes for free from the same session
(`response.audio_transcript.done` for the bot, and Whisper-based
`input_audio_transcription` for what it hears), so there's no separate
post-processing step that could drift from the actual audio, and transcripts
are available immediately even if the recording download fails.

**LLM-assisted bug drafting, human-reviewed.** `bug_analyzer.py` runs every
transcript against a fixed rubric to produce *candidate* bug entries, which
are then reviewed against the actual audio before going into the final
report. This was a deliberate choice to keep a human decision in the loop on
severity and phrasing rather than shipping raw model output as the report.

## Alternatives considered

- **Twilio `<Gather>`/text-based IVR simulation**: rejected — doesn't test
  actual voice quality/latency/turn-taking, which is the assessment's stated
  first-pass filter.
- **STT (Deepgram) → GPT-4 → TTS (ElevenLabs) pipeline**: more control over
  each stage and cheaper per-minute in some configurations, but meaningfully
  higher latency per turn and more integration surface area (three vendors
  instead of one) for a 6-hour-scoped project. Realtime API's single-session
  model was the better fit here.
- **Self-hosted deployment (Fly.io/Render) instead of ngrok**: more
  "production-grade," but the assessment explicitly says that's not what's
  being evaluated; ngrok is faster to stand up and tear down for a bounded
  test run.
