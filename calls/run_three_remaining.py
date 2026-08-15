import os,glob,subprocess,time,sys
ROOT=os.path.dirname(os.path.dirname(__file__))
CALLS_DIR=os.path.join(ROOT,'calls')
scenarios=['wrong_info_pushback','multiple_requests_one_call','mumbled_unclear_audio']
PY=sys.executable
results=[]
for s in scenarios:
    attempts=0
    success=False
    last_out=''
    while attempts<3 and not success:
        attempts+=1
        print(f'=== Running {s} (attempt {attempts}/3) ===')
        proc=subprocess.run([PY, os.path.join(ROOT,'scripts','call_runner.py'), s], capture_output=True, text=True)
        out=proc.stdout+proc.stderr
        last_out=out
        print(out)
        if proc.returncode!=0:
            print('call_runner returned non-zero; will retry if attempts remain')
        else:
            # check for transcript
            found=False
            for t in sorted(glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')), key=os.path.getmtime, reverse=True):
                with open(t,'r',encoding='utf-8',errors='replace') as fh:
                    txt=fh.read()
                if 'PATIENT (bot):' in txt or 'AGENT (practice):' in txt:
                    print('Found successful transcript:', os.path.basename(t))
                    found=True
                    success=True
                    break
            if not found:
                print('No successful transcript found after this attempt')
        if not success and attempts<3:
            print('Waiting 5s before retry...')
            time.sleep(5)
    results.append((s, 'YES' if success else 'NO', attempts, last_out.strip()))
    if not success:
        print('\nSTOPPING: scenario',s,'failed after 3 attempts')
        break
print('\nRESULTS:')
for r in results:
    print(r)
