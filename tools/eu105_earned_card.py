"""Reuse the European ending artwork on the WonderSwan-only special Tamer Tag."""
import struct

from eu105_interstitials import ORDER, address


def localize_special_card(builder, lang, transfers):
    rom, eu = builder.rom, builder.eu
    # The WSC special banner has the same 56 English tiles and palette as retail GBA.
    us_map, us_tiles, us_pal = 0xdd8aa0, 0xf40d8c, 0xf3bc20
    english_art = address(eu,0xe629c)
    english_map = address(eu,0xe62b0)
    assert rom[us_tiles:us_tiles+56*32] == eu[english_art:english_art+56*32]
    assert rom[us_pal:us_pal+32] == eu[english_art+56*32:english_art+57*32]
    assert struct.unpack_from('<56H',rom,us_map) == tuple(0x21f4+t for t in range(56))
    assert struct.unpack_from('<56H',eu,english_map+7*56) == tuple(0x200+t for t in range(56))

    slot = 4*ORDER[lang]
    start = address(eu,0xe629c+slot)
    tilemap = address(eu,0xe62b0+slot)
    source = struct.unpack_from('<504H',eu,tilemap)
    assert not any(source[:6*28]) and not any(source[9*28:])
    cells = source[6*28:9*28]
    used = [cell for cell in cells if cell]
    assert all(cell < 0x1000 and 0x200 <= (cell & 1023) < 0x238 for cell in used)
    count = max(cell & 1023 for cell in used)-0x200+1
    assert start+32*count <= tilemap
    atlas = builder.add(eu[start:start+32*count])
    # Use the existing palette and character indices. The Spanish punctuation
    # extends one row higher, leaving the original baseline and card art intact.
    remapped = [(0x21f4+(cell & 1023)-0x200) | (cell & 0xc00) if cell else 0 for cell in cells]
    banner = builder.add(struct.pack('<84H',*remapped))
    map_offset = transfers.index(0x08000000+us_map)
    art_offset = transfers.index(0x08000000+us_tiles)
    assert transfers[map_offset:map_offset+4] == [0x08000000+us_map,0x0600fb00,28,2]
    assert transfers[art_offset:art_offset+4] == [0x08000000+us_tiles,0x06003e80,0x380,1]
    transfers[map_offset:map_offset+4] = [banner,0x0600fac0,28,3]
    transfers[art_offset:art_offset+4] = [atlas,0x06003e80,16*count,1]
