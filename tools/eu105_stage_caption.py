"""Localize mode 6's regular/final scrolling captions using retail EU maps."""
import hashlib
import struct

from analyze_language_consumers import BASE, pointer, u32
from build_options_selector import assemble, branch

POOL = 0x9bf000
EU_SHA = '2bd62ed8e9a35a4295966f38146bf580bb93c980c62f2541f6aff6cb13d2471b'


def apply(rom: bytearray, eu: bytes):
    assert hashlib.sha256(eu).hexdigest()==EU_SHA
    assert rom[0x80140:0x80520]==eu[0x94a08:0x94de8]
    # The existing v1.5 progression hook handles round 10 and identifies
    # round 11 as FINAL. Both dispatches and the special-mode HUD gate stay.
    assert u32(rom,0xb5f98)==0x1a000037 and u32(rom,0xb5fb4)==0xea3227fa
    cursor=POOL

    def add(blob):
        nonlocal cursor
        start=cursor
        cursor=(cursor+len(blob)+3)&~3
        assert cursor<=0x9c0000 and rom[start:cursor]==b'\xff'*(cursor-start)
        rom[start:start+len(blob)]=blob
        return BASE+start

    # The retail EU constructor explicitly overwrites three consecutive BG
    # tiles in character block 1 with B/K/M before drawing the EU captions.
    art=add(b''.join(eu[a:a+32] for a in (0x955e8,0x95448,0x94de8)))
    normal,final=[],[]
    for lang in (1,3,4,2):  # Port FR/DE/ES/IT; EU order EN/FR/IT/DE/ES.
        count=eu[0xd52ac+lang]
        src=pointer(eu,0xd5248+4*lang)
        data=eu[src:src+2*count]
        assert 0<count<=14 and data.endswith(b'\x01\x22')
        normal.extend((add(data),count))
        count=eu[0xd5348+lang]
        src=pointer(eu,0xd52b4+4*lang)
        data=eu[src:src+2*count]
        # Match EU D53D8: 15+ cells display once per 32-cell row, shorter
        # captions repeat twice. The lower border is rotated by eight cells.
        width=32 if count>=15 else 16
        assert 0<count<=width
        row=(data+b'\x01\x22'*(width-count))*(32//width)
        final.append(add(row))
    normal_table=add(struct.pack('<8I',*normal))
    final_table=add(struct.pack('<4I',*final))

    def install(at,expected,body,literal_bytes,link=False):
        assert u32(rom,at)==expected,hex(at)
        dest=add(assemble(body,cursor,literal_bytes)[0])-BASE
        jump=struct.unpack('<I',branch(at,dest))[0]
        struct.pack_into('<I',rom,at,jump if link else jump&~0x01000000)

    install(0xb5f9c,0xe28f4038,f"""
        push {{r0-r3,r8,r12,lr}}
        bl 0x08b00000
        subs r0,r0,#4
        bmi ordinary
        mov r1,r0
        ldr r4,letters
        ldr r5,letter_dest
        mov r2,#24
        bl 0x08000b84
        ldr r3,table
        add r3,r3,r1,lsl #3
        ldr r4,[r3]
        ldr r2,[r3,#4]
        b finish
    ordinary:
        ldr r4,old
        mov r2,#7
    finish:
        str r2,[sp,#8]
        ldr r5,map_dest
        pop {{r0-r3,r8,r12,lr}}
        b 0x080b5fa8
    letters: .word {art}
    letter_dest: .word 0x06004180
    table: .word {normal_table}
    old: .word 0x080b5fdc
    map_dest: .word 0x0600e800
    """,20)

    # The original two-digit path and one-digit path join here with r5
    # advanced past their digits; fill the exact remaining cells in either.
    install(0xb5fd4,struct.unpack('<I',branch(0xb5fd4,0x1064))[0],"""
        ldr r2,end_of_prefix
        sub r2,r2,r5
        lsr r2,r2,#1
        b 0x08001064
    end_of_prefix: .word 0x0600e820
    """,4,True)

    install(0xb6048,0xe24f4066,f"""
        push {{r0,lr}}
        bl 0x08b00000
        subs r0,r0,#4
        bmi ordinary
        ldr r4,table
        ldr r4,[r4,r0,lsl #2]
        mov r2,#32
        bl 0x08000ba8
        ldr r4,top8
        ldr r5,bottom
        mov r2,#24
        bl 0x08000ba8
        ldr r4,top
        mov r2,#8
        bl 0x08000ba8
        pop {{r0,lr}}
        b 0x080b607c
    ordinary:
        pop {{r0,lr}}
        ldr r4,old
        mov r2,#16
        b 0x080b6050
    table: .word {final_table}
    top8: .word 0x0600e810
    bottom: .word 0x0600ec40
    top: .word 0x0600e800
    old: .word 0x080b5fea
    """,20)
    return dict(raw=POOL,end=cursor,normal_length=normal[1::2],native_flag_gate=0xb5f98)
