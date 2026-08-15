from pathlib import Path
import importlib.util
import sys
ROOT=Path(__file__).resolve().parents[1]
CALLS=ROOT / 'calls'
# import app.scenarios
spec=importlib.util.spec_from_file_location('app.scenarios', str(ROOT / 'app' / 'scenarios.py'))
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
SCENARIO_IDS=[s.id if hasattr(s,'id') else s for s in mod.SCENARIOS]

four=['interruption_barge_in','wrong_info_pushback','multiple_requests_one_call','mumbled_unclear_audio']

rows4=[]
rows12=[]
for sid in SCENARIO_IDS:
    # find latest transcript matching _<sid>_ in filename
    transcripts=sorted(CALLS.glob(f"*_{sid}_*.transcript.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    transcript_path=transcripts[0] if transcripts else None
    pcount=acount=0
    has_transcript=False
    if transcript_path and transcript_path.exists():
        txt=transcript_path.read_text(errors='replace')
        pcount=txt.count('PATIENT (bot):')
        acount=txt.count('AGENT (practice):')
        if pcount>=2 and acount>=2:
            has_transcript=True
    # mp3 existence: any mp3 filename containing the scenario id
    mp3s=list(CALLS.glob(f"*{sid}*.mp3"))
    has_mp3=bool(mp3s)
    rows12.append((sid,'YES' if has_transcript else 'NO','YES' if has_mp3 else 'NO', transcript_path.name if transcript_path else ''))
    if sid in four:
        rows4.append((sid,'SUCCESS' if has_transcript else 'FAILED', pcount+acount if has_transcript else 0, transcript_path.name if transcript_path else ''))

# print tables
print('Four-scenario retry results:')
print('scenario\tsuccess/fail\tnum_dialogue_lines\ttranscript')
for r in rows4:
    print(f'{r[0]}\t{r[1]}\t{r[2]}\t{r[3]}')

print('\nFull 12-scenario status:')
print('scenario\thas_transcript\thas_mp3')
for r in rows12:
    print(f'{r[0]}\t{r[1]}\t{r[2]}')
