"""v1.0.5 Options. EU option art is rebuilt from the player's retail cartridge."""
from __future__ import annotations

import struct

from build_options_selector import BASE, assemble, branch, pack_p0, pack_tile
from analyze_language_consumers import pointer, u16, u32
from build_options_korean_poc import EVENTS

GETTER = 0xB00000
LIMIT = 0xC00000
EU_OPTIONS = 0xBEA54
US_OPTIONS = 0xA05E0
US_ASSIST = 0xF19804
OLD_SELECTOR = 0x637000
# Native USA layouts: time, difficulty, easy/normal/hard, sound, erase,
# return, NO and YES. Other USA layouts are numeric or decorative.
LOCAL_LAYOUTS = (0, 4, 5, 6, 7, 8, 19, 20, 30, 31)
# Layout numbers transcribed from the retail European P0, independent of
# the European release's language-selection order.
RETAIL = (
    (33, 36, 37, 38, 39, 40, 34, 35, 41, 42, 32, 31),
    (45, 48, 49, 6, 50, 51, 46, 47, 52, 53, 44, 43),
    (64, 67, 68, 6, 69, 70, 65, 66, 25, 71, 62, 63),
    (56, 59, 37, 38, 39, 60, 57, 58, 25, 61, 54, 55),
)
# IT uses its own FACILE/NORMALE/DIFFICILE presentations with exactly the
# same tiles as the French forms (EU P1 event 38 -> layouts 37/38/39).
ASSIST = (
    ("AIDE", "AIDE AU COMBAT", "D-SPIRIT", "BOSS À 1 PV", "SAUVER", "RETOUR", "NON", "OUI", "ÉCHEC SAUVEGARDE"),
    ("HILFE", "KAMPFHILFE", "D-SPIRIT", "BOSS-KP 1", "SPEICHERN", "ZURÜCK", "AUS", "EIN", "SPEICHERFEHLER"),
    ("AYUDA", "AYUDA DE COMBATE", "D-SPIRIT", "JEFE A 1 PS", "GUARDAR", "VOLVER", "NO", "SÍ", "ERROR AL GUARDAR"),
    ("AIUTI", "AIUTI IN BATTAGLIA", "D-SPIRIT", "BOSS A 1 PV", "SALVA", "INDIETRO", "NO", "SÌ", "ERRORE SALVATAGGIO"),
)
TILES = dict(zip("PLAYTIMEVSOUNDRH", range(16)))
TILES.update({ch: 18+i for i,ch in enumerate("0123456789")})
TILES.update(dict(zip("CBFGJ", range(28,33))))
TILES.update({"K":34, "Z":35, "W":42, "-":43})
ACCENTS = {"É":("E",37),"À":("A",38),"Ü":("U",36),"Í":("I",37),"Ì":("I",38)}


def parts(image, p0, index):
    row = pointer(image, p0) + index*8
    start = pointer(image, row+4)
    return [struct.unpack_from("<Hbb", image, start+4*i) for i in range(u32(image,row))]


def pixels(image, p0, entries):
    atlas = pointer(image, pointer(image,p0+4)+4)
    out = {}
    # Native OAM resolves overlapping objects to the lowest object index.
    for tile, y, x in reversed(entries):
        for dy in range(8):
            sy = 7-dy if tile & 0x8000 else dy
            for dx in range(8):
                sx = 7-dx if tile & 0x4000 else dx
                value = image[atlas+(tile&0x3fff)*32+4*sy+sx//2] >> (4*(sx%2)) & 15
                if value:
                    out[x+dx,y+dy] = value
    return out


def shift(pixel_map, dx=0, dy=0):
    return {(x+dx,y+dy):v for (x,y),v in pixel_map.items()}


def centered(pixel_map, width):
    xs = [x for x,y in pixel_map]
    return shift(pixel_map, (width-max(xs)-min(xs)-1)//2)


def native_text(eu, text):
    out, cursor = {}, 0
    for char in text:
        if char == " ":
            cursor += 3
            continue
        letter, accent = ACCENTS.get(char, (char, None))
        glyph = pixels(eu, EU_OPTIONS, [(TILES[letter], -8, 0)])
        if accent is not None:
            glyph.update(pixels(eu, EU_OPTIONS, [(accent, -16, int(letter=="I")-1)]))
        lo,hi = min(x for x,y in glyph), max(x for x,y in glyph)
        # Share the single outline column between adjacent glyphs like retail.
        for (x,y),color in glyph.items():
            pos = cursor+x-lo,y
            if out.get(pos) != 1:
                out[pos] = color
        cursor += hi-lo+1
    return out


def pack_layouts(raw, maps):
    tiles, indices, layouts = [], {}, []
    for pixel_map in maps:
        xmin,xmax = min(x for x,y in pixel_map),max(x for x,y in pixel_map)
        ymin,ymax = min(y for x,y in pixel_map),max(y for x,y in pixel_map)
        # Align the 8px base letters to a single row even when a French
        # cedilla or Spanish acute accent extends into the adjacent row.
        def origins(dy):
            return {(xmin+((x-xmin)//8)*8, ymin-dy+((y-ymin+dy)//8)*8) for x,y in pixel_map}
        cells=min((origins(dy) for dy in range(8)),key=len)
        row = []
        for x,y in sorted(cells,key=lambda xy:(xy[1],xy[0])):
            tile = pack_tile(pixel_map,x,y)
            if tile not in indices:
                indices[tile]=len(tiles)
                tiles.append(tile)
            row.append((indices[tile],y,x))
        layouts.append(row)
    assert len(tiles)<=256
    return bytes(pack_p0(layouts,tiles,raw))


def add_events(blob, raw, events):
    p1 = BASE+raw+len(blob)
    out = bytearray(blob)
    table = p1+8
    commands = table+len(events)*16
    out.extend(struct.pack("<II",table,0))
    for group in events:
        out.extend(struct.pack("<4I",len(group),commands,0,0))
        commands+=16*len(group)
    for group in events:
        for i in group:
            out.extend(struct.pack("<BBHHHII",1,255,i,0,0,0,0))
    return bytes(out),p1


def apply(rom: bytearray, eu: bytes):
    from hashlib import sha256
    assert sha256(eu).hexdigest() == "2bd62ed8e9a35a4295966f38146bf580bb93c980c62f2541f6aff6cb13d2471b"
    cursor = GETTER

    def put(blob):
        nonlocal cursor
        at = cursor
        cursor = (cursor+len(blob)+3)&~3
        assert cursor<=LIMIT and rom[at:cursor]==b"\xff"*(cursor-at)
        rom[at:at+len(blob)]=blob
        return at

    def change(at, old, new):
        assert len(old)==len(new) and rom[at:at+len(old)]==old,hex(at)
        rom[at:at+len(new)]=new

    def word(at, old, new):
        change(at,struct.pack("<I",old),struct.pack("<I",new))

    # Keep the four-way public reader for unextended resource consumers.
    reader=bytearray(rom[0x633400:0x63341c])
    assert reader[12:16]==struct.pack("<I",0xe3500003)
    struct.pack_into("<I",reader,12,0xe3500007)
    assert put(reader)==GETTER
    change(0x633a40,branch(0x633a40,0x633400),branch(0x633a40,GETTER))
    word(0x633620,0xe3510003,0xe3510007)
    word(0x633e6c,0xe3520003,0xe3520007)

    def eu_map(i):
        return pixels(eu,EU_OPTIONS,parts(eu,EU_OPTIONS,i))

    native_maps=[pixels(rom,US_OPTIONS,parts(rom,US_OPTIONS,i)) for i in range(32)]
    main_banks=[]
    for rows in RETAIL:
        maps=native_maps.copy()
        for old,i in zip(LOCAL_LAYOUTS,rows):
            maps[old]=eu_map(i)
            if i in (34,70):
                # Two long labels would overlap a value/arrow. Wrap before
                # DONNEES / DE SONIDO while retaining every retail glyph.
                split = 80 if i==34 else 52
                maps[old]={(x if x<split else x-split+8,y-5 if x<split else y+3):v
                           for (x,y),v in maps[old].items()}
            elif i in (46,65):
                # Remove four columns of tracking, confined to inter-letter
                # boundaries. Keep the marker and blank between words.
                thresholds=(23,35,65,77) if i==46 else (22,36,61,76)
                letters=[(tile,y,x-sum(x>=boundary for boundary in thresholds))
                         for tile,y,x in parts(eu,EU_OPTIONS,i)]
                maps[old]=pixels(eu,EU_OPTIONS,letters)
            if old in (0,4,8,19,20):
                assert max(x for x,y in maps[old])<=85
        main_banks.append(BASE+put(pack_layouts(cursor,maps)))

    # For tags already dispatched by the USA/JA/KO/DG hook, leave its P1/P2
    # and stack alone. EU P0 layouts match the USA P1 numbering exactly.
    route=cursor
    body="""
        sub r0,r0,#0xa4
        cmp r0,#3
        adrLS r1,banks
        ldrLS r1,[r1,r0,lsl #2]
        strLS r1,[sp,#0x30]
        b 0x086334fc
    banks:
    """+"\n".join(f".word {p}" for p in main_banks)
    put(assemble(body,cursor,16)[0])
    old_bne=0x1a000005
    delta=(route-0x6334e0-8)//4
    word(0x6334e0,old_bne,0x1a000000|(delta&0xffffff))

    # Preserve the original 16 selector images including their ink and bounds.
    # Each of the four events now contains eight choices.
    native_sel=[pixels(rom,OLD_SELECTOR,parts(rom,OLD_SELECTOR,i)) for i in range(16)]
    labels=native_sel[:4]+[pixels(eu,EU_OPTIONS,[p for p in parts(eu,EU_OPTIONS,l[10]) if p[0]!=17]) for l in RETAIL]
    names=native_sel[4:8]+[centered(eu_map(l[11]),56) for l in RETAIL]
    errors=native_sel[8:12]+[centered(native_text(eu,l[8]),56) for l in ASSIST]
    arrows=[native_sel[12]]+[native_sel[13]]*6+[native_sel[15]]
    selector0=cursor
    blob,selector1=add_events(pack_layouts(cursor,labels+names+errors+arrows),cursor,
        [range(i,i+8) for i in range(0,32,8)])
    put(blob)
    word(0x633c70,BASE+OLD_SELECTOR,BASE+selector0)
    word(0x633c74,0x086385a0,selector1)

    shared=[pixels(rom,US_ASSIST,parts(rom,US_ASSIST,i)) for i in range(9,21)]
    banks=bytearray(rom[0xf0a28c:0xf0a2ac])
    for labels in ASSIST:
        p0=cursor
        maps=[native_text(eu,s) for s in labels]+shared
        blob,p1=add_events(pack_layouts(cursor,maps),cursor,[range(21)])
        put(blob)
        banks.extend(struct.pack("<II",BASE+p0,p1))
    table=BASE+put(banks)
    # Replace the original ADR with a branch to a literal load. Its caller
    # still owns LR; the non-linking return resumes the native table lookup.
    at=cursor
    put(assemble(f"ldr r5,table\nb 0x08f0a1f0\ntable: .word {table}",cursor,4)[0])
    word(0xf0a1ec,0xe28f5098,0xea000000|(((at-0xf0a1ec-8)//4)&0xffffff))
    # EU E88B0 selects a 32-cell BG strip drawn on both scrolling borders.
    # 96 USA BG tiles are identical; only Italian Z (3E8) lies beyond them.
    assert rom[0x80140:0x80d40]==eu[0x94a08:0x95608]
    assert rom[0xc1584:0xc15c4]==eu[0xe86c0:0xe8700]
    headings=[]
    for group in (1,3,4,2):  # FR, DE, ES, IT in the port.
        original=pointer(eu,0xeac64+4*group)
        strip=eu[original:original+64]
        cells=struct.unpack("<32H",strip)
        assert all(0x384<=v<0x3e4 or (group==2 and v==0x3e8) for v in cells)
        headings.append(BASE+put(strip))
    z_start=0x94a08+32*(0x3e8-0x384)
    z_tile=BASE+put(eu[z_start:z_start+32])
    heading_loader=cursor
    body=f"""
        push {{r0-r3,r5-r12,lr}}
        mrs r3,cpsr
        push {{r3}}
        bl 0x08b00000
        subs r1,r0,#4
        ldrmi r4,original
        bmi finish
        cmp r0,#7
        bne pick
        ldr r4,zdata
        ldr r5,zdest
        mov r2,#16
        bl 0x08000ba8
        mov r1,#3
    pick:
        adr r3,regions
        ldr r4,[r3,r1,lsl #2]
    finish:
        pop {{r3}}
        msr cpsr_f,r3
        pop {{r0-r3,r5-r12,lr}}
        bx lr
    original: .word 0x080c1584
    zdata: .word {z_tile}
    zdest: .word 0x06007d00
    regions:
    """+"\n".join(f".word {p}" for p in headings)
    put(assemble(body,cursor,28)[0])
    change(0xc16a8,struct.pack("<I",0xe59f40f0),branch(0xc16a8,heading_loader))
    # Include the assist row, staged endonym, arrows and failed save case.
    # Scrolling hides either Return or Time (and its value and arrows).
    option_banks=[(US_OPTIONS,0xa0d68),(0x9f980,0xa02e8),(0x632000,0xa02e8),(0x639000,0xa02e8)]
    option_banks += [(bank-BASE,0xa0d68) for bank in main_banks]
    selector_parts=[len(parts(rom,selector0,i)) for i in range(32)]
    staged_max=max(selector_parts[8+i]+selector_parts[24+i] for i in range(8))
    budgets=[]
    for i,(p0,p1) in enumerate(option_banks):
        et=pointer(rom,p1)
        counts=[]
        for event in EVENTS:
            at=et+16*event
            seq=pointer(rom,at+4)
            counts.append(max(len(parts(rom,p0,u16(rom,seq+16*j+2))) for j in range(u16(rom,at))))
        assist_p0=pointer(rom,table-BASE+i*8)
        assist=[len(parts(rom,assist_p0,k)) for k in range(21)]
        menu=sum(counts)-min(counts[0],counts[4])+assist[0]
        menu+=max(selector_parts[i]+staged_max,selector_parts[16+i])
        sub=sum(assist[1:6])+max(assist[8],assist[19])+assist[20]+max(assist[6:8])
        sub+=max(assist[6],3*max(assist[9:19]))
        assert max(menu,sub)<=127,(i,menu,sub)
        budgets.append((menu,sub))
    return dict(options_end=cursor,selector_p0=selector0,selector_p1=selector1,main_banks=main_banks,
                max_oam=budgets)
