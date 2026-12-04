"""Install retail European result banners, scoreboard lettering and podium banner."""
import struct

import analyze_result_language_budget as art
import build_result_language as native
from eu105_interstitials import Builder
from mode23_linker import compose

BASE = native.BASE
GETTER = 0xB00000
DISPATCH = 0xC00000
EU_TABLE = 0xA1730
# Pixel labels confirm the European dispatch order: EN, FR, IT, DE, ES.
LANGUAGES = (("fr", 1), ("de", 3), ("es", 4), ("it", 2))
EU_SHA = "2BD62ED8E9A35A4295966F38146BF580BB93C980C62F2541F6AFF6CB13D2471B"


def verify_portraits(rom, eu):
    # All five retail languages use the same portraits. The three WSC-only IDs
    # retain their existing international names and native pixel lettering.
    art.need(art.sha(rom[native.GETTER:native.GETTER+28]) == native.GETTER_SHA, "bounded portrait reader")
    for literal in (0xDA0D4C, 0xDACC58):
        art.need(struct.unpack_from("<II",rom,literal) == (BASE+native.GETTER,0x08E24130),
                 "initial and reloaded portrait header paths")
    assert art.literal(eu,0x973A0,4) == BASE+0xC1938
    assert art.u(eu,0x98F00)==0xE28F8030 and art.u(eu,0x98F04)==0xE7984181
    for index in range(12):
        header = art.pointer(rom, 0xE24130 + index*4)
        tiles = art.pointer(rom, 0x4A5BC4 + index*8)
        eu_tiles = art.pointer(eu,0x98F38+index*8)
        art.need(eu[eu_tiles:eu_tiles+6144] == rom[tiles:tiles+6144]
                 and rom[header:header+768] == eu[eu_tiles:eu_tiles+768],
                 f"EU retail portrait {index} header and body")


def resources(rom, eu):
    # On a draw, flag 40 makes B0BC return immediately after the first heading.
    # After that interval B0CC branches directly to LAST CHANCE. They never overlap.
    art.need(art.sha(rom[0x8B024:0x8B1A4]) == "B54CEEB3745AB16B4E86C16BFF572EB3438939CCC0F20FF67E98D42B5295D8A7",
             "verified result callbacks and exclusive draw headings")
    raw = DISPATCH + 0x80
    for name, index in LANGUAGES:
        p1, p0, palette = (v-BASE for v in struct.unpack_from("<3I", eu, EU_TABLE+index*12))
        art.need(eu[palette:palette+40] == rom[native.P2:native.P2+40], "native result palette")
        desc = art.pointer(eu,p0+4)
        size, start = art.u(eu,desc), art.pointer(eu,desc+4)
        eu_tiles = [eu[at:at+32] for at in range(start,start+size,32)]
        layouts, tiles = native.original(rom)
        lookup = {tile:i for i,tile in enumerate(tiles)}
        for event, layout in ((0,0),(1,1),(3,14)):
            frame, = art.native_event(eu,p0,p1,event)
            parts = art.native_parts(eu,p0,frame["layout"])
            pixels = art.compose(parts,eu_tiles)
            source_tiles = eu_tiles
            if layout == 0 and len(parts) > 35:
                # The Spanish WIN uses 36 retail objects; move tile boundaries only.
                grid = min(((x,y) for x in range(8) for y in range(8)),
                           key=lambda g: len({((x-g[0])//8,(y-g[1])//8) for x,y in pixels}))
                parts, source_tiles = art.pack_exact(pixels,grid)
            remapped = []
            for flags,y,x in parts:
                tile = source_tiles[flags&255]
                if tile not in lookup:
                    lookup[tile] = len(tiles)
                    tiles.append(tile)
                remapped.append(((flags&0xFF00)|lookup[tile],y,x))
            art.need(art.compose(remapped,tiles)==pixels, f"{name} full indexed banner inverse")
            layouts[layout] = remapped
        win, draw, last = (len(layouts[i]) for i in (0,1,14))
        art.need(max(92+win,68+max(draw,last),80+draw)<=127, "v1.5 pose/heading OAM bound")
        blob = native.pack_resource(rom,layouts,tiles,raw)
        yield name,raw,blob
        raw += len(blob)


def scoreboard(rom, eu, start):
    # Retail A14E8 selects the scrolling heading; A23E4 selects the SCORE caption.
    b = Builder(rom, eu, start, 0xD00000)
    eu_tiles = eu[0x94A08:0x95728]
    assert eu_tiles[:0x9E0] == rom[0x80140:0x80B20]
    assert art.literal(eu,0xA14E8,9)==BASE+0xA0540 and art.literal(eu,0xA23E4,9)==BASE+0xA0554
    en = struct.unpack_from("<576H",eu,art.pointer(eu,0xA0540))
    port = struct.unpack_from("<576H",rom,0x88814)
    maps, captions = [], []
    for _, index in LANGUAGES:
        local = struct.unpack_from("<576H",eu,art.pointer(eu,0xA0540+4*index))
        cells = list(port)
        for k,(old,new) in enumerate(zip(en,local)):
            if new != old:
                assert k//32 in (0,17) and port[k]==old
                cells[k] = new
        maps.append(b.add(struct.pack("<576H",*cells)))
        ptr = art.pointer(eu,0xA0554+4*index)
        caption = eu[ptr:ptr+15]
        assert len(caption)==15 and caption[-1]==0 and 0 not in caption[:-1]
        captions.append(b.add(caption))

    font = b.add(eu_tiles)
    b.select(0x8A24C,BASE+0x80140,[font]*4,4)
    b.select(0x8A25C,BASE+0x88814,maps,4)
    b.select(0x8B118,BASE+0x89394,captions,8)
    # Spanish encodes uppercase accented O as 73h. Font base 700 is installed at
    # 8958C/8959C. Its tile ends at 6200h before this scene's next BG upload at 6400h.
    accent = b.add(eu[0x28CF8:0x28D18])
    assert art.u(rom,0x8958C)==0xE3A08FAF and art.u(rom,0x8A250)==0xE3A02E4F
    assert art.u(rom,0x8B12C)==0xE3A0800C and art.u(eu,0xA23FC)==0xE3A0800E

    def hook(at, asm):
        address = b.add(compose([asm],BASE+b.at)[0])
        struct.pack_into("<I",rom,at,native.branch(at,address))

    hook(0x8A250, f"""
        push {{r0, r1, lr}}
        mrs r1, cpsr
        bl {BASE+GETTER:#x}
        cmp r0, #6
        bne skip_accent
        push {{r0, r1, r2, r4, r5, r8, r12}}
        ldr r4, ={accent}
        ldr r5, =0x060061e0
        mov r2, #16
        bl 0x08000ba8
        pop {{r0, r1, r2, r4, r5, r8, r12}}
        skip_accent:
        cmp r0, #4
        movlo r2, #0x4f0
        movhs r2, #0x670
        msr cpsr_f, r1
        pop {{r0,r1,lr}}
        b 0x0808a254
        .ltorg
        """)
    hook(0x8B12C, f"""
        push {{r0, r1, lr}}
        mrs r1, cpsr
        bl {BASE+GETTER:#x}
        cmp r0, #4
        movlo r8, #12
        movhs r8, #14
        msr cpsr_f, r1
        pop {{r0,r1,lr}}
        b 0x0808b130
        """)


def apply(rom: bytearray, eu: bytes):
    art.need(art.sha(eu)==EU_SHA,"EU result donor hash")
    verify_portraits(rom,eu)
    art.need(rom[native.CODE:native.CODE+52]==native.helper(),"installed result dispatch")
    for at,_ in native.HOOKS:
        art.need(art.u(rom,at)==native.branch(at,BASE+native.CODE,True),"six result constructors")
    output = list(resources(rom,eu))
    podium_call = 0xBB0F4
    art.need(eu[0xE040C:0xE0448]==eu[EU_TABLE:EU_TABLE+60]
             and art.literal(rom,0xBB0B4)==BASE+native.P0
             and art.u(rom,podium_call)==native.branch(podium_call,BASE+0x127E4,True),
             "second EU podium vector and USA constructor")
    podium_dispatch = output[-1][1]+len(output[-1][2])

    def selector(address, legacy):
        words = list(struct.unpack("<13I", native.helper()))
        words[2] = native.branch(address+8,BASE+GETTER,True)
        words[8] = native.branch(address+32,BASE+0x127E4)
        return struct.pack("<17I",*words[:9],*legacy,*(BASE+raw for _,raw,_ in output))

    writes = [(DISPATCH,selector(DISPATCH,[BASE+p for p in (native.P0,native.JA,native.KO,native.DG)])),
              (podium_dispatch,selector(podium_dispatch,[BASE+native.P0]*4))]
    writes.extend((raw,blob) for _,raw,blob in output)
    for at,blob in writes:
        art.need(rom[at:at+len(blob)]==b"\xff"*len(blob) and at+len(blob)<=0xD00000, "vacant result allocation")
    for at,blob in writes:
        rom[at:at+len(blob)] = blob
    struct.pack_into("<I",rom,native.CODE,native.branch(native.CODE,BASE+DISPATCH))
    struct.pack_into("<I",rom,podium_call,native.branch(podium_call,BASE+podium_dispatch,True))
    scoreboard(rom,eu,podium_dispatch+68)
    return {name:BASE+raw for name,raw,_ in output}
