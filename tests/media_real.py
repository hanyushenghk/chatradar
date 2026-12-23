"""Local integration smoke test. Uses only the synthetic V03 fixtures, a new Store and real offline models."""
from datetime import datetime
import io
from pathlib import Path
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server

FIX=ROOT/'.test-artifacts'/'v3'

def chat(media, lines=()):
    out=io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        text=[]
        for n, (name, body) in enumerate(media):
            z.writestr(name,body)
            text.append(f'[22/12/2026, 09:{10+n}:00] Test{n}: <attached: {name}>')
        for n, line in enumerate(lines):
            text.append(f'[22/12/2026, 10:{10+n}:00] Test: '+line)
        z.writestr('_chat.txt','\n'.join(text))
    return out.getvalue()

def scheduled(items, required):
    with tempfile.TemporaryDirectory() as td:
        app=server.Store(td,lambda:datetime(2026,12,23,10))
        batch=app.add('personal',items)['results']
        for item in batch:
            print('Import',item.get('media'),item.get('warnings'),item.get('error'),flush=True)
            assert item['added'] and not item['media']['failed']
        s=app.state('personal')
        messages=s['messages']
        print([(m['mediaKinds'],m['text'][:180]) for m in messages],flush=True)
        app.preferences('personal',dict(schedule=True,autoDigest=True))
        app.tick()
        report,=app.state('personal')['reports']
        summary=report['digest']
        print(summary['mode'],summary['summary'][:550], flush=True)
        ids={m['id'] for m in messages}
        assert ids == set(summary['ids'])
        assert ids == {i['id'] for i in report['important']}
        for value in required:
            assert value in summary['summary'],value
        assert all(row['media']['reused'] for row in app.add('personal',items)['results'])
        assert len(app.state('personal')['messages'])==len(messages)

def voice():
    en=(FIX/'en.opus').read_bytes()
    zh=(FIX/'zh.wav').read_bytes()
    scheduled([dict(name='voice.zip',data=chat([('PTT-001.opus',en)]),audio=True),
               dict(name='zh.wav',data=zh,mediaDate='2026-12-22',audio=True)],['2000','$200'])

def images():
    files=[(n,(FIX/n).read_bytes()) for n in ('receipt.png','order.jpg','screen.png')]
    scheduled([dict(name='orders.zip',data=chat(files[:2]),image=True),
               dict(name='screen.png',data=files[2][1],image=True,mediaDate='2026-12-22')],
              ['128.50','2048','2026','报价'])

def sample():
    media=[(n,(FIX/n).read_bytes()) for n in ('en.opus','zh.opus','receipt.png','order.jpg','screen.png')]
    return chat(media,['如果能保留报表格式，每月愿意付 39 美元。','这些资料仅用于演示。'])

if __name__=='__main__':
    if '--images' not in sys.argv:
        voice()
    if '--voice' not in sys.argv:
        images()
