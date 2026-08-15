import os,sys,subprocess,glob,time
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
    last_transcript_path=None
    while attempts<3 and not success:
        # verify health
        r=subprocess.run([PY,'-c',f"import urllib.request,json; print(json.load(urllib.request.urlopen('{PUBLIC}/health')))"], capture_output=True, text=True)
        ok=False
        if r.returncode==0:
            out=r.stdout.strip()
            # accept JSON or Python dict repr
            if '"status"' in out and 'ok' in out:
                ok=True
            if "'status'" in out and 'ok' in out:
                ok=True
        if not ok:
            print('Health check failed, aborting: ', r.stdout, r.stderr)
            sys.exit(2)
        attempts+=1
        print('Attempt',attempts,'- placing call')
        p=subprocess.run([PY, os.path.join(ROOT,'scripts','call_runner.py'), s], capture_output=True, text=True)
        print(p.stdout)
        if p.returncode!=0:
            print('call_runner failed (non-zero exit), retrying if attempts remain')
            time.sleep(2)
            continue
        # find latest transcript for this scenario
        candidates=sorted(glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')), key=os.path.getmtime, reverse=True)
        if not candidates:
            print('No transcript file found after run')
            time.sleep(2)
            continue
        tpath=candidates[0]
        last_transcript_path=tpath
        with open(tpath,'r',encoding='utf-8',errors='replace') as fh:
            txt=fh.read()
        pcount=txt.count('PATIENT (bot):')
        acount=txt.count('AGENT (practice):')
        print('Transcript',os.path.basename(tpath),'PATIENT:',pcount,'AGENT:',acount)
        if pcount>=2 and acount>=2:
            print('SUCCESS')
            success=True
            results.append((s,'SUCCESS',pcount+acount))
            break
        else:
            print('Transcript did not include multiple patient+agent lines; will retry if attempts remain')
            time.sleep(2)
    if not success:
        # print final transcript if exists
        if last_transcript_path and os.path.exists(last_transcript_path):
            print('\nFINAL TRANSCRIPT CONTENT FOR',s,':')
            print('---')
            with open(last_transcript_path,'r',encoding='utf-8',errors='replace') as fh:
                print(fh.read())
            print('---')
        else:
            print('No transcript file to show for',s)
        print('SCENARIO',s,'FAILED after',attempts,'attempts')
        # stop as per rules
        results.append((s,'FAILED',0))
        break

print('\nSUMMARY:')
for r in results:
    print(r)

# exit code 0 on success of all attempted, 3 on partial failures
if any(r[1]=='FAILED' for r in results):
    sys.exit(3)
else:
    sys.exit(0)
