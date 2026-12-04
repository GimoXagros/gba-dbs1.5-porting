"""Route the three Tamer Tag status messages and the name-save error to the original tile fonts."""
import struct

from mode23_linker import compose
from eu105_interstitials import Builder
from eu105_earned_card import localize_special_card

BASE = 0x08000000
POOL = 0x9C0000
# A4..A7 are French, German, Spanish, Italian. The source font covers ASCII 32..95.
STATUS = (
    ("AUCUN BADGE", "ERREUR DE LECTURE", "BADGE INVALIDE", "ERREUR SAUVEGARDE : A"),
    ("KEINE TAMER-TAGS", "LESEFEHLER", "TAG-DATEN DEFEKT", "SPEICHERFEHLER: A"),
    ("NO TIENES PLACAS", "ERROR DE LECTURA", "PLACA NO RECONOCIDA", "ERROR AL GUARDAR: A"),
    ("NESSUNA TARGA", "ERRORE DI LETTURA", "DATI NON VALIDI", "ERRORE SALVATAGGIO: A"),
)


def branch(rom, at, old, target):
    assert rom[at:at+len(old)] == old
    delta = target - (BASE + at + 8)
    assert delta % 4 == 0 and -(1 << 25) <= delta < 1 << 25
    struct.pack_into('<I', rom, at, 0xEA000000 | ((delta // 4) & 0xffffff))


def borders(rom, eu):
    builder = Builder(rom, eu, POOL+0x2000, POOL+0x8000)
    originals = (0xDC555C, 0xDDFD80, 0xDECC40)
    fonts = {" ":0x384, "P":0x386,"Y":0x389,"O":0x394,"D":0x397,"-":0x3a5}
    for at, text in zip(originals, ("TAMER TAG","FANTASTIC","UNBELIEVABLE!!")):
        line = struct.unpack_from("<32H",rom,at)
        begin = line.index(0x385)+1
        for char, tile in zip(text,line[begin:begin+len(text)]):
            assert fonts.setdefault(char,tile) == tile
    banks = []
    for texts in (("BADGE TAMER","FORMIDABLE","INCROYABLE !"),
                  ("TAMER-TAG","GRANDIOS","SENSATIONELL!"),
                  ("PLACA TAMER","GENIAL","SENSACIONAL"),
                  ("TARGA TAMER","FANTASTICO","INCREDIBILE!")):
        maps = {}
        for at,text in zip(originals,texts):
            cells = [0x385]+[fonts[char] for char in text]+[0x385]
            line = [0x384]*32
            left = (28-len(cells))//2
            line[left:left+len(cells)]=cells
            maps[BASE+at]=builder.add(struct.pack("<32H",*line))
        banks.append(maps)
    # These three copy lists own the ordinary, no-tags, and special rank borders.
    for hook,old in ((0xf7ab14,0xf7ac08),(0xf7aa68,0xf7ac2c),(0xf7aac0,0xf7ac70)):
        variants=[]
        for language,maps in enumerate(banks):
            rows=[]
            cursor=old
            while struct.unpack_from("<I",rom,cursor)[0]:
                src,dest,n,count=struct.unpack_from("<4I",rom,cursor)
                if src in maps:
                    assert dest in (0x0600f000,0x0600f440) and (n,count)==(32,1)
                    src=maps[src]
                rows.extend((src,dest,n,count))
                cursor+=16
            if hook==0xf7aac0:
                localize_special_card(builder,language,rows)
            variants.append(builder.add(struct.pack(f"<{len(rows)+1}I",*rows,0)))
        builder.select(hook,BASE+old,variants,0)


def apply(rom, eu):
    borders(rom,eu)
    entries = []
    messages = bytearray()
    for lang in STATUS:
        for text in lang:
            encoded = text.encode("ascii")
            assert len(encoded) <= 26 and all(32 <= c <= 95 for c in encoded)
            entries.append((BASE + POOL + len(messages), len(encoded)))
            messages.extend(encoded + b"\0")
    messages.extend(bytes((-len(messages)) % 4))
    table = "\n".join(f".word {address}, {length}" for address, length in entries)
    # r0 and r5 are live at the mode22 hook. Old locales must enter the v1.0.4 handler.
    source = f"""
tag_locale:
    ldr r1,=0x0300112f
    ldrb r1,[r1]
    sub r1,r1,#0xa4
    cmp r1,#3
    bhi 0x08da0c5c
    mov r1,r1,lsl #5
    cmp r5,#8
    addeq r1,r1,#8
    cmp r5,#16
    addeq r1,r1,#16
    adr r2,tag_texts
    add r1,r1,r2
    ldmia r1,{{r0,r3}}
    ldr r1,=0x0600fa00
    rsb r3,r3,#28
    bic r3,r3,#1
    add r1,r1,r3
    b 0x08f7aa90
retry_locale:
    ldr r0,=0x0300112f
    ldrb r0,[r0]
    sub r0,r0,#0xa4
    cmp r0,#3
    bhi retry_original
    adr r1,tag_texts
    add r1,r1,r0,lsl #5
    ldr r0,[r1,#24]
    ldr r1,[r1,#28]
    rsb r1,r1,#28
    mov r1,r1,lsl #2
    b 0x08ea4d14
retry_original:
    ldr r0,=0x08ea4dd4
    b 0x08ea4d10
.ltorg
tag_texts:
{table}
"""
    start = POOL + len(messages)
    code, syms, _ = compose([source], BASE + start, ('tag_locale','retry_locale'))
    block = messages + code
    assert rom[POOL:POOL+len(block)] == b'\xff' * len(block)
    assert rom[0xea4dd4:0xea4de8] == b'SAVE ERROR: PRESS A\0'
    rom[POOL:POOL+len(block)] = block
    branch(rom, 0xf7aa88, bytes.fromhex('7398f8ea'), syms['tag_locale'])
    branch(rom, 0xea4d0c, bytes.fromhex('60019fe5'), syms['retry_locale'])
