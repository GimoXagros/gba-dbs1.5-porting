"""Capture normal EU combat prompts, pause/resume and attract-mode ranking/record pages."""
import argparse
import hashlib
import json
from pathlib import Path

from check_eu105_live import MODE, TAG, Player


def capture(core,rom,out,lang):
    out.mkdir(parents=True,exist_ok=True)
    p=Player(core,rom)
    try:
        p.options()
        p.row(4)
        for _ in range(lang):
            p.press('Right')
        p.press('A')
        p.title()
        assert p.byte(TAG)==0xA0+lang
        saved=p.g.save()
        p.root()
        p.choose(0)
        p.wait(26)
        p.choose(0)
        p.until(lambda:p.g.read16(MODE)==4,'character selection')
        p.wait(70)
        p.press('A')
        for _ in range(150):
            if p.g.read16(MODE)==7:
                break
            p.press('A')
        assert p.g.read16(MODE)==7
        def shot(name):
            p.g.screen().save(out/(name+'.png'))
        p.wait(70)
        shot('ready')
        p.wait(90)
        shot('go')
        p.wait(70)
        p.press('Start')
        p.wait(24)
        shot('pause')
        p.press('A')
        p.wait(60)
        shot('resume')
        assert p.g.read16(MODE)==7
        for _ in range(10000//4):
            actor=p.task(0xFF0)
            if actor and 0x083400B4 <= p.word(actor) < 0x0834059C:
                p.wait(30)
                shot('battle-over')
                break
            p.wait(4)
        else:
            raise AssertionError('The normal battle did not reach the end caption')
    finally:
        p.g.close()
    p=Player(core,rom,saved)
    try:
        p.title()
        seen=set()
        for _ in range(45000//4):
            if p.g.read16(MODE)==19:
                counter=p.byte(0x03002330)%4
                if counter not in seen:
                    p.wait(165)
                    if p.g.read16(MODE)==19:
                        shot('attract-'+str(counter))
                        seen.add(counter)
                if len(seen)>=2:
                    break
            p.wait(4)
        assert len(seen)>=2, seen
    finally:
        p.g.close()
    info=dict(rom_sha256=hashlib.sha256(rom.read_bytes()).hexdigest(),lang=lang,
              guest_writes=0,window=False,attract_counters=sorted(seen))
    (out/'capture.json').write_text(json.dumps(info,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('core','rom','out'):
        p.add_argument('--'+n,required=True,type=Path)
    p.add_argument('--lang',required=True,type=int,choices=range(4,8))
    a=p.parse_args()
    capture(a.core,a.rom,a.out/str(a.lang),a.lang)
