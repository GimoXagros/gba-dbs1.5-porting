"""Check the four European opening screens during normal boots after saving the language."""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from check_eu105_live import LANGS, MODE, TAG, Player

ROWS = (32, 22, 23, 24)
BASE = 0x08000000


def tables(rom):
    # Each localized copy preserves native descriptor rows 0..20 byte for byte.
    prefix = rom[0x7f8e0:0x7f8e0+21*24]
    result = []
    offset = 0x890000
    while (found := rom.find(prefix, offset, 0x900000)) >= 0:
        result.append(found)
        offset = found + 4
    assert len(result) == 4
    return result


def capture(core, cartridge, lang, table, rom):
    expected = {struct.unpack_from('<I', rom, table+row*24+8)[0]: row for row in ROWS}
    p = Player(core, cartridge)
    try:
        p.options()
        p.row(4)
        for _ in range(lang):
            p.press('Right')
        p.press('A')
        p.title()
        assert p.byte(TAG) == 0xa0+lang
        saved = p.g.save()
    finally:
        p.g.close()
    first, frames = {}, {}
    p = Player(core, cartridge, saved)
    try:
        for frame in range(0, 3300, 3):
            p.wait(3)
            row = expected.get(p.word(0x0300235c))
            if row is not None:
                first.setdefault(row, frame)
                age = frame-first[row]
                if 3 <= age <= (117 if row in (32, 22) else 45):
                    frames[row, age] = p.g.screen()
            if p.g.read16(MODE) == 3:
                break
        assert p.g.read16(MODE)==3 and p.byte(TAG)==0xa0+lang
        assert set(first)==set(ROWS), first
    finally:
        p.g.close()
    return frames, first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('core','rom','out'):
        parser.add_argument('--'+name, required=True, type=Path)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    args.out.mkdir(exist_ok=True, parents=True)
    captures = {}
    record = {'sha256':hashlib.sha256(rom).hexdigest(), 'rows':{}, 'frames':{}}
    for lang, table in enumerate(tables(rom),4):
        captures[lang], record['rows'][lang] = capture(args.core,args.rom,lang,table,rom)
    canvas = Image.new('RGB', (240*4, 184*4), '#20252e')
    draw = ImageDraw.Draw(canvas)
    for j, row in enumerate(ROWS):
        def differences(age):
            images = [captures[lang][row,age] for lang in range(4,8)]
            return sum(sum(ImageChops.difference(a,b).convert('L').histogram()[1:])
                       for i,a in enumerate(images) for b in images[i+1:])
        ages = sorted(age for seen,age in captures[4] if seen == row)
        best = max(ages, key=differences)
        assert differences(best)>0
        record['frames'][row] = best
        for i,lang in enumerate(range(4,8)):
            x,y=i*240,j*184
            image=captures[lang][row,best]
            image.save(args.out/f'{lang}-opening-{j+1}.png')
            draw.text((x+5,y+3),LANGS[lang]+' | '+str(j+1),fill='white')
            canvas.paste(image,(x,y+20))
    canvas.save(args.out/'opening.png')
    (args.out/'verification.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf8')


if __name__ == '__main__':
    main()
