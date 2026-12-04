"""Localize only the fixed Shoot charge labels; keep the original window, bar and palette."""
import struct
from hashlib import sha256

from eu105_interstitials import BASE, Builder, word
from mode23_linker import compose


START, END = 0x8a4000, 0x8a7000
POWER_MAP = 0xefc780
TILES = (0xe87c20,0xe74400)
# Uppercase original cap height is six pixels. The X-height is four.
FONT = {
    'F':('111','100','110','100','100','100'),
    'K':('1001','1010','1100','1010','1001','1001'),
    'P':('11110','10001','10001','11110','10000','10000'),
    'a':('011','001','111','111'),
    'c':('011','100','100','011'),
    'e':('010','101','110','011'),
    'f':('01','10','11','10','10'),
    'o':('010','101','101','010'),
    'r':('01','10','10','10'),
    't':('10','11','10','01'),
    '.':('1',),
}
WORDS = ('Force','Kraft','Pot.','Pot.')


def tiles(rom, stage, lang):
    packed=bytearray(rom[TILES[stage]:TILES[stage]+25*32])
    tilemap=struct.unpack_from('<576H',rom,POWER_MAP)
    def coords(x,y):
        entry=tilemap[(y//8)*32+24+x//8]
        assert 0x200 <= entry < 0x219
        return (entry-0x200)*32+4*(y%8)+x%8//2,4*(x%2)
    def paint(x,y,color):
        assert 0<=x<24 and 0<=y<128
        at,shift=coords(x,y)
        packed[at]=(packed[at]&~(15<<shift))|(color<<shift)

    # This 24×16 tile block holds the foot label and the lower cap of the bar.
    # Rebuild its cap from the original samples, then apply the original two outlines.
    for y in range(112,128):
        for x in range(24):
            paint(x,y,0)
    for x in range(7,17):
        paint(x,112,13 if x in (7,16) else 12)
        paint(x,113,13)
    word_pixels=set()
    pen=0
    for c in WORDS[lang]:
        glyph=FONT[c]
        for yi,row in enumerate(glyph,120-len(glyph)):
            for xi,ch in enumerate(row):
                if ch=='1':
                    word_pixels.add((pen+xi,yi))
        pen+=len(glyph[0])+1
    left=(24-(pen-1))//2
    letters={(x+left,y) for x,y in word_pixels}
    def outline(shape):
        return {(x+dx,y+dy) for x,y in shape for dx in (-1,0,1) for dy in (-1,0,1)}
    black=outline(letters)
    for x,y in outline(black):
        paint(x,y,13)
    for x,y in black:
        paint(x,y,12)
    for x,y in letters:
        paint(x,y,1 if stage==0 else (5,4,3,2,2,1)[y-114])
    if lang==2:
        # The original lowercase a starts at y24. Use the two clear pixels above it
        # for the Spanish acute; the original letterforms and explosion remain visible.
        for x,y,c in ((12,21,13),(13,20,13),(14,20,13),(15,21,13),
                      (11,22,13),(12,22,12),(13,21,12),(14,21,12),
                      (13,22,10 if stage==0 else 5),(14,22,12),
                      (12,23,10 if stage==0 else 6),(13,23,12)):
            paint(x,y,c)
    return bytes(packed)


def apply(rom, eu):
    # BG atlases from WonderSwan 2B9BA0/2BB600; separate 2BF520 power map.
    for addr,size,digest in ((POWER_MAP,1152,'bc0f47baade929d'),
                             (TILES[0],15680,'f17c841f48d87d9'),(TILES[1],15680,'f0e2c246afc5023')):
        assert sha256(rom[addr:addr+size]).hexdigest().startswith(digest)
    touched={0x200,0x201,0x202,0x206,0x207,0x208,*range(0x213,0x219)}
    for bg in (0xe03b80,0xedc780):
        assert not touched.intersection(n&1023 for n in struct.unpack_from('<576H',rom,bg))
    b=Builder(rom,eu,START,END)
    table=[]
    for lang in range(4):
        for stage in range(2):
            table.append(b.add(tiles(rom,stage,lang)))
    pc=0xdb2f78
    assert word(rom,pc-4)==0xeb00007e and word(rom,pc)==0xebfffcd1
    source=f"""
    push {{r0-r3,r5,lr}}
    mrs r5,cpsr
    ldr r0,=0x0300112f
    ldrb r0,[r0]
    sub r0,r0,#0xa4
    cmp r0,#3
    bhi done
    lsl r0,r0,#1
    ldrb r1,[r4,#0x2a]
    cmp r1,#6
    addeq r0,r0,#1
    adr r1,lookups
    ldr r0,[r1,r0,lsl #2]
    ldr r1,=0x06004000
    mov r2,#400
    bl 0x08db3174
    done:
    msr cpsr_f,r5
    pop {{r0-r3,r5,lr}}
    b 0x08db22c4
    .ltorg
    lookups: .word {','.join(map(str,table))}
    """
    helper=b.add(compose([source],BASE+b.at)[0])
    delta=helper-BASE-pc-8
    assert delta%4==0 and -(1<<25)<=delta<(1<<25)
    struct.pack_into('<I',rom,pc,0xeb000000|((delta//4)&0xffffff))
