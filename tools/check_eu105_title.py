"""Verify installed ARM title language dispatch, counter tile sequence and positions."""
from argparse import ArgumentParser
from pathlib import Path

from verify_shoot_static_companion_clear import Machine

TITLE = 0x08090A18
FONT = 0x08F31504
EMIT = 0x08FB0904
END = 0x08FB08AC
TAG = 0x0300112F
PAYLOAD = 0x02011900


def check(rom):
    words = (("VICTOIRE","VICTOIRES"), ("SIEG","SIEGE"),
             ("VICTORIA","VICTORIAS"), ("VITTORIA","VITTORIE"))
    ids = list(range(8))+[-1,8]
    cases = 0
    for lang in ids:
        cpu = Machine(rom,3,0xA0000010)
        cpu.put(TAG,0xA0+lang,1)
        previous = cpu.r[:15]
        flags = cpu.cpsr
        cpu.run(TITLE,{0x08090A1C})
        active = lang if 0<=lang<8 else 0
        assert cpu.r[8] == cpu.get(0x08A00034+active*4)
        assert cpu.r[:8]+cpu.r[9:15] == previous[:8]+previous[9:15] and cpu.cpsr == flags
        for n in (0,1,2,10,11,100,101,999):
            cpu.r[4] = PAYLOAD
            digits = f'{n:03d}'
            for i, ch in enumerate(digits):
                cpu.put(PAYLOAD+0x2C+i, ord(ch), 1)
            if 4<=lang<8:
                plural = n>1 if lang==4 else n!=1
                word = words[lang-4][plural]
            else:
                word = 'WIN[S]'
            pc = 0x08FB0860
            for i,ch in enumerate(digits+word):
                assert cpu.run(pc,{EMIT,END}) == EMIT
                assert cpu.r[:4] == [FONT+(ord(ch)-32)*32,2+8*i+8*(i>=3),2,0xE000]
                pc = cpu.r[14]
            assert cpu.run(pc,{EMIT,END}) == END
            cases+=1
    return cases


if __name__=='__main__':
    parser=ArgumentParser(description=__doc__)
    parser.add_argument('rom',type=Path)
    print('PASS',check(parser.parse_args().rom.read_bytes()),'title counter and original font cases')
