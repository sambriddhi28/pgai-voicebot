import os,glob,re,subprocess,sys
calls_dir=os.path.join(os.path.dirname(__file__))
files=sorted(glob.glob(os.path.join(calls_dir,'*.transcript.txt')))
results=[]
for f in files:
    with open(f,'r',encoding='utf-8',errors='replace') as fh:
        txt=fh.read()
    has_error = 'SYSTEM/ERROR' in txt
    agent_count = txt.count('AGENT (practice):')
    patient_count = txt.count('PATIENT (bot):')
    total = agent_count+patient_count
    if has_error and total==0:
        status='FAILED_ERROR_ONLY'
    elif total>0:
        status='SUCCESS'
    elif has_error and total>0:
        status='MIXED'
    else:
        status='EMPTY'
    results.append({'file':os.path.basename(f),'has_error':has_error,'agent':agent_count,'patient':patient_count,'total':total,'status':status})
# print dir listing first
print('DIR_CALLS')
for entry in sorted(os.listdir(calls_dir)):
    path=os.path.join(calls_dir,entry)
    try:
        st=os.stat(path)
        size=st.st_size
    except Exception:
        size='?'
    print(f"{entry}\t{size}")
print('\nANALYSIS')
for r in results:
    print('---')
    print('Filename:', r['file'])
    print('Contains SYSTEM/ERROR:', 'Yes' if r['has_error'] else 'No')
    if r['status']=='SUCCESS':
        print('Status: Successful (real AGENT/PATIENT dialogue)')
        print('Dialogue lines (AGENT+PATIENT):', r['total'], f"(AGENT={r['agent']}, PATIENT={r['patient']})")
    elif r['status']=='FAILED_ERROR_ONLY':
        print('Status: Failed (SYSTEM/ERROR only)')
    elif r['status']=='MIXED':
        print('Status: Mixed (ERROR + dialogue)')
        print('Dialogue lines (AGENT+PATIENT):', r['total'], f"(AGENT={r['agent']}, PATIENT={r['patient']})")
    else:
        print('Status: Empty/Unknown')
# totals
print('\nSUMMARY')
print('Total transcript files:', len(results))
succ=len([r for r in results if r['status']=='SUCCESS'])
fail=len([r for r in results if r['status']=='FAILED_ERROR_ONLY'])
mixed=len([r for r in results if r['status']=='MIXED'])
print('Successful (real conversation):', succ)
print('Failed (error-only):', fail)
print('Mixed (error+dialogue):', mixed)
# get scenarios from scripts/call_runner.py --list
scenarios=[]
try:
    proc=subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.dirname(__file__)),'scripts','call_runner.py'),'--list'], capture_output=True, text=True, timeout=30)
    for line in proc.stdout.splitlines():
        m=re.match(r'\s*-\s*(\w+):', line)
        if m:
            scenarios.append(m.group(1))
except Exception as e:
    print('Could not list scenarios:', e)
# determine which scenarios lack successful transcripts
have_success=set()
for r in results:
    if r['status']=='SUCCESS':
        for s in scenarios:
            if s in r['file']:
                have_success.add(s)
missing=[s for s in scenarios if s not in have_success]
print('\nSCENARIO COVERAGE')
print('All scenarios (count):', len(scenarios))
for s in scenarios:
    print('-',s)
print('\nScenarios without any successful transcript:')
for s in missing:
    print('-',s)
# loop retry status detection: check for a terminal log file or pattern in repo (best-effort)
print('\nRETRY LOOP STATUS (best-effort)')
# try reading last lines of .vscode terminal logs or known temp files - fallback to heuristics
# We'll check for evidence in calls directory for presence of interruption_barge_in transcripts
interruption_files=[r for r in results if 'interruption_barge_in' in r['file']]
if interruption_files:
    print('Found transcript(s) for interruption_barge_in; loop did not stop due to missing transcripts')
else:
    print('No transcripts for interruption_barge_in found in calls/. The previous automated loop likely stopped before completing that scenario (3-retry stop).')
    print("Known stop reason from recent run: repeated NameResolutionError contacting api.twilio.com (requests.exceptions.ConnectionError: Failed to resolve 'api.twilio.com' ([Errno 11001] getaddrinfo failed)).")

