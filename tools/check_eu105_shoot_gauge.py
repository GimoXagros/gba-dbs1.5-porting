"""Use a saved Collection unlock to observe a complete Shoot charge sweep and real shot."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from check_eu105_live import MODE, TAG, Player
from eu105_shoot_gauge import POWER_MAP, TILES, tiles


def read_block(player, address, size):
    return struct.pack('<%dH'%(size//2),*(player.g.read16(address+i) for i in range(0,size,2)))


def capture(core,rom,save,lang,out):
    out.mkdir(exist_ok=True,parents=True)
    raw=rom.read_bytes()
    p=Player(core,rom,save)
    try:
        p.root()
        assert p.byte(TAG)==0xa0+lang
        p.choose(4)
        p.until(lambda: p.byte(p.task(0x1000)+0x1c)==2,'collection')
        p.wait(88)
        p.choose(1)
        p.until(lambda: p.g.read16(MODE)==4,'character')
        p.wait(95)
        for _ in range(60):
            if p.g.read16(MODE)==23:
                break
            p.press('A')
        p.until(lambda: (actor:=p.task(0x1000)) and p.word(actor)==0x08db29dc,'aim')
        actor=p.task(0x1000)
        p.press('A')
        p.until(lambda:p.word(actor)==0x08db2a24,'charge')
        ctx=actor+24
        assert p.byte(ctx+0x2a)==0
        expected=tiles(raw,0,lang-4)+raw[TILES[0]+800:TILES[0]+15680]
        assert read_block(p,0x06004000,len(expected))==expected
        assert read_block(p,0x0600f800,1152)==raw[POWER_MAP:POWER_MAP+1152]
        pairs=[]
        for _ in range(120):
            charge=p.byte(ctx+0x2f)
            top=p.byte(0x030012be)
            pairs.append((charge,top))
            if charge==79:
                p.g.screen().save(out/'full.png')
            if charge==41:
                p.g.screen().save(out/'half.png')
            if charge==1 and len(pairs)>40:
                break
            p.wait(1)
        assert set(pairs)>={(v,1 if v==79 else 112-v) for v in range(1,80,2)}
        assert all(b==a+2 or (a==79 and b==1) for (a,_),(b,_) in zip(pairs,pairs[1:]))
        p.press('A')
        p.until(lambda:p.word(actor) in (0x08db2a6c,0x08db2a90,0x08db2ab4),'launch')
        p.g.screen().save(out/'launched.png')
        report={'rom':hashlib.sha256(raw).hexdigest(),'lang':lang,'normal_atlas_bytes':len(expected),
                'tilemap_bytes':1152,'charge_and_window':sorted(set(pairs)),'shot':True}
        (out/'verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')
    finally:
        p.g.close()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('core','rom','save','out'):
        parser.add_argument('--'+key,type=Path,required=True)
    parser.add_argument('--lang',type=int,required=True,choices=range(4,8))
    capture(**vars(parser.parse_args()))
