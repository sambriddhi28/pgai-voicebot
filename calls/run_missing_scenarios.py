import os,glob,re,sys,subprocess,time
ROOT=os.path.dirname(os.path.dirname(__file__))
CALLS_DIR=os.path.join(ROOT,'calls')
# parse app/scenarios.py for ids
scenarios=[]
with open(os.path.join(ROOT,'app','scenarios.py'),'r',encoding='utf-8') as fh:
    txt=fh.read()
for m in re.finditer(r"Scenario\(\s*\n\s*id=\"([a-z0-9_]+)\"", txt, re.I):
    scenarios.append(m.group(1))
if not scenarios:
    # fallback: simple regex for 'id="name"'
    for m in re.finditer(r'id\s*=\s*\"([a-z0-9_]+)\"', txt, re.I):
        scenarios.append(m.group(1))
print('Scenarios:',scenarios)
# find successful transcripts
success_transcripts=[]
for t in glob.glob(os.path.join(CALLS_DIR,'*.transcript.txt')):
    with open(t,'r',encoding='utf-8',errors='replace') as fh:
        content=fh.read()
    if 'PATIENT (bot):' in content or 'AGENT (practice):' in content:
        success_transcripts.append(os.path.basename(t))
have_success=set()
for fn in success_transcripts:
    for s in scenarios:
        if s in fn:
            have_success.add(s)
missing=[s for s in scenarios if s not in have_success]
print('Missing scenarios to run:',missing)
PY=sys.executable
for s in missing:
    attempts=0
    success=False
    last_err=''
    while attempts<3 and not success:
        attempts+=1
        print(f'Running {s} attempt {attempts}')
        proc=subprocess.run([PY, os.path.join(ROOT,'scripts','call_runner.py'), s], capture_output=True, text=True)
        out=proc.stdout+proc.stderr
        if proc.returncode!=0:
            last_err=out
            print('Non-zero return; captured error')
        else:
            # look for transcript for this scenario
            found=False
            for t in sorted(glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')), key=os.path.getmtime, reverse=True):
                with open(t,'r',encoding='utf-8',errors='replace') as fh:
                    content=fh.read()
                if 'PATIENT (bot):' in content or 'AGENT (practice):' in content:
                    print('Success: produced',t)
                    found=True
                    success=True
                    break
            if not found:
                last_err='No successful transcript found after call_runner; output:\n'+out
                print(last_err)
        if not success and attempts<3:
            print('Retrying',s)
            time.sleep(5)
    if not success:
        print('\nSTOP: scenario',s,'failed after 3 attempts. Last error:\n')
        print(last_err)
        break
print('\nDone')
