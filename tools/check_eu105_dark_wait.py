"""Verify D-ARK language commit, delayed wait, cancel and re-entry with mGBA."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

from check_eu105_live import LANGS, MODE, TAG, Player


def check(core, rom, lang, output):
    folder=output/f'dark-wait-{lang}'
    folder.mkdir(exist_ok=True,parents=True)
    p=Player(core,rom)
    try:
        p.options()
        p.row(4)
        for _ in range(lang):
            p.press('Right')
        p.press('A')
        p.title()
        assert p.byte(TAG)==0xa0+lang
        saved=p.g.save()
        for visit in range(2):
            p.root()
            p.choose(3)
            p.until(lambda:p.g.read16(MODE)==4,'character selection')
            p.wait(95)
            for _ in range(12):
                p.press('A')
                if p.g.read16(MODE)!=4:break
            p.until(lambda:p.g.read16(MODE)==18 and p.task(0x1000),'D-ARK')
            task=p.task(0x1000)+24
            def message_visible():
                return any(p.g.read16(0x0600a188+64*y+2*x) for y in range(4) for x in range(8))
            p.until(lambda:p.word(task)>=39,'pending connection')
            while p.word(task)<55:p.wait(1)
            assert p.word(task)==55 and not message_visible()
            if visit==0:p.g.screen().save(folder/'before.png')
            p.wait(1)
            assert p.word(task)==56 and message_visible()
            p.wait(40)
            if visit==0:p.g.screen().save(folder/'wait.png')
            p.press('A')
            p.wait(80)
            assert p.g.read16(MODE)==18 and p.byte(TAG)==0xa0+lang
            p.press('B')
            p.title()
            assert p.g.save()==saved
    finally:
        p.g.close()
    return dict(language=LANGS[lang],visits=2,visible_tick=56,remains_after_A=True,
                B_returns_to_title=True,save_unchanged=True)



def check_error(rom,retail):
    """Execute production ARM text init and output. Model only DMA3 transfers."""
    import struct
    from analyze_language_consumers import pointer
    from verify_campaign_stage_consumers_r2 import Machine
    from verify_mode23_completion_save import dump,fill
    checks=0
    for tag in (0x20,*range(0xa0,0xa8),0xa8,0xff):
        game=Machine(rom,seed=42,flags=31)
        initial_sp=game.r[13]
        game.r[11]=0
        game.put(TAG,tag,1)
        game.put(0x030012ce,0x21,1)
        for at,count in ((0x3002640,24),(0x6000000,4096),(0x600f000,2048),(0x5000000,32)):
            fill(game,at,bytes(count))
        pc=0x080d12b0
        extra=[]
        while True:
            pc=game.run(pc,{0x08000b84,0x080d1320})
            if pc==0x080d1320:break
            src,dst=game.r[4:6]
            count=game.r[2]*4
            fill(game,dst,dump(game,src,count))
            if dst not in (0x5000000,0x6000000):extra.append((dst,count))
            game.r[4]+=count
            game.r[5]+=count
            pc=game.r[14]
        assert game.r[13]==initial_sp
        is_eu=0xa4<=tag<=0xa7
        if is_eu:
            lang=(1,3,4,2)[tag-0xa4]
            start=pointer(retail,0xf8088+4*lang)
            message=retail[start:retail.index(0,start)]
            atlas=retail[0x27638:0x28298]
        else:
            message=b"     LINK ERROR!     "
            atlas=rom[0x1d714:0x1df14]
        x=2 if is_eu else 3
        expected=[0]*1024
        for j,c in enumerate(message):
            expected[9*32+x+j]=c-32
            glyph=(c-32)*32
            assert dump(game,0x6000000+glyph,32)==atlas[glyph:glyph+32]
        assert (x+len(message))*8<=240
        assert struct.unpack('<1024H',dump(game,0x600f000,2048))==tuple(expected)
        assert game.get(0x5000002,2)==(0x1b if is_eu else 0x1f)
        assert extra==([(0x6000c00,32),(0x6000a60,32)] if tag==0xa6 else [])
        checks+=1
    return dict(tag_cases=checks,exact_retail_tiles=True,complete_tilemaps=True,
                frame_size=[240,160],modelled="DMA3 only; native error screen routine executes")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for flag in ('rom','core','out'):
        ap.add_argument('--'+flag,type=Path,required=True)
    ap.add_argument('--eu',type=Path,help='Also execute the link-error renderer against the retail EU messages')
    args=ap.parse_args()
    reports=[check(args.core,args.rom,lang,args.out) for lang in range(4,8)]
    image=Image.new('RGB',(1000,186),'#171b24')
    draw=ImageDraw.Draw(image)
    for i,lang in enumerate(range(4,8)):
        x=8+248*i
        draw.text((x,4),LANGS[lang],fill='#eeeeee')
        with Image.open(args.out/f'dark-wait-{lang}/wait.png') as frame:
            assert frame.size==(240,160)
            image.paste(frame,(x,20))
    image.resize((2000,372),Image.Resampling.NEAREST).save(args.out/'d-ark-wait-eu-live.png')
    report=dict(sha256=hashlib.sha256(args.rom.read_bytes()).hexdigest(),checks=reports)
    if args.eu:
        report['link_error']=check_error(args.rom.read_bytes(),args.eu.read_bytes())
    (args.out/'d-ark-wait-qa.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')


if __name__=='__main__':
    main()
