"""D-ARK's localized waiting graphic, at the original disconnected-WAIT tick."""
import struct

from analyze_language_consumers import BASE, pointer, u16, u32
from build_options_selector import assemble, branch

POOL=0x875000
SCENE=0xd52a80
MESSAGES=(("PATIENTEZ.",),("BITTE","WARTEN."),("ESPERA.",),("ATTENDI.",))
# Extend the WSC 7-pixel-high, double-stroke capitals with the five missing
# shapes. Other letters and punctuation come directly from the source WAIT.
ADDITIONAL={
    "B":("####.","##.##","##.##","####.","##.##","##.##","####."),
    "D":("####.","##.##","##.##","##.##","##.##","##.##","####."),
    "N":("##..##","###.##","###.##","######","##.###","##.###","##..##"),
    "R":("#####","##.##","##.##","#####","####.","##.##","##.##"),
    "Z":("#####","...##","..##.","..##.",".##..","##...","#####"),
}


def lettering(rom):
    atlas=pointer(rom,SCENE)
    bg=pointer(rom,SCENE+8)
    def lit(x,y):
        tile=u16(rom,bg+0x188+(y//8)*64+(x//8)*2)
        idx=tile&0x3ff
        assert not tile&0xc00
        b=rom[atlas+idx*32+4*(y%8)+(x%8)//2]
        return (b>>(4*(x%2)))&15==2
    output={}
    for ch,x,y,w in (("P",15,3,5),("L",21,3,5),("E",27,3,5),("A",33,3,5),("S",39,3,4),
                     ("W",20,13,7),("I",34,13,2),("T",37,13,6),(".",43,13,1)):
        output[ch]=tuple("".join("#" if lit(x+i,y+j) else "." for i in range(w)) for j in range(7))
    assert output["P"]==("#####","##.##","##.##","#####","##...","##...","##...")
    output.update(ADDITIONAL)
    return output


def render(glyphs,lines,first_tile):
    widths=[sum(len(glyphs[c][0])+1 for c in line)-1 for line in lines]
    panel_width=max(40,max(widths)+6)
    assert panel_width<=64
    left=(64-panel_width)//2
    pixels=bytearray(64*32)
    for y in range(24):
        pixels[64*y+left:64*y+left+panel_width]=b'\x01'*panel_width
    for row,(line,w) in enumerate(zip(lines,widths)):
        x=(64-w)//2
        y=(3+10*row) if len(lines)==2 else 8
        for c in line:
            glyph=glyphs[c]
            for j,scan in enumerate(glyph):
                for i,value in enumerate(scan):
                    if value=="#":pixels[(y+j)*64+x+i]=2
            x+=len(glyph[0])+1
    tiles=[]
    tilemap=bytearray(4*64)
    for row in range(4):
        for col in range(8):
            tile=bytes(pixels[(row*8+y)*64+col*8+x]|(pixels[(row*8+y)*64+col*8+x+1]<<4)
                       for y in range(8) for x in range(0,8,2))
            if any(tile):
                if tile not in tiles:
                    tiles.append(tile)
                struct.pack_into('<H',tilemap,row*64+col*2,0x2000+first_tile+tiles.index(tile))
    return b''.join(tiles),bytes(tilemap)


def apply(rom: bytearray, eu: bytes):
    assert u32(rom,0x986c5c)==0xe59f0214 and u32(rom,0x986c60)==0xe5900008
    first_tile=u32(rom,SCENE+4)//32
    assert first_tile==82 and u32(rom,0x986e78)==BASE+SCENE
    cursor=POOL
    def put(data):
        nonlocal cursor
        start=cursor
        cursor=(cursor+len(data)+3)&~3
        assert cursor<=0x885000 and rom[start:cursor]==b'\xff'*(cursor-start)
        rom[start:start+len(data)]=data
        return BASE+start
    table=[]
    font=lettering(rom)
    for lines in MESSAGES:
        tiles,layout=render(font,lines,first_tile)
        # The scene's portrait DMA starts at 06002000. Only append after
        # the complete scenery atlas and below that next allocation.
        assert 0<len(tiles)<=0x2000-32*first_tile and len(tiles)%16==0
        table.extend((put(tiles),put(layout),len(tiles)))
    entries=put(struct.pack('<12I',*table))
    hook=cursor
    code=f"""
        push {{r1-r3,r5,r7,r8,r12,lr}}
        bl 0x08b00000
        subs r0,r0,#4
        bmi old
        add r0,r0,r0,lsl #1
        ldr r1,entries
        add r1,r1,r0,lsl #2
        ldmia r1,{{r0,r2,r3}}
        ldr r1,dest
        mov r12,r2
    copy:
        ldmia r0!,{{r2,r5,r7,r8}}
        stmia r1!,{{r2,r5,r7,r8}}
        subs r3,r3,#16
        bne copy
        mov r0,r12
        pop {{r1-r3,r5,r7,r8,r12,lr}}
        b 0x08986c6c
    old:
        ldr r0,owner
        pop {{r1-r3,r5,r7,r8,r12,lr}}
        b 0x08986c60
    entries: .word {entries}
    dest: .word {0x06000000+32*first_tile}
    owner: .word {BASE+SCENE}
    """
    put(assemble(code,cursor,12)[0])
    jump=u32(branch(0x986c5c,hook),0)&~0x01000000
    struct.pack_into('<I',rom,0x986c5c,jump)
    install_link_error(rom,eu,put)
    return dict(raw=POOL,end=cursor,entries=entries,localized_wait=MESSAGES,first_visible_tick=56)


def install_link_error(rom,eu,put):
    # The USA's error scene uses bank zero of its native text writer. Every
    # standard letter used by the EU messages has the same 8x8 tiles, and
    # both font palettes are identical. Spanish alone adds two EU glyphs.
    assert rom[0x1e714:0x1e734]==eu[0x28ef8:0x28f18]
    assert rom[0xd1348:0xd135e]==b'     LINK ERROR!     \0'
    originals=[]
    messages=(
        b'ERREUR DE COMMUNICATION!',
        b'  KOMMUNIKATIONSFEHLER! ',
        b'\x80ERROR DE COMUNICACIsN! ',
        b'ERRORE DI COMUNICAZIONE!',
    )
    for lang,expected in zip((1,3,4,2),messages):
        start=pointer(eu,0xf8088+lang*4)
        line=eu[start:eu.index(0,start)]
        assert line==expected and len(line)==24 and (2+len(line))*8<=240
        originals.append(put(line+b'\0'))
        for c in set(line)-{0x73,0x80}:
            off=(c-0x20)*32
            assert rom[0x1d714+off:0x1d734+off]==eu[0x27638+off:0x27658+off]
    strings=put(struct.pack('<4I',*originals))
    # Upload ¡ and Ó to the two native EU character indices. Their tile
    # numbers fit BG0, below its tilemap at 0600F000.
    extra=put(b''.join(eu[0x27638+(c-32)*32:0x27658+(c-32)*32] for c in (0x80,0x73)))
    addr=put(b'')-BASE
    routine=f"""
        push {{r0-r7,r9-r12,lr}}
        mrs r7,cpsr
        bl 0x08b00000
        subs r1,r0,#4
        ldrmi r8,old
        bmi ret
        mov r3,#2
        str r3,[sp,#72]
        cmp r1,#2
        bne pick
        ldr r4,extra
        ldr r5,exclamation
        mov r2,#8
        bl 0x08000b84
        ldr r5,acute
        mov r2,#8
        bl 0x08000b84
    pick:
        ldr r3,strings
        ldr r8,[r3,r1,lsl #2]
    ret:
        msr cpsr_f,r7
        pop {{r0-r7,r9-r12,lr}}
        b 0x080d12fc
    old: .word 0x080d1348
    strings: .word {strings}
    extra: .word {extra}
    exclamation: .word 0x06000c00
    acute: .word 0x06000a60
    """
    put(assemble(routine,addr,20)[0])
    assert u32(rom,0xd12f8)==0xe28f8048
    struct.pack_into('<I',rom,0xd12f8,u32(branch(0xd12f8,addr),0)&~0x01000000)
    addr=put(b'')-BASE
    body="""
        push {r0,r1,lr}
        mrs r1,cpsr
        bl 0x08b00000
        cmp r0,#4
        movlo r9,#0x1f
        movhs r9,#0x1b
        msr cpsr_f,r1
        pop {r0,r1,lr}
        b 0x080d131c
    """
    put(assemble(body,addr,0)[0])
    assert u32(rom,0xd1318)==0xe3a0901f
    struct.pack_into('<I',rom,0xd1318,u32(branch(0xd1318,addr),0)&~0x01000000)
