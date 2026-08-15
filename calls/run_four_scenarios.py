import os,sys,subprocess,glob,time,json
ROOT=os.path.dirname(os.path.dirname(__file__))
CALLS_DIR=os.path.join(ROOT,'calls')
PY=sys.executable
PUBLIC='https://canister-mama-handcart.ngrok-free.dev'
SCENARIOS=['interruption_barge_in','wrong_info_pushback','multiple_requests_one_call','mumbled_unclear_audio']

results=[]
for s in SCENARIOS:
    print('\n=== SCENARIO',s,'===')
    attempts=0
    success=False
    last_transcript=None
    while attempts<3 and not success:
        # health
        try:
            resp=json.load(__import__('urllib.request').request.urlopen(f'{PUBLIC}/health'))
        except Exception as e:
            print('Health check failed, aborting:', e)
            sys.exit(2)
        if resp.get('status')!='ok':
            print('Health check rejected response, aborting:', resp)
            sys.exit(2)
        attempts+=1
        print('Attempt',attempts,'- placing call')
        p=subprocess.run([PY, os.path.join(ROOT,'scripts','call_runner.py'), s], capture_output=True, text=True)
        print(p.stdout)
        if p.returncode!=0:
            print('call_runner error; retrying if attempts remain')
            time.sleep(2)
            continue
        # find candidate transcript
        candidates=sorted(glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')), key=os.path.getmtime, reverse=True)
        if not candidates:
            print('No transcript found after attempt')
            time.sleep(2)
            continue
        t=candidates[0]
        last_transcript=t
        with open(t,'r',encoding='utf-8',errors='replace') as fh:
            txt=fh.read()
        pcount=txt.count('PATIENT (bot):')
        acount=txt.count('AGENT (practice):')
        print('Transcript',os.path.basename(t),'PATIENT:',pcount,'AGENT:',acount)
        if pcount>=2 and acount>=2:
            print('SUCCESS')
            results.append((s,'SUCCESS',pcount+acount,t))
            success=True
            break
        else:
            print('Not enough dialogue lines; will retry')
            time.sleep(2)
    if not success:
        print('\nFINAL TRANSCRIPT FOR',s,':')
        if last_transcript and os.path.exists(last_transcript):
            with open(last_transcript,'r',encoding='utf-8',errors='replace') as fh:
                print(fh.read())
        else:
            print('No transcript file available')
        results.append((s,'FAILED',0,last_transcript))
        print('Stopping per user rule')
        break

print('\nSUMMARY:')
for r in results:
    print(r)

# exit codes: 0 if all success; 3 if any failed
if any(r[1]=='FAILED' for r in results):
    sys.exit(3)
else:
    sys.exit(0)
