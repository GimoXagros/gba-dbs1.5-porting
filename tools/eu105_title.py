"""Install retail European title frames and Ver. 1.5 menu buttons for language tags A4–A7."""
from __future__ import annotations

from hashlib import sha256
import struct

from build_mode23_title_assets_r4 import BASE, pack, tile_layouts
from build_title_language import branch
from mode23_title_visual_layout import bold_text
from mode23_linker import compose
from verify_source_english_submenus import P0, decode

EU_HASH = "2bd62ed8e9a35a4295966f38146bf580bb93c980c62f2541f6aff6cb13d2471b"
EU_P0 = 0xA719C
HELPER = 0xA00000
TITLE_HOOK = 0x90A18
EXISTING_HELPER = 0xDFE890
# The order of the four index sets follows the new save IDs; EU P1 uses a
# different order (English, French, Italian, German, Spanish).
LOCALES = {
    "fr": ((6, 4, 5, 2), "COLLECTION", "BADGE TAMER"),
    "de": ((14, 11, 12, 13), "SAMMLUNG", "TAMER-TAG"),
    "es": ((18, 15, 16, 17), "COLECCIÓN", "PLACA TAMER"),
    "it": ((10, 7, 8, 9), "RACCOLTA", "TARGA TAMER"),
}


def glyphs_for_additions(eu, en):
    # Coordinates are the actual seven rows of ink in the native menu assets.
    glyphs = {}
    def extract(bank, event, letter, left, right):
        glyphs[letter] = (right - left + 1, {
            (x-left, y): bank[event][x, y]
            for x in range(left, right+1) for y in range(-3, 4)
            if bank[event].get((x,y)) in (13, 14)
        })
    for letter, event, left, right in (
        ('S', 11,-20,-15), ('A',0,4,9), ('M',11,16,22), ('L',0,25,29),
        ('N',13,11,16), ('G',7,36,41), ('B',0,-3,2),
        ('E',0,31,35), ('T',0,11,16), ('P',0,-14,-9),
        ('C',15,-27,-22), ('O',13,-23,-18), ('I',13,-1,0), ('-',11,-5,-3),
    ):
        extract(eu, event, letter, left, right)
    extract(en, 4, 'D', -15,-10)
    extract(en, 6, 'R', 10,15)
    width, pixels = glyphs['O']
    # U is absent from the retail title; use O’s exact lower curve and side stems.
    glyphs['U'] = (width, {(x,y): v for (x,y),v in pixels.items() if y > -2}
                  | {(x,y): pixels[x,0] for y in (-3,-2) for x in range(width) if (x,0) in pixels})
    glyphs['Ó'] = (width, {**pixels, (2,-5):13, (3,-6):13})
    return glyphs


def relabel(button, label, glyphs):
    text, width = bold_text(label, glyphs)
    # Keep the original buttons whenever the full label fits. Longer labels
    # gain one eight-pixel tile column, leaving the same borders and margins.
    extra = max(0, ((width-68+7)//8)*8)
    assert extra <= 8, (label, width)
    result = {}
    for y in range(-8,8):
        for x in range(-44-extra//2,44+extra//2):
            if x < -28-extra//2:
                if (x+extra//2,y) in button:
                    result[x,y] = button[x+extra//2,y]
            elif x >= 43+extra//2:
                if (x-extra//2,y) in button:
                    result[x,y] = button[x-extra//2,y]
            else:
                result[x,y] = button[0,y] if y in (-8,7) else 15
    left = -28-extra//2 + (71+extra-width)//2
    assert -27-extra//2 <= left and left+width <= 42+extra//2
    for (x,y), color in text.items():
        result[left+x,y] = color
    return result



# Original WSC counter font and OAM emitter are shared with the native title.
BADGE_HOOK = 0xFB0860
BADGE_WORDS = (("VICTOIRE","VICTOIRES"), ("SIEG","SIEGE"),
               ("VICTORIA","VICTORIAS"), ("VITTORIA","VITTORIE"))


def badge_code(rom, offset):
    assert sha256(rom[0xFB07B8:0xFB09F4]).hexdigest() == '0e15fc5f3f75d2fae1cda457c972f4f9027de13b89c9463159a1d3c2ccf24b2e'
    assert rom[0xFB0994:0xFB099A] == b'WIN[S]'
    font = struct.unpack_from('<I', rom, 0xFB08C8)[0]
    assert font == 0x08F31504
    labels = [word for pair in BADGE_WORDS for word in pair]
    for ch in set(''.join(labels)):
        tile = font-BASE+(ord(ch)-32)*32
        assert any(rom[tile:tile+32])
    # The title constructor stores three ASCII digits. French uses singular for
    # zero and one. The other three locales use singular only for exactly one.
    body = f'''
        mov r5,#0
        ldr r0,=0x0300112f
        ldrb r8,[r0]
        sub r8,r8,#0xa4
        cmp r8,#3
        bhi 0x08fb0864
        mov r10,#4
        ldrh r0,[r4,#0x2c]
        ldr r1,=0x3030
        cmp r0,r1
        bne select_word
        ldrb r0,[r4,#0x2e]
        cmp r0,#49
        moveq r10,#0
        cmp r8,#0
        cmpeq r0,#48
        moveq r10,#0
    select_word:
        adr r7,words
        add r7,r7,r8,lsl #3
        ldr r7,[r7,r10]
    glyph:
        cmp r5,#3
        addlo r0,r4,#0x2c
        subhs r0,r7,#3
        ldrb r0,[r0,r5]
        cmp r0,#0
        beq 0x08fb08ac
        sub r0,r0,#32
        ldr r6,={font}
        add r0,r6,r0,lsl #5
        mov r1,r5,lsl #3
        add r1,r1,#2
        cmp r5,#3
        addhs r1,r1,#8
        mov r2,#2
        mov r3,#0xe000
        bl 0x08fb0904
        add r5,r5,#1
        b glyph
        .ltorg
        .align 2
    words:
        .word {','.join('badge_word_'+str(i) for i in range(8))}
    ''' + '\n'.join(f'badge_word_{i}: .asciz "{word}"' for i, word in enumerate(labels))+'\n.align 2'
    return compose([body], BASE+offset)[0]

def apply(rom: bytearray, eu: bytes):
    """Mutate one hash-pinned v1.0.4-derived output. Do not allocate outside A00000..AFFFFF."""
    assert sha256(eu).hexdigest() == EU_HASH
    assert bytes(rom[TITLE_HOOK:TITLE_HOOK+4]) == branch(TITLE_HOOK, EXISTING_HELPER)
    # Pin the exact state-preserving selector and four live P0 pointers, and its exit veneer.
    original = bytes.fromhex(
        "03002de9 00100fe1 20009fe5 0000d0e5 a00040e2 030050e3 0000a083 10808fe2 "
        "008198e7 01f028e1 0300bde8 100000ea 2f110003 20a8e908 a079ec08 408ce608 80aadf08"
    )
    assert rom[EXISTING_HELPER:EXISTING_HELPER+len(original)] == original
    assert rom[0xDFE904:0xDFE90C] == bytes.fromhex("04f01fe51c0a0908")
    # EU title producer references this exact P1, P0 and palette in its literal pool.
    assert struct.unpack_from('<III', eu, 0xAB620) == (0x080A6F2C, BASE+EU_P0, 0x080A95A8)
    assert eu[0xA95A8:0xA95D0] == rom[0x90878:0x908A0]
    retail = decode(eu, EU_P0, 19)
    english = decode(rom, P0, 11)
    glyphs = glyphs_for_additions(retail, english)
    old_pointers = struct.unpack_from('<4I', original, 52)
    pointers = list(old_pointers)
    cursor = HELPER + 0x80
    pending = []
    report = {}
    expected_frames = []
    for language, (indices, collection, tag) in LOCALES.items():
        frames = list(english)
        frames[:4] = [retail[i] for i in indices]
        if language == 'fr':
            # The retail French options graphic shares the truncated S with retail English.
            assert frames[3] == decode(rom, 0x8FD08, 5)[3]
            frames[3] = english[3]
        if collection != "COLLECTION":
            frames[5] = relabel(english[5], collection, glyphs)
        frames[8] = relabel(english[8], tag, glyphs)
        layouts, tiles = tile_layouts(frames)
        counts = list(map(len, layouts))
        assert max(counts[0], sum(counts[1:6]), sum(counts[6:8]), sum(counts[8:10])) <= 127
        blob = pack(layouts, tiles, BASE+cursor)
        pointers.append(BASE+cursor)
        pending.append((cursor, blob))
        expected_frames.append((cursor, frames))
        report[language] = dict(p0=BASE+cursor, source_events=indices, tiles=len(tiles),
                                root_parts=sum(counts[1:6]), collection=collection, tag=tag)
        cursor = (cursor+len(blob)+3) & ~3
    # The first twelve instructions are the proven four-way selector with an
    # expanded bound and a direct return to the same native instruction.
    code = bytearray(original[:52])
    struct.pack_into('<I', code, 20, 0xE3500007)  # cmp r0, #7
    code[44:48] = branch(HELPER+44, 0x90A1C)
    code.extend(struct.pack('<8I', *pointers))
    pending.append((HELPER, code))
    # Longest prompt, 28 badge tiles, three digits and the longest word fit in one OAM frame.
    assert max(len(tile_layouts([f[0]])[0][0]) for _,f in expected_frames) + 28+3+max(len(w) for pair in BADGE_WORDS for w in pair) <= 128
    counter = badge_code(rom, cursor)
    pending.append((cursor, counter))
    assert cursor+len(counter) <= 0xB00000
    for offset, blob in pending:
        assert rom[offset:offset+len(blob)] == b'\xff'*len(blob)
    for offset, blob in pending:
        rom[offset:offset+len(blob)] = blob
    rom[TITLE_HOOK:TITLE_HOOK+4] = branch(TITLE_HOOK, HELPER)
    rom[BADGE_HOOK:BADGE_HOOK+4] = branch(BADGE_HOOK, cursor)
    for offset, frames in expected_frames:
        assert decode(rom, offset, 11) == frames
    return report
