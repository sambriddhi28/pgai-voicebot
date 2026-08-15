import os,glob,re
ROOT='.'
CALLS_DIR=os.path.join(ROOT,'calls')
# parse scenarios
scenarios=[]
with open(os.path.join(ROOT,'app','scenarios.py'),'r',encoding='utf-8') as fh:
    txt=fh.read()
for m in re.finditer(r'Scenario\(\s*id="([a-z0-9_]+)"', txt):
    scenarios.append(m.group(1))
print('scenario\thas_transcript\thas_mp3')
for s in scenarios:
    has_t=False
    has_m=False
    for t in glob.glob(os.path.join(CALLS_DIR,f'*_{s}_*.transcript.txt')):
        with open(t,'r',encoding='utf-8',errors='replace') as fh:
            content=fh.read()
        if 'PATIENT (bot):' in content or 'AGENT (practice):' in content:
            has_t=True
            base=os.path.basename(t).replace('.transcript.txt','')
            mp=os.path.join(CALLS_DIR,base+'.mp3')
            if os.path.exists(mp):
                has_m=True
            break
    print(f"{s}\t{'YES' if has_t else 'NO'}\t{'YES' if has_m else 'NO'}")
