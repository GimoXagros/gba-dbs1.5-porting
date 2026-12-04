"""Use retail EU link-wait captions and native opening caption maps in the 1.5 scene graph."""
from hashlib import sha256
import struct

from analyze_result_language_budget import native_event, native_parts
from build_title_language import branch
from eu105_interstitials import BASE, Builder, address, word
from eu105_native import EU_HASH, pack, pixels
from mode23_linker import compose


def wait_captions(b):
    us0,us1,us2=0x9BA8C,0x9D958,0x9DBE8
    eu0,eu1,eu2=0xB68F8,0xB88D4,0xB8BE4
    assert b.rom[us2:us2+40]==b.eu[eu2:eu2+40]
    assert struct.unpack_from('<5I',b.eu,0x98FA8)==tuple(range(8,13))
    assert all(word(b.rom,pc)==0xe3a08008 for pc in (0x82980,0x82A90,0x82B90))
    def tiles(data,p0):
        desc=address(data,p0+4)
        start=address(data,desc+4)
        return [bytes(data[i:i+32]) for i in range(start,start+word(data,desc),32)]
    old=tiles(b.rom,us0)
    donor=tiles(b.eu,eu0)
    layouts=[native_parts(b.rom,us0,j) for j in range(17)]
    # Other EU selector animations are slower. Retain every v1.0.4 P1 frame and timer.
    for j,row in enumerate(layouts):
        assert pixels(row,old)==pixels(native_parts(b.eu,eu0,j),donor)
    variants=[]
    for index in (1,3,4,2):
        src,=native_event(b.eu,eu0,eu1,8+index)
        target,=native_event(b.rom,us0,us1,8)
        assert (target['layout'],src['layout'],src['duration'],target['duration'])==(16,16+index,1,1)
        atlas=old.copy()
        localized=[]
        for flags,y,x in native_parts(b.eu,eu0,src['layout']):
            tile=donor[flags&255]
            if tile not in atlas:
                atlas.append(tile)
            localized.append(((flags&0xff00)|atlas.index(tile),y,x))
        assert len(localized)==len(layouts[16])==15 and len(atlas)<=256
        art=pack(layouts[:16]+[localized],atlas,b.at,struct.unpack_from('<H',b.rom,us0+8)[0])
        ptr=b.add(art)
        assert pixels(native_parts(b.rom,ptr-BASE,16),tiles(b.rom,ptr-BASE))==pixels(native_parts(b.eu,eu0,src['layout']),donor)
        variants.append(ptr)
    for pc in (0x82740,0x82CA8):
        b.select(pc,BASE+us0,variants,8)


def opening(b):
    us_table,eu_table=0x7F8E0,0x94070
    # Native opening font upload at 0x833E0 copies 82 tiles to indices 384..3D5.
    assert b.rom[0x80140:0x80B80]==b.eu[0x94A08:0x95448]
    assert b.rom[0x80D40:0x80D60]==b.eu[0x95728:0x95748]
    # Retail dispatcher (99088,9A7D0,9C470,9CA98); values here are in save-ID order.
    equivalents={32:(33,32,34,32), 22:(22,36,37,35),
                 23:(38,40,41,39), 24:(42,44,45,43)}
    def pages(data,table,row):
        at=table+24*row
        w,h=struct.unpack_from('<HH',data,at)
        assert 1<=w<=5 and h==1 and data[at+4:at+8]==bytes.fromhex('f2000000')
        assert data[at+12:at+24] == bytes(12)
        refs=address(data,at+8)
        assert word(data,refs+8*w)==0xffffffff
        result=[]
        for n in range(w):
            assert word(data,refs+8*n)==0x1f2
            src=address(data,refs+8*n+4)
            screen=bytes(data[src:src+28*18*2])
            assert len(screen)==1008 and all((v&1023)==0 or 0x384<=v&1023<=0x3d5 for v, in struct.iter_unpack('<H',screen))
            result.append((src,screen))
        return result
    fam=[]
    for lang in range(4):
        table=bytearray(b.rom[us_table:us_table+33*24])
        for row,mapped in equivalents.items():
            native=pages(b.rom,us_table,row)
            english=pages(b.eu,eu_table,row)
            assert [s for _,s in native]==[s for _,s in english]
            if mapped[lang]==row:
                continue
            data=pages(b.eu,eu_table,mapped[lang])
            assert len(data)==len(native)
            refs=bytearray()
            for (_,page),(original,old) in zip(data,native):
                target=BASE+original if page==old else b.add(page)
                refs.extend(struct.pack('<II',0x1f2,target))
            refs.extend(b'\xff'*4)
            struct.pack_into('<I',table,24*row+8,b.add(refs))
        fam.append(b.add(table))
    for pc,row in ((0x84B1C,22),(0x866B8,23),(0x86BE0,24)):
        assert word(b.rom,pc+12)==0xe3a08000|row
        b.select(pc,BASE+us_table,fam,8)
    # The first native opening call uses a wrapper shared with other scenes.
    # Replace only its BL, copying the original prologue and respecting the
    # original register/stack ABI before returning to the original continuation.
    site=0x8341C
    assert word(b.rom,site)==0xebfe44a3
    assert b.rom[0x146b0:0x146c0]==bytes.fromhex('00402de9 00012de9 00082de9 18809fe5')
    body=f'''
        push {{lr}}
        push {{r8}}
        push {{r11}}
        push {{r0,r1}}
        mrs r1,cpsr
        ldr r0,=0x0300112f
        ldrb r0,[r0]
        sub r0,r0,#0xa4
        cmp r0,#3
        adr r8,lookup
        ldrls r8,[r8,r0,lsl #2]
        ldrhi r8,={BASE+us_table}
        msr cpsr_f,r1
        pop {{r0,r1}}
        b 0x080146c0
        .ltorg
    lookup: .word {','.join(map(str,fam))}
    '''
    code=compose([body],BASE+b.at)[0]
    at=b.add(code)-BASE
    struct.pack_into('<I',b.rom,site,struct.unpack('<I',branch(site,at))[0]|0x01000000)


def apply(rom:bytearray,eu:bytes):
    assert sha256(eu).hexdigest()==EU_HASH
    b=Builder(rom,eu,0x890000,0x900000)
    wait_captions(b)
    opening(b)
    return dict(start=0x890000,end=b.at)
