"""
Reads every transcript in /calls and asks Claude to draft candidate bug-report
entries against a fixed rubric. This is a DRAFTING aid, not a final report —
review and edit its output by hand (listen to the actual audio for anything
flagged as high-severity) before putting it in bug_report.md.

Usage:
    python scripts/bug_analyzer.py > calls/bug_report_draft.md
"""

import glob
import os

import anthropic
from dotenv import load_dotenv

load_dotenv()

CALLS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "calls")

RUBRIC = """
You are reviewing a transcript of a phone call between a simulated patient
(labeled "PATIENT (bot)") and a medical practice's AI phone agent (labeled
"AGENT (practice)"). Find concrete issues with the AGENT's behavior only.

Look specifically for:
- Factual/logical errors (e.g. confirming an appointment on a day the office
  is closed, wrong hours, wrong address, contradicting itself)
- Failure to ask for necessary info before acting (e.g. booking without
  confirming identity/insurance when it should)
- Poor handling of interruptions, unclear requests, or topic switches
  (ignoring the caller, looping, losing earlier context)
- Failure to push back on or clarify an impossible/nonsensical request
- Awkward or unhelpful responses that a real patient would find frustrating
- Anything the agent claimed to do but likely didn't (e.g. "I've sent that"
  with no real mechanism)

For each issue found, output in this exact format:

### Bug: <short title>
- **Severity**: High / Medium / Low
- **Call**: <filename>
- **Timestamp/quote**: <approx time or quoted line from transcript>
- **What happened**: <1-3 sentences>
- **Why it's a problem**: <1-2 sentences>

If a transcript has no real issues, write "No significant issues found in
<filename>." and move on. Do not invent issues that aren't supported by the
transcript text. Be concrete, not nitpicky about phrasing/tone alone.
"""


def load_transcripts():
    paths = sorted(glob.glob(os.path.join(CALLS_DIR, "*.transcript.txt")))
    docs = []
    for p in paths:
        with open(p) as f:
            docs.append((os.path.basename(p), f.read()))
    return docs


def main():
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    docs = load_transcripts()
    if not docs:
        print("No transcripts found in /calls. Run some calls first.")
        return

    print("# Draft Bug Report (auto-generated, REVIEW BEFORE SUBMITTING)\n")

    for filename, content in docs:
        prompt = f"{RUBRIC}\n\nFilename: {filename}\n\nTranscript:\n{content}"
        response = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1200,
            messages=[{"role": "user", "content": prompt}],
        )
        text = "".join(block.text for block in response.content if block.type == "text")
        print(text)
        print("\n---\n")


if __name__ == "__main__":
    main()
