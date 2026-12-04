"""Retail European scene backgrounds and animated labels for intro, continue and podium."""
import struct
from analyze_result_language_budget import literal, native_event
from mode23_linker import compose

BASE = 0x08000000
START, END = 0x800000, 0x860000
ORDER = (1, 3, 4, 2)


def word(data, at):
    return struct.unpack_from("<I", data, at)[0]


def address(data, at):
    value = word(data, at) - BASE
    assert 0 <= value < len(data)
    return value


class Builder:
    def __init__(self, rom, eu, start=START, end=END):
        self.rom, self.eu = rom, eu
        self.at, self.end = start, end

    def add(self, data):
        start = self.at
        self.at = (start + len(data) + 3) & ~3
        if self.at > self.end or self.rom[start:self.at] != b'\xff' * (self.at - start):
            raise ValueError("European scene resources overlap existing data")
        self.rom[start:start+len(data)] = data
        return BASE + start

    def sprite(self, pointers):
        p1,p0,p2 = pointers
        data = self.eu
        first, last = min(p1,p0), p2 + 40
        assert first < p2 and last <= len(data) and last-first < 0x8000
        block = bytearray(data[first:last])
        target = BASE + self.at

        def fix(where):
            ptr = address(data, where)
            assert first <= ptr < last
            struct.pack_into("<I",block,where-first,target+ptr-first)
            return ptr

        table, desc = fix(p0), fix(p0+4)
        assert table == p0+16 and data[p0+14:p0+16] == b'\x08\x00'
        atlas = fix(desc+4)
        assert atlas + word(data,desc) <= last
        layout_end = address(data,table+4)
        assert (layout_end-table)%8 == 0
        for slot in range(table,layout_end,8):
            parts = fix(slot+4)
            assert parts+word(data,slot)*4 <= desc

        events = fix(p1)
        first_seq = address(data,events+4)
        assert events == p1+8 and (first_seq-events)%16 == 0
        for index, row in enumerate(range(events,first_seq,16)):
            seq = fix(row+4)
            if word(data,row+8):
                fix(row+8)
            assert word(data,row+12) == 0
            assert seq + word(data,row)*16 <= last
            for frame in native_event(data,p0,p1,index):
                assert frame["layout"] < (layout_end-table)//8
        self.add(block)
        return tuple(target+p-first for p in pointers)

    def select(self, site, original, localized, register, *, output_register=None, font_tail=None, original_opcode=None):
        if original_opcode is None:
            assert literal(self.rom,site,register) == original
        else:
            assert word(self.rom,site) == original_opcode
        assert word(self.rom,site)>>28 == 14
        dest = register if output_register is None else output_register
        assert dest not in (10,12,13,14,15)
        directive = ','.join(str(ptr) for ptr in (*localized,original))
        upload = ""
        if font_tail:
            upload = f"""
            bhi skip_upload
            push {{r2,r4,r5,r8,r12,lr}}
            ldr r4,={font_tail}
            ldr r5,=0x06007c80
            mov r2,#72
            bl 0x08000b84
            pop {{r2,r4,r5,r8,r12,lr}}
            cmp r10,#3
            skip_upload:
            """
        body = f"""
        push {{r10,r12}}
        mrs r12,cpsr
        ldr r10,=0x0300112f
        ldrb r10,[r10]
        sub r10,r10,#0xa4
        cmp r10,#3
        {upload}
        movhi r10,#4
        adr r{dest},variants
        ldr r{dest},[r{dest},r10,lsl #2]
        msr cpsr_f,r12
        pop {{r10,r12}}
        b {BASE+site+4:#x}
        .ltorg
        variants:
        .word {directive}
        """
        code = compose([body],BASE+self.at)[0]
        target = self.add(code)
        delta = target-BASE-site-8
        assert -(1<<25) <= delta < (1<<25) and delta%4==0
        struct.pack_into('<I',self.rom,site,0xea000000 | (delta//4 & 0xffffff))


def apply(rom, eu):
    b = Builder(rom,eu)
    # The donor's first battle-intro sprite stays language-independent.
    for table, original, sites in (
        (0xD47B8,(0x9F828,0x9EA78,0x9F958),(0xB5548,0xB5558,0xB5568)),
        (0xDD010,(0x1B650,0x1B710,0x1BE84),(0xB9714,0xB9724,0xB9734)),
        (0xDD04C,(0x1BEAC,0x1BF5C,0x1CB44),(0xB97AC,0xB97BC,0xB97CC)),
    ):
        groups = []
        en = tuple(address(eu,table+4*j) for j in range(3))
        for lang in ORDER:
            ptrs = tuple(address(eu,table+12*lang+4*j) for j in range(3))
            groups.append(tuple(BASE+i for i in original) if ptrs==en else b.sprite(ptrs))
        for j,site in enumerate(sites):
            b.select(site,BASE+original[j],[g[j] for g in groups],8)
        if table == 0xd47b8:
            # The second player/link interstitial uses a duplicate of the donor vector.
            assert eu[0xf7354:0xf7390] == eu[table:table+60]
            for j,site in enumerate((0xd05c0,0xd05d0,0xd05e0)):
                b.select(site,BASE+original[j],[g[j] for g in groups],8)

    # Stage 7 has lettering inside its otherwise common backdrop. Only replace
    # the extra letter tiles. The rest of the v1.5 stage DMA remains byte-identical.
    stage = bytearray(rom[0x3c988:0x40988])
    stage[0xe2*32:0xf8*32] = eu[0x471dc+0xe2*32:0x471dc+0xf8*32]
    stage_ptr=b.add(stage)
    b.select(0x4034c,0x0803c988,[stage_ptr]*4,4)
    assert rom[0x80140:0x80d40]==eu[0x94a08:0x95608]
    font_tail=b.add(eu[0x95608:0x95728])
    # These DMA counts are halfwords. The maps have 18 rows of 28 cells.
    # Mode 12 also uses the donor's extra accented tiles above the original atlas.
    font = b.add(eu[0x94a08:0x95728])
    b.select(0xBAFEC,0x08080140,[font]*4,4)
    assert word(eu,0xDF7B0)==0xe3a02e69
    b.select(0xBAFF4,0x520,[0x690]*4,2,original_opcode=0xe3a02e52)
    for table,site,old,size,reg,dest in (
        (0x4A870,0x403E8,0x3E608,64,4,4),
        (0x98F94,0x81788,0x80D80,0x480,4,4),
        (0xD453C,0xB530C,0xB3202,62,4,4),
        (0xF6EF4,0xD01B0,0xB3200,64,4,4),
        (0xDCD48,0xB9440,0x1A220,0x4000,4,4),
        (0xDCD5C,0xB9450,0x1B260,1008,4,4),
        (0xDF73C,0xBB018,0xBA3C4,1008,4,4),
        (0xE6274,0xBF24C,0x19530,0x8E0,4,4),
        (0xE6288,0xBF25C,0x19E10,1008,0,4),
        (0xE629C,0xBF298,0xBE6C0,0x700,4,4),
        (0xE62B0,0xBF2A8,0xBEDE0,1008,4,4),
    ):
        # USA's first ending map LDR writes r0 immediately before MOV r0,#0x200.
        # r4 advanced from the preceding tile DMA directly into the matching map.
        if reg != dest:
            assert word(rom,site+8)==0xe3a00c02 and old == 0x19530+0x8e0
        variants=[]
        for lang in ORDER:
            src=address(eu,table+4*lang)
            assert src+size<=len(eu)
            variants.append(b.add(eu[src:src+size]))
        b.select(site,BASE+old,variants,reg,output_register=dest,
                 font_tail=font_tail if site in (0x81788,0xb530c,0xd01b0) else None)
