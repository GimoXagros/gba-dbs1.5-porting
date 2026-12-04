"""Drive language selection, save/reboot and capture real frames with the windowless mGBA core."""
import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from gba_dark_link import GameBoyAdvance

LANGS = ("English", "Japanese", "Korean", "Digicode", "Français", "Deutsch", "Español", "Italiano")
MODE = 0x03002310
TAG = 0x0300112F


class Player:
    def __init__(self, core, rom, save=None):
        self.g = GameBoyAdvance(core, rom, save)

    def wait(self, count, key=0):
        self.g.set_keys(key)
        deadline = self.g.lib.cable_gba_clock() + count * 280896
        self.g.lib.cable_gba_until(deadline)

    def press(self, key):
        self.wait(3, key)
        self.wait(13)

    def byte(self, at):
        return self.g.read16(at & ~1) >> (8 * (at % 2)) & 255

    def word(self, at):
        return self.g.read16(at) + (self.g.read16(at+2) << 16)

    def task(self, priority):
        for slot in range(52):
            at = 0x02010000 + slot * 0x118
            if self.g.read16(at + 16) & 2 and self.word(at+4) == priority:
                return at
        return 0

    def until(self, predicate, label, limit=3600):
        for _ in range(limit // 4):
            if predicate():
                return
            self.wait(4)
        raise RuntimeError(f"{label}: mode {self.g.read16(MODE)}, frame {self.g.lib.cable_gba_frame()}")

    def title(self, prompt=True):
        callback = 0x08090C7C if prompt else 0x08DFE048
        self.until(lambda: self.g.read16(MODE) == 3 and (t := self.task(0x1000)) and self.word(t) == callback, "title")
        self.wait(6)

    def root(self):
        self.title()
        for _ in range(20):
            self.press("Start")
            if self.word(self.task(0x1000)) != 0x08090C7C:
                break
        self.title(False)
        self.wait(20)

    def choose(self, choice):
        t = self.task(0x1000)
        for _ in range(8):
            if self.byte(t+0x1d) == choice:
                self.press("A")
                return
            self.press("Down")
        raise AssertionError("Title choice unreachable")

    def options(self):
        self.root()
        self.choose(2)
        self.until(lambda: self.g.read16(MODE) == 14 and self.task(0x1500), "Options entry")
        self.wait(45)

    def row(self, index):
        for _ in range(8):
            if self.g.read16(0x0300473e) == index:
                return
            self.press("Down")
        raise AssertionError("Options row unreachable")


def capture(core, rom, out, lang):
    out.mkdir(exist_ok=True, parents=True)
    p = Player(core, rom)
    try:
        p.options()
        p.row(4)
        task = p.task(0x1500)
        for _ in range(lang):
            p.press("Right")
        assert p.g.read16(task+0x18) == lang, ("staged", lang, p.g.read16(task+0x18))
        p.press("A")
        p.title()
        assert p.byte(TAG) == 0xa0+lang
        saved = p.g.save()
        assert saved
        (out/'language.sav').write_bytes(saved)
    finally:
        p.g.close()
    p = Player(core, rom, saved)
    def shot(name):
        p.g.screen().save(out/(name+'.png'))
    try:
        p.title()
        assert p.byte(TAG) == 0xa0+lang, "language was lost on cold restart"
        # The title background stays still while the Start prompt blinks.
        p.wait(68)
        frames = []
        for _ in range(32):
            frame = p.g.screen()
            crop = frame.crop((35,99,205,121))
            brightness = sum((k % 256)*count for k,count in enumerate(crop.histogram()))
            frames.append((brightness,frame))
            p.wait(2)
        max(frames,key=lambda pair:pair[0])[1].save(out/"title.png")
        p.root()
        shot("root")
        p.choose(4)
        p.until(lambda: p.byte(p.task(0x1000)+0x1c)==2,"collection menu animation")
        p.wait(88)
        shot("collection")
        p.choose(0)
        p.until(lambda: p.g.read16(MODE) == 22, "Tamer Tag entry")
        p.wait(100)
        shot("tag")
    finally:
        p.g.close()
    p = Player(core, rom, saved)
    try:
        p.options()
        shot("options")
        p.row(5)
        p.press("A")
        p.wait(30)
        assert p.byte(p.task(0x1500)+0x18+248) == 1
        shot("assist")
    finally:
        p.g.close()
    p = Player(core, rom, saved)
    try:
        p.root()
        p.choose(1)
        p.until(lambda: p.byte(p.task(0x1000)+0x1c)==1,"versus menu animation")
        p.wait(88)
        shot("versus")
        p.press("B")
        p.until(lambda: p.byte(p.task(0x1000)+0x1c)==0,"return from versus submenu")
        p.wait(88)
        p.choose(0)
        p.until(lambda: p.g.read16(MODE)==4, "character select")
        p.wait(95)
        shot("portrait")
    finally:
        p.g.close()
    return hashlib.sha256(saved).hexdigest()


def check_previous_save(core, previous, rom, lang):
    previous_player = Player(core, previous)
    try:
        previous_player.options()
        previous_player.row(4)
        for _ in range(lang):
            previous_player.press("Right")
        previous_player.press("A")
        previous_player.title()
        assert previous_player.byte(TAG) == 0xa0 + lang
        save = previous_player.g.save()
    finally:
        previous_player.g.close()

    player = Player(core, rom, save)
    try:
        player.options()
        player.row(4)
        task = player.task(0x1500)
        assert player.g.read16(task + 0x18) == lang
        for step in range(1, 9):
            player.press("Left")
            assert player.g.read16(task + 0x18) == max(0, lang-step)
        for step in range(1, 9):
            player.press("Right")
            assert player.g.read16(task + 0x18) == min(7, step)
        for _ in range(7-lang):
            player.press("Left")
        player.press("A")
        player.title()
        assert player.byte(TAG) == 0xa0 + lang
    finally:
        player.g.close()


def sheet(root, scenes, languages, dest):
    scale = 2
    w, h = 240*scale, 160*scale
    canvas = Image.new('RGB', ((w+8)*len(languages)+8,(h+27)*len(scenes)+30), '#202329')
    draw = ImageDraw.Draw(canvas)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 17)
    except OSError:
        font = ImageFont.truetype("segoeui.ttf", 17)
    for i, lang in enumerate(languages):
        x = 8+i*(w+8)
        draw.text((x,6),LANGS[lang],fill='white',font=font)
        for j, scene in enumerate(scenes):
            y = 30+j*(h+27)
            draw.text((x,y),scene,fill='#d8dde5',font_size=15)
            with Image.open(root/str(lang)/(scene+'.png')) as frame:
                canvas.paste(frame.resize((w,h),Image.Resampling.NEAREST),(x,y+19))
    canvas.save(dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('core','rom','out'):
        parser.add_argument('--'+key, required=True, type=Path)
    parser.add_argument('--lang',required=True,type=int,choices=range(8))
    parser.add_argument('--previous',type=Path,help='Also import this v1.0.4 ROM’s saved language (0–3)')
    args = parser.parse_args()
    if args.previous and args.lang < 4:
        check_previous_save(args.core, args.previous, args.rom, args.lang)
    print(json.dumps({'lang':args.lang,'save_sha256':capture(args.core,args.rom,args.out/str(args.lang),args.lang)}))
