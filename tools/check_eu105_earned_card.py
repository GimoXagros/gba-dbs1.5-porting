"""Reopen four normally earned Tamer Tags and compare headline pixels with the retail ending."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image, ImageChops, ImageDraw

from check_eu105_live import LANGS, MODE, TAG, Player
from eu105_interstitials import ORDER, address


def capture(core, rom, eu, save_dir, out, lang):
    previous = save_dir/str(lang)
    save = previous/'earned.sav'
    player = Player(core,rom,save)
    try:
        player.root()
        assert player.byte(TAG)==0xa0+lang
        player.choose(4)
        player.until(lambda: player.byte(player.task(0x1000)+0x1c)==2,'unlocked Collection')
        player.wait(88)
        player.choose(0)
        player.until(lambda: player.g.read16(MODE)==22,'earned Tamer Tag')
        player.wait(100)
        image=player.g.screen()
        image.save(out/f'earned-{lang}.png')
        assert player.g.read16(0x04000008)==0x1f02
        # Build the unobscured retail ending art. The live ending has moving confetti.
        palette = struct.unpack_from('<16H',eu,address(eu,0xe629c)+56*32)
        donor = Image.new('RGB',(224,24))
        slot = 4*ORDER[lang-4]
        art = address(eu,0xe629c+slot)
        tilemap = address(eu,0xe62b0+slot)
        mask = Image.new('L',(224,24))
        for n,cell in enumerate(struct.unpack_from('<84H',eu,tilemap+6*56)):
            x,y=n%28,n//28
            mapped=player.g.read16(0x0600fac0+64*y+2*x)
            assert mapped==((0x21f4+(cell&1023)-0x200)|(cell&0xc00) if cell else 0)
            if not cell:
                continue
            pos=art+((cell&1023)-0x200)*32
            for dy in range(8):
                for dx in range(8):
                    sx=7-dx if cell&1024 else dx
                    sy=7-dy if cell&2048 else dy
                    color=(eu[pos+sy*4+sx//2]>>(4*(sx&1))) & 15
                    if color:
                        pixel=(x*8+dx,y*8+dy)
                        mask.putpixel(pixel,255)
                        v=palette[color]
                        donor.putpixel(pixel,((v&31)*255//31,((v>>5)&31)*510//63,((v>>10)&31)*255//31))
        card=image.crop((8,96,232,120))
        diff=ImageChops.difference(card,donor)
        assert mask.histogram()[255]>1200
        assert not Image.composite(diff,Image.new('RGB',diff.size),mask).getbbox()
        player.press('B')
        player.title()
        return image, {'save_sha256':hashlib.sha256(save.read_bytes()).hexdigest(),
                       'exact_colored_pixels':mask.histogram()[255], 'maps_checked':84}
    finally:
        player.g.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('core','rom','eu','save-dir','out'):
        parser.add_argument('--'+name,required=True,type=Path)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    eu=args.eu.read_bytes()
    images=[]
    report={'rom_sha256':hashlib.sha256(args.rom.read_bytes()).hexdigest(),'languages':{}}
    for lang in range(4,8):
        image,metrics=capture(args.core,args.rom,eu,args.save_dir,args.out,lang)
        images.append(image)
        report['languages'][lang]=metrics
    overview=Image.new('RGB',(960,688),'#222831')
    draw=ImageDraw.Draw(overview)
    for j,image in enumerate(images):
        x,y=(j%2)*480,(j//2)*344
        draw.text((x+5,y),LANGS[4+j],fill='white')
        overview.paste(image.resize((480,320),Image.Resampling.NEAREST),(x,y+20))
    overview.save(args.out/'earned-cards.png')
    (args.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
