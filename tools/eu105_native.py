"""European retail battle start/end, pause, scoreboard, and Versus-record resources."""
from hashlib import sha256
import struct

from build_options_korean_poc import pack_tile
from build_title_language import branch, native_pixels
from mode23_linker import compose

BASE = 0x08000000
START, END = 0x9D0000, 0xA00000
EU_HASH = "2bd62ed8e9a35a4295966f38146bf580bb93c980c62f2541f6aff6cb13d2471b"
EU_ORDER = (1, 3, 4, 2)  # v1.0.5 FR, DE, ES, IT. EU row 0 is English.
BANKS = (
    ("battle_over", 0x3670B4, (0x373F68,0x373F98,0x3747FC), (0x340150,), ()),
    ("pause", 0x39EB5C, (0x375838,0x375888,0x375E38), (0x375414,0x3754AC), ()),
    ("ready_go", 0x3A41A0, (0x3794E8,0x379538,0x37A1C8), (0x377814,0x378E48),
     (0x377824,0x37789C,0x378E58,0x378ED0)),
)
TEXT = (
    ("score_ranking",0x26964,0x1CDA8,0x1CB6C),
    ("rank_1",0x269EC,0x1CDDC,0x1CB83), ("rank_2",0x26A00,0x1CE10,0x1CB87),
    ("rank_3",0x26A14,0x1CE44,0x1CB8B), ("versus_record",0x365AC8,0x33EBEC,0x33ECC8)
)


def word(data, offset):
    return struct.unpack_from('<I',data,offset)[0]


def resource(data,p0):
    table,desc=(word(data,p0+i)-BASE for i in (0,4))
    count=(word(data,table+4)-BASE-table)//8
    assert count in (1,2) and table == p0+16 and struct.unpack_from('<H',data,p0+14)[0]==8
    size,addr=struct.unpack_from('<II',data,desc)
    assert size%32==0 and 0<size<=256*32
    tiles=[bytes(data[i:i+32]) for i in range(addr-BASE,addr-BASE+size,32)]
    frames=[]
    for j in range(count):
        n,ptr=struct.unpack_from('<II',data,table+8*j)
        parts=[struct.unpack_from('<Hbb',data,ptr-BASE+i*4) for i in range(n)]
        assert all((flags & 255)<len(tiles) for flags,_,_ in parts)
        frames.append(parts)
    return frames,tiles


def timing(data,p1,p0):
    # All the files use native static P1. Normalize the typed internal pointers
    # and compare every byte of the animation (including commands and timing).
    body=bytearray(data[p1:p0])
    table=word(body,0)-BASE-p1
    n=(word(body,table+4)-BASE-p1-table)//16
    assert n in (1,2)
    offsets=[0]+[table+16*i+k for i in range(n) for k in (4,8)]
    for off in offsets:
        target=word(body,off)-BASE-p1
        assert 0<=target<len(body)
        struct.pack_into('<I',body,off,target)
    return body


def pixels(frame, tiles):
    return native_pixels([(f & 0xc0ff,y,x) for f,y,x in frame],tiles)


def compact_end_banner(frame,tiles,limit):
    # French/Italian/Spanish retail use 66 OBJ tiles, one more than US.
    # Align each eight-pixel strip to its own first opaque pixel, testing all
    # vertical alignments. The complete indexed image must survive exactly.
    image=pixels(frame,tiles)
    assert all(flags & 0xff00==0x400 for flags,_,_ in frame)
    top=min(y for _,y in image)
    bottom=max(y for _,y in image)
    def layout(start):
        cells=[]
        for y in range(start,bottom+1,8):
            xs=sorted({x for x,yy in image if y<=yy<y+8})
            while xs:
                first=xs[0]
                cells.append((pack_tile(image,first,y),y,first))
                xs=[x for x in xs if x>=first+8]
        return cells
    best=min((layout(y) for y in range(top-7,top+1)),key=len)
    atlas=list(dict.fromkeys(tile for tile,_,_ in best))
    parts=[(0x400+atlas.index(tile),y,x) for tile,y,x in best]
    assert len(parts)<=limit and pixels(parts,atlas)==image
    return [parts],atlas


def pack(frames,tiles,raw,flags):
    out=bytearray(16+8*len(frames))
    for i,layout in enumerate(frames):
        struct.pack_into('<II',out,16+8*i,len(layout),BASE+raw+len(out))
        for part in layout:
            out.extend(struct.pack('<Hbb',*part))
    desc=len(out)
    out.extend(struct.pack('<II',len(tiles)*32,BASE+raw+desc+8))
    out.extend(b''.join(tiles))
    struct.pack_into('<II4H',out,0,BASE+raw+16,BASE+raw+desc,flags,len(tiles)-1,(len(tiles)-1)*32,8)
    return out


def apply(rom: bytearray,eu: bytes):
    assert sha256(eu).hexdigest()==EU_HASH
    cursor=START
    pending=[]
    hooks=[]
    report={}
    def add(blob):
        nonlocal cursor
        at=cursor
        pending.append((at,blob))
        cursor=(cursor+len(blob)+3)&~3
        return BASE+at
    def select(at,old,choices):
        op=word(rom,at)
        if op & 0xfffff000 == 0xe59f8000:
            assert word(rom,at+8+(op&4095)) == old
        else:
            assert at==0x33EBEC and op==0xE28F80D4 and at+8+0xD4==old-BASE
        # Output R8 as in the source load; preserve live flags and scratch registers.
        body=f'''
            push {{r0,r1}}
            mrs r1,cpsr
            ldr r0,=0x0300112f
            ldrb r0,[r0]
            sub r0,r0,#0xa4
            cmp r0,#3
            adr r8,choices
            ldrls r8,[r8,r0,lsl #2]
            ldrhi r8,={old}
            msr cpsr_f,r1
            pop {{r0,r1}}
            b {BASE+at+4:#x}
            .ltorg
        choices: .word {','.join(map(str,choices))}
        '''
        stub=add(compose([body],BASE+cursor)[0])
        hooks.append((at,branch(at,stub-BASE)))
    for label,table,(us1,us0,us2),art_sites,pal_sites in BANKS:
        source_english=tuple(word(eu,table+i*4)-BASE for i in range(3))
        us_frames,us_tiles=resource(rom,us0)
        assert resource(eu,source_english[1])==(us_frames,us_tiles)
        us_timing=timing(rom,us1,us0)
        palettes,addresses,counts=[],[],[]
        for idx in EU_ORDER:
            p1,p0,p2=(word(eu,table+12*idx+4*i)-BASE for i in range(3))
            frames,tiles=resource(eu,p0)
            assert timing(eu,p1,p0)==us_timing and len(frames)==len(us_frames)
            if label=='battle_over' and len(frames[0])>len(us_frames[0]):
                frames,tiles=compact_end_banner(frames[0],tiles,len(us_frames[0]))
            assert all(len(row)<=len(us) for row,us in zip(frames,us_frames))
            counts.append(list(map(len,frames)))
            raw=cursor
            addresses.append(add(pack(frames,tiles,raw,struct.unpack_from('<H',eu,p0+8)[0])))
            palette=eu[p2:p2+40]
            if pal_sites:
                palettes.append(add(palette))
            else:
                assert palette==rom[us2:us2+40]
        for site in art_sites:
            select(site,BASE+us0,addresses)
        for site in pal_sites:
            select(site,BASE+us2,palettes)
        report[label]=dict(graphics=addresses,palettes=palettes,parts=counts)
    for label,table,site,native in TEXT:
        def string(data,offset):
            return bytes(data[offset:data.index(0,offset)+1])
        en=string(rom,native)
        assert string(eu,word(eu,table)-BASE)==en
        choices=[]
        for idx in EU_ORDER:
            text=string(eu,word(eu,table+4*idx)-BASE)
            assert len(text)==len(en)
            if label.startswith('rank_') and idx in (2,4):
                assert text[1]==0x82
                text=text.replace(b'\x82',b'`')
            elif label=='versus_record' and idx==4:
                assert text.count(b'i')==1
                text=text.replace(b'i',b'`')
            assert all(32<=ch<=96 for ch in text[:-1])
            choices.append(add(text))
        select(site,BASE+native,choices)
        report[label]=choices
    # Both normal constructors reserve a 64-character BG font using the
    # original 0x200-word copy. The immediately following single tile is within
    # the 10-bit BG tile range even for VS (0x3bf + 64 == 0x3ff). Other
    # backgrounds load below those fonts and the tilemaps reside at E000/F000.
    for hook,chars,dst,tags in ((0x1CCC0,0x82,0x06006C00,(0xA6,0xA7)),
                                 (0x33EBC0,0x69,0x06007FE0,(0xA6,))):
        assert word(rom,hook)==0xE28DD00C and word(rom,hook-4)==struct.unpack('<I',branch(hook-4,0x1E734))[0]+0x01000000
        source=0x28298+(chars-32)*32
        tile=add(eu[source:source+32])
        conditions='\n'.join(f'cmp{"ne" if i else ""} r0,#{t}' for i,t in enumerate(tags))
        body=f'''
            add sp,sp,#12
            push {{r0-r4}}
            mrs r4,cpsr
            ldr r0,=0x0300112f
            ldrb r0,[r0]
            {conditions}
            bne done
            ldr r0,={tile}
            ldr r3,={dst}
        ''' + '\n'.join(['ldmia r0!,{r1,r2}\nstmia r3!,{r1,r2}']*4)+f'''
        done:
            msr cpsr_f,r4
            pop {{r0-r4}}
            b {BASE+hook+4:#x}
            .ltorg
        '''
        stub=add(compose([body],BASE+cursor)[0])
        hooks.append((hook,branch(hook,stub-BASE)))
    assert cursor<=END and rom[START:cursor] == b'\xff'*(cursor-START)
    for at,blob in pending+hooks:
        rom[at:at+len(blob)]=blob
    for label,table,_,_,_ in BANKS:
        for n,idx in enumerate(EU_ORDER):
            a,t=resource(eu,word(eu,table+idx*12+4)-BASE)
            x,y=resource(rom,report[label]["graphics"][n]-BASE)
            assert [pixels(f,t) for f in a]==[pixels(f,y) for f in x]
    return report
