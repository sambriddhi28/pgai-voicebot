"""
Places one outbound call for a given scenario, waits for it to finish, then
downloads the Twilio call recording into /calls, matched to the transcript
file the bridge server wrote (both keyed by CallSid).

Usage:
    python scripts/call_runner.py simple_scheduling
    python scripts/call_runner.py --all          # run every scenario back to back
"""

import argparse
import glob
import os
import sys
import time

import httpx
from dotenv import load_dotenv
from twilio.rest import Client

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.scenarios import SCENARIOS, get_scenario  # noqa: E402

load_dotenv()

CALLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "calls")
os.makedirs(CALLS_DIR, exist_ok=True)

POLL_INTERVAL_SEC = 5
MAX_WAIT_SEC = 6 * 60  # bail out after 6 minutes regardless


def place_call(client: Client, scenario_id: str) -> str:
    get_scenario(scenario_id)  # raises if invalid, fail fast
    base = os.environ["PUBLIC_BASE_URL"].rstrip("/")
    call = client.calls.create(
        to=os.environ["TARGET_NUMBER"],
        from_=os.environ["TWILIO_CALLER_NUMBER"],
        url=f"{base}/twiml/{scenario_id}",
        record=True,
        recording_channels="dual",
    )
    print(f"[{scenario_id}] Call placed. CallSid={call.sid}")
    return call.sid


def wait_for_completion(client: Client, call_sid: str) -> str:
    waited = 0
    while waited < MAX_WAIT_SEC:
        call = client.calls(call_sid).fetch()
        if call.status in ("completed", "busy", "failed", "no-answer", "canceled"):
            print(f"[{call_sid}] Final status: {call.status}")
            return call.status
        time.sleep(POLL_INTERVAL_SEC)
        waited += POLL_INTERVAL_SEC
    print(f"[{call_sid}] Timed out waiting for completion.")
    return "timeout"


def download_recording(client: Client, call_sid: str, scenario_id: str):
    recordings = []
    for attempt in range(3):
        recordings = list(client.recordings.list(call_sid=call_sid))
        if recordings:
            break
        print(f"[{call_sid}] No recording yet; retrying in 5s ({attempt + 1}/3)")
        time.sleep(5)

    if not recordings:
        print(f"[{call_sid}] No recording found (call may have failed/no-answer).")
        return

    recording = recordings[0]
    account_sid = os.environ["TWILIO_ACCOUNT_SID"]
    auth_token = os.environ["TWILIO_AUTH_TOKEN"]
    mp3_url = f"https://api.twilio.com{recording.uri.replace('.json', '.mp3')}"

    resp = httpx.get(mp3_url, auth=(account_sid, auth_token), follow_redirects=True)
    resp.raise_for_status()

    # Find the matching transcript file (same CallSid) to name the audio consistently.
    matches = glob.glob(os.path.join(CALLS_DIR, f"*_{scenario_id}_{call_sid}.transcript.txt"))
    if matches:
        base_name = os.path.basename(matches[0]).replace(".transcript.txt", "")
    else:
        base_name = f"{scenario_id}_{call_sid}"

    out_path = os.path.join(CALLS_DIR, f"{base_name}.mp3")
    with open(out_path, "wb") as f:
        f.write(resp.content)
    print(f"[{call_sid}] Saved recording -> {out_path}")


def run_one(client: Client, scenario_id: str):
    call_sid = place_call(client, scenario_id)
    status = wait_for_completion(client, call_sid)
    if status in {"completed", "busy", "failed", "no-answer", "canceled", "timeout"}:
        # Some calls still need a moment to finalize the recording even after Twilio marks them complete.
        time.sleep(8)
        download_recording(client, call_sid, scenario_id)
    else:
        print(f"[{scenario_id}] Skipping recording download; call did not reach a terminal state.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario_id", nargs="?", help="Scenario id to run")
    parser.add_argument("--all", action="store_true", help="Run every defined scenario")
    parser.add_argument("--list", action="store_true", help="List available scenario ids")
    args = parser.parse_args()

    if args.list:
        for s in SCENARIOS:
            print(f"{s.id:28s} [{s.category}] {s.description}")
        return

    client = Client(os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"])

    if args.all:
        for s in SCENARIOS:
            run_one(client, s.id)
            time.sleep(3)
    elif args.scenario_id:
        run_one(client, args.scenario_id)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
