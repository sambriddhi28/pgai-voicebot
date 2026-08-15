import os,glob,re
ROOT='.'
CALLS_DIR=os.path.join(ROOT,'calls')
scenarios=[]
with open(os.path.join(ROOT,'app','scenarios.py'),'r',encoding='utf-8') as fh:
    txt=fh.read()
for m in re.finditer(r'Scenario\(\s*id="([a-z0-9_]+)"', txt):
    scenarios.append(m.group(1))
print('scenario\thas_transcript\thas_mp3_any')
for s in scenarios:
    has_t=False
    has_m=False
    for t in glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')):
        with open(t,'r',encoding='utf-8',errors='replace') as fh:
            content=fh.read()
        if 'PATIENT (bot):' in content or 'AGENT (practice):' in content:
            has_t=True
            break
    # any mp3 with scenario in filename
    mp_list=glob.glob(os.path.join(CALLS_DIR,f'*{s}*.mp3'))
    if mp_list:
        has_m=True
    print(f"{s}\t{'YES' if has_t else 'NO'}\t{'YES' if has_m else 'NO'}")
