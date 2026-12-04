"""Bind European retail start/finish art to the WSC-only Digimon Shoot scene."""
import struct

import analyze_result_language_budget as art
from eu105_interstitials import BASE, ORDER, Builder, address, word
from eu105_native import pack, resource

START_BANK = 0x3A41A0
RESULT_BANK = 0xA1730
SHOOT_START = 0xE07194
SHOOT_MESSAGE = 0xE07188


def atlas(data, p0):
    desc = address(data, p0+4)
    first = address(data, desc+4)
    size = word(data, desc)
    return [data[j:j+32] for j in range(first, first+size, 32)]


def pixel_label(rom, p0, layout):
    return art.compose(art.native_parts(rom,p0,layout),atlas(rom,p0))


def defeat_letters(eu, rom):
    # The four donors do not have a LOSE result event. Reuse retail DRAW
    # lettering pixel for pixel, with the original blue palette and white edge.
    specs = (
        (0,{"D":(0,16)}),
        (1,{"N":(73,84),"U":(86,97),"L":(99,109)}),
        (2,{"P":(0,13),"A":(14,28),"R":(30,43),"E":(45,57),"G":(59,72),"I":(89,95),"O":(97,109)}),
        (4,{"T":(58,71)}),
    )
    letters = {}
    def take(image, regions):
        left = min(x for x,y in image)
        for c,(lo,hi) in regions.items():
            letters[c] = {(x-left-lo,y):ink for (x,y),ink in image.items() if lo<=x-left<=hi}
    for bank,regions in specs:
        take(pixel_label(eu,address(eu,RESULT_BANK+12*bank+4),1), regions)
    take(pixel_label(rom,address(rom,SHOOT_MESSAGE+4),15), {"S":(36,52)})
    return letters


def defeat_label(letters, text):
    image = {}
    cursor = 0
    for c in text:
        glyph = letters[c]
        image.update({(cursor+x,y):ink for (x,y),ink in glyph.items()})
        cursor += max(x for x,y in glyph)+2
    return {(x-cursor//2,y):ink for (x,y),ink in image.items()}


def sprites(b):
    start_views, result_views = [], []
    start_data = tuple(word(b.rom,SHOOT_START+i) for i in (0,4,8))
    message_data = tuple(word(b.rom,SHOOT_MESSAGE+i) for i in (0,4,8))
    assert resource(b.rom,start_data[1]-BASE)==resource(b.eu,address(b.eu,START_BANK+4))
    letters = defeat_letters(b.eu,b.rom)
    for idx,text in zip(ORDER,("PERDU","NIEDERLAGE","DERROTA","PERSO")):
        bank = START_BANK+12*idx
        p0,p2 = address(b.eu,bank+4),address(b.eu,bank+8)
        frames,tiles = resource(b.eu,p0)
        assert len(frames)==2 and max(map(len,frames))<=48 and len(tiles)<255
        start = b.add(pack(frames,tiles,b.at,5))
        palette = b.add(b.eu[p2:p2+40])
        start_views.append(b.add(struct.pack("<3I",start_data[0],start,palette)))

        p0 = message_data[1]-BASE
        frames = [art.native_parts(b.rom,p0,i) for i in range(16)]
        tiles = atlas(b.rom,p0)
        eu0 = address(b.eu,RESULT_BANK+12*idx+4)
        local_pal = address(b.eu,RESULT_BANK+12*idx+8)
        old_pal = message_data[2]-BASE
        assert b.eu[local_pal:local_pal+40]==b.rom[old_pal:old_pal+40]
        for layout, image in ((0,pixel_label(b.eu,eu0,0)),(15,defeat_label(letters,text))):
            grid = min(((gx,gy) for gx in range(8) for gy in range(8)),
                       key=lambda g:len({((x-g[0])//8,(y-g[1])//8) for x,y in image}))
            parts,extra = art.pack_exact(image,grid)
            new = []
            for flags,y,x in parts:
                tile = extra[flags&255]
                if tile not in tiles:
                    tiles.append(tile)
                new.append((0x400|tiles.index(tile),y,x))
            assert art.compose(new,tiles)==image and len(new)<=38
            frames[layout] = new
        # Object range 1..255 is the private message area. First actor is at 256.
        assert len(tiles)<256
        message = b.add(pack(frames,tiles,b.at,5))
        result_views.append(b.add(struct.pack("<3I",message_data[0],message,message_data[2])))
    b.select(0xDB2D60,BASE+SHOOT_START,start_views,1)
    b.select(0xDB2D50,BASE+SHOOT_MESSAGE,result_views,1)


def backgrounds(b):
    # The EU end-screen banks use the very same 28x18 cells and tile base.
    # Keep the WSC constructors' original fixed-size upload and padding.
    # Final congratulations uses a 28-cell row copy. Game Over uses 32x32 DMA.
    for table,tiles_at,map_at,size,t_site,m_site,mreg,padded in (
        (0xE6274,0xEE3C20,0xE90CE0,0x8E0,0xDB3038,0xDB3048,0,True),
        (0xE629C,0xE27540,0xF44400,0x700,0xDB30F8,0xDB3108,6,False),
    ):
        tiles, maps = [], []
        for i in (0,*ORDER):
            g,mp = address(b.eu,table+4*i),address(b.eu,table+20+4*i)
            cells = struct.unpack_from("<504H",b.eu,mp)
            used = max(v&1023 for v in cells)-512+1
            assert all((v&1023)==0 or 512<=(v&1023)<512+size//32 for v in cells)
            tileset = bytes(b.eu[g:g+used*32]).ljust(size,b"\0")
            tilemap = b.eu[mp:mp+1008]
            if padded:
                tilemap = b"".join(tilemap[y*56:y*56+56]+struct.pack("<4H",*([512]*4)) for y in range(18))
                tilemap += struct.pack("<448H",*([512]*448))
            if i==0:
                assert tileset==b.rom[tiles_at:tiles_at+size] and tilemap==b.rom[map_at:map_at+len(tilemap)]
            else:
                tiles.append(b.add(tileset))
                maps.append(b.add(tilemap))
        b.select(t_site,BASE+tiles_at,tiles,0)
        b.select(m_site,BASE+map_at,maps,mreg)


def apply(rom,eu):
    b = Builder(rom,eu,0xC40000,0xC80000)
    sprites(b)
    backgrounds(b)
