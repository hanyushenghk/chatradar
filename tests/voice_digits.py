"""Public FSDD intelligibility probe. Derivatives in temporary memory only, no inference on user data."""
from collections import defaultdict
import io
import json
import re
from tempfile import TemporaryDirectory
import wave
import zipfile

from corpus_fetch import ARCHIVES, ROOT, hash256
from corpus_media import transcode
import speech


def lcs(a,b):
    dp=[0]*(len(a)+1)
    for x in b:
        last=0
        for i,y in enumerate(a,1):
            dp[i],last=(last+1 if x==y else max(dp[i],dp[i-1])),dp[i]
    return dp[-1]


def main():
    raw=(ROOT/'digits.zip').read_bytes()
    assert hash256(raw)==ARCHIVES['digits'][2]
    speakers=defaultdict(dict)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for name in z.namelist():
            hit=re.search(r'recordings/(\d)_([A-Za-z]+)_0\.wav$',name)
            if not hit:
                continue
            with wave.open(io.BytesIO(z.read(name))) as f:
                assert f.getparams()[:3]==(1,2,8000)
                speakers[hit[2]][hit[1]]=f.readframes(f.getnframes())
    assert len(speakers)==6
    numbers='zero one two three four five six seven eight nine'.split()
    counts=[]
    for i,recordings in enumerate(speakers.values()):
        target='4861529307'
        target=target[i:]+target[:i]
        pcm=io.BytesIO()
        with wave.open(pcm,'wb') as f:
            f.setparams((1,2,8000,0,'NONE',''))
            for d in target:
                f.writeframes(recordings[d]+bytes(3200))
        with TemporaryDirectory() as temp:
            ogg,_=transcode(pcm.getvalue(),temp)
        try:
            value=speech.transcribe(ogg,'.opus','en').casefold()
        except ValueError:
            value=''
        for digit,name in enumerate(numbers):
            value=re.sub(r'\b'+name+r'\b',str(digit),value)
        value=re.sub(r'[^0-9]','',value)
        counts.append(dict(exact=value==target,digits=len(value),matched_in_order=lcs(target,value)))
        print(i+1,counts[-1],flush=True)
    (ROOT.parent.parent/'v3'/'digits.json').write_text(json.dumps(counts,indent=2))


if __name__=='__main__':
    main()
