import os,glob,re,sys,time,subprocess
from dotenv import load_dotenv
from twilio.rest import Client
import httpx

load_dotenv()
ROOT=os.path.dirname(os.path.dirname(__file__))
CALLS_DIR=os.path.join(ROOT,'calls')
PY=sys.executable

# Helper to find transcripts with real dialogue
transcripts=sorted(glob.glob(os.path.join(CALLS_DIR,'*.transcript.txt')))
success_transcripts=[]
for t in transcripts:
    with open(t,'r',encoding='utf-8',errors='replace') as f:
        txt=f.read()
    if 'PATIENT (bot):' in txt or 'AGENT (practice):' in txt:
        # exclude pure SYSTEM/ERROR-only where no dialogue
        if 'SYSTEM/ERROR:' in txt and txt.strip().startswith('Scenario:') and txt.count('\n')<10:
            # short error-only file; skip
            pass
        else:
            success_transcripts.append(t)

print('Found',len(success_transcripts),'successful transcript(s) to check for missing mp3s')
# Step 1: recover missing mp3s
account_sid=os.environ.get('TWILIO_ACCOUNT_SID')
auth_token=os.environ.get('TWILIO_AUTH_TOKEN')
if not account_sid or not auth_token:
    print('TWILIO credentials not found in env; cannot fetch recordings')
    sys.exit(2)
client=Client(account_sid,auth_token)

missing_mp3_report=[]
for t in success_transcripts:
    base=os.path.basename(t).replace('.transcript.txt','')
    mp3_path=os.path.join(CALLS_DIR,base+'.mp3')
    if os.path.exists(mp3_path):
        continue
    # extract CallSid from filename (first 'CA' occurrence)
    m=re.search(r'(CA[0-9a-fA-F]+)', base)
    if not m:
        missing_mp3_report.append((base,None,'No CallSid in filename'))
        continue
    call_sid=m.group(1)
    print('Attempting recovery for',base,'CallSid=',call_sid)
    try:
        recs=list(client.recordings.list(call_sid=call_sid))
    except Exception as e:
        missing_mp3_report.append((base,call_sid,f'API error: {e}'))
        continue
    if not recs:
        missing_mp3_report.append((base,call_sid,'No recording found on Twilio'))
        continue
    # choose first recording
    rec=recs[0]
    mp3_url=f"https://api.twilio.com{rec.uri.replace('.json','.mp3')}"
    try:
        resp=httpx.get(mp3_url, auth=(account_sid,auth_token), follow_redirects=True, timeout=60)
        resp.raise_for_status()
        with open(mp3_path,'wb') as fh:
            fh.write(resp.content)
        missing_mp3_report.append((base,call_sid,'RECOVERED'))
        print('Saved',mp3_path)
    except Exception as e:
        missing_mp3_report.append((base,call_sid,f'Download error: {e}'))

# Print recovery report
print('\nRECOVERY REPORT')
for r in missing_mp3_report:
    print('\t'.join([str(x) for x in r]))

# Step 2: finish remaining scenarios
# Get all scenario ids
proc=subprocess.run([PY,os.path.join(ROOT,'scripts','call_runner.py'),'--list'], capture_output=True, text=True)
scenarios=[]
for line in proc.stdout.splitlines():
    m=re.match(r'\s*(\w+):', line)
    if m:
        scenarios.append(m.group(1))
print('\nFound',len(scenarios),'scenarios')
# Build set of scenarios that already have successful transcript
have_success=set()
for t in success_transcripts:
    fn=os.path.basename(t)
    for s in scenarios:
        if s in fn:
            have_success.add(s)
missing=[s for s in scenarios if s not in have_success]
print('Scenarios missing successful transcript:', missing)

scenario_results=[]
for s in missing:
    attempts=0
    success=False
    last_error=None
    while attempts<3 and not success:
        attempts+=1
        print(f'Running scenario {s} (attempt {attempts}/3)')
        proc=subprocess.run([PY, os.path.join(ROOT,'scripts','call_runner.py'), s], capture_output=True, text=True)
        out=proc.stdout+proc.stderr
        # check for obvious errors
        if proc.returncode!=0:
            last_error=out.strip()
            print('call_runner returned non-zero; error captured')
        else:
            # check for transcript created for this scenario recently
            # look for any transcript file containing _<s>_
            found=False
            for t in sorted(glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')),
                            key=os.path.getmtime, reverse=True):
                # read and check that it's successful (has PATIENT/AGENT)
                with open(t,'r',encoding='utf-8',errors='replace') as fh:
                    txt=fh.read()
                if 'PATIENT (bot):' in txt or 'AGENT (practice):' in txt:
                    print('Scenario',s,'produced transcript',os.path.basename(t))
                    found=True
                    success=True
                    break
            if not found:
                last_error='No successful transcript produced; call_runner output:\n'+out.strip()
                print(last_error)
        if not success and attempts<3:
            print('Retrying',s)
            time.sleep(5)
    scenario_results.append((s,'YES' if success else 'NO', attempts, last_error if last_error else ''))
    if not success:
        print('\nSTOPPING: scenario',s,'failed after 3 attempts. Error:')
        print(last_error)
        break

# Step 3: final table for all scenarios: has transcript and has mp3
print('\nFINAL TABLE (scenario | has_transcript | has_mp3)')
for s in scenarios:
    has_t=False
    has_m=False
    for t in glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')):
        with open(t,'r',encoding='utf-8',errors='replace') as fh:
            txt=fh.read()
        if 'PATIENT (bot):' in txt or 'AGENT (practice):' in txt:
            has_t=True
            base=os.path.basename(t).replace('.transcript.txt','')
            mp=os.path.join(CALLS_DIR,base+'.mp3')
            if os.path.exists(mp):
                has_m=True
            break
    print(f"{s}\t{'YES' if has_t else 'NO'}\t{'YES' if has_m else 'NO'}")

# exit with success
sys.exit(0)
