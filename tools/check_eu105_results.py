"""Capture a real first battle and its regional result using the in-game assist setting."""
import argparse
import hashlib
import json
import struct
import zlib
from pathlib import Path

from check_eu105_live import MODE, TAG, Player
from eu105_results import BASE, DISPATCH


def capture(core, rom, out, language, campaign=False, draw=False):
    out.mkdir(parents=True, exist_ok=True)
    score = {4:12, 5:10, 6:10, 7:9}[language]
    p = Player(core, rom)
    try:
        p.options()
        p.row(4)
        for _ in range(language):
            p.press("Right")
        p.press("A")
        p.title()
        assert p.byte(TAG) == 0xA0 + language
        p.options()
        p.row(0)
        p.press("Left")
        p.row(1)
        p.press("Right")
        assert p.byte(0x0300231F) == 2
        p.row(5)
        p.press("A")
        if draw:
            for _ in range(score+1):
                p.press("Right")
            p.wait((40-score)*16) # Equal input timing for draw fixtures.
        else:
            for _ in range(11):
                p.press("R")
        p.press("Down")
        p.press("Right")
        assert p.g.read16(p.task(0x1500)+0x18+250) == (1025+score if draw else 2024)
        p.press("Down")
        p.press("A")
        p.press("Down")
        p.press("A")
        p.root()
        p.choose(0)
        p.wait(26)
        p.choose(0)
        p.until(lambda: p.g.read16(MODE) == 4, "character")
        p.wait(70)
        p.g.screen().save(out/"portrait.png")
        p.press("A")
        for _ in range(110):
            if p.g.read16(MODE) == 7:
                break
            p.press("A")
        assert p.g.read16(MODE) == 7
        start = p.g.lib.cable_gba_frame()
        p.until(lambda: p.g.read16(MODE)==8, "battle result", limit=9500)
        p.wait(60 if draw else 360)
        task = p.task(0x1500) + 0x18 + 12
        at = task + 0x48
        pointer = p.word(BASE + DISPATCH + 36 + language*4)
        assert p.g.read16(MODE)==8 and p.word(at)==pointer
        if draw:
            actual = (p.byte(0x0300475E), p.byte(0x0300475F))
            assert actual == (score,score) and p.g.read16(task+0xE)==1, ("expected tie",score,actual)
            p.wait(200)
            p.g.screen().save(out/"draw.png")
            p.wait(135)
            assert p.word(task+0x50+0x48)==pointer and p.g.read16(task+0x50+0xE)==3
            p.g.screen().save(out/"last-chance.png")
            # After the tie display, the game starts the sudden-death battle.
            p.until(lambda: p.g.read16(MODE)==7, "last-chance rematch", limit=1600)
        else:
            p.g.screen().save(out/"result.png")
            if not campaign:
                p.wait(54)
                assert p.g.read16(MODE)==8
                p.g.screen().save(out/"score.png")
        info = dict(sha256=hashlib.sha256(rom.read_bytes()).hexdigest(), language=language,
                    battle_frame=start, result_frame=p.g.lib.cable_gba_frame(), result_resource=hex(pointer),
                    guest_writes=0, window=False)
        if campaign:
            info["finish"] = finish(p, pointer, out)
            p.title()
            cart = p.g.save()
            (out/"earned.sav").write_bytes(cart)
            # GBA serial EEPROM presents big-endian eight-byte blocks on the wire.
            save = b"".join(cart[k:k+8][::-1] for k in range(0,272,8))
            assert save[15]==0xA0+language and sum(save[:192])==struct.unpack_from("<I",save,192)[0]
            assert save[216:224]==b"BS15TAG\x01" and zlib.crc32(save[224:268])==struct.unpack_from("<I",save,268)[0]
            ranks=struct.unpack_from("<11H",save,242)
            assert any(ranks), ("no earned campaign tag",save[224:268].hex())
            info["earned_save_sha256"]=hashlib.sha256(cart).hexdigest()
            info["rank_counts"]=ranks
        (out/"report.json").write_text(json.dumps(info, indent=2))
    finally:
        p.g.close()
    if campaign:
        restored = Player(core,rom,cart)
        try:
            restored.root()
            assert restored.byte(TAG)==0xA0+language
            restored.choose(4)
            restored.until(lambda: restored.byte(restored.task(0x1000)+0x1C)==2, "unlocked Collection")
            restored.wait(88)
            restored.g.screen().save(out/"unlocked-collection.png")
            restored.choose(0)
            restored.until(lambda: restored.g.read16(MODE)==22,"earned tag review")
            restored.wait(100)
            restored.g.screen().save(out/"earned-tag.png")
            info["reopened_earned_save"]=True
            (out/"report.json").write_text(json.dumps(info,indent=2))
        finally:
            restored.g.close()


def finish(p, pointer, out):
    stage_modes = []
    prior = ()
    active = None
    boss_start = None
    podium = ending = False
    for step in range(145000):
        mode, stage = p.g.read16(MODE), p.byte(0x0300231E)
        if active != (mode, stage):
            active = (mode,stage)
            age = 0
            boss_start = None
            stage_modes.append((step, mode, stage))
            (out/"route.json").write_text(json.dumps(stage_modes))
        else:
            age += 1
        keys = []
        if mode == 7:
            x, y = p.word(0x0300489C), p.word(0x030048A0)
            controller, battle = p.word(0x03004510), p.word(0x03004514)
            live = (0x02010018 <= x <= 0x02013900 and 0x02010018 <= y <= 0x02013900
                    and 0x02010000 <= controller <= 0x02013900 and 0x02010000 <= battle <= 0x02013900
                    and p.word(controller)==0x08374FF4 and p.word(battle)==0x083735BC
                    and p.byte(0x03004529)&7==0)
            if live:
                if boss_start is None:
                    boss_start = step
                boss_age = step - boss_start
                t = 87296+boss_age if stage==7 else step
                keys = [key for key,on in (("A",t%97<7),("B",t%29<7),("Right",t%720<300),
                                          ("Left",360<=t%720<660)) if on]
                if (stage==7 and boss_age>250) or stage==11:
                    def signed(value):
                        return (value+0x8000)%0x10000-0x8000
                    px = signed(p.g.read16(x+0x34))
                    dx = signed(p.g.read16(y+0x34))-px
                    dy = signed(p.g.read16(y+0x36))-signed(p.g.read16(x+0x36))
                    direction = 4352-px if stage==11 and boss_age<100 else dx
                    right, left = direction>320, direction< -320
                    jump = stage==7 and dy<32 and t%61<6
                    attack = t%17<5 if stage==7 else boss_age%31<4
                    if stage==11 and abs(dx)>95 and (dx>0)!=bool(p.g.read16(x+0xB4)&0x4000) and not any(k in prior for k in ("Left","Right")):
                        right, left = dx>0, dx<0
                    keys=[k for k,on in (("Right",right),("Left",left),("A",jump),("B",attack)) if on]
        elif mode==12 and age==400:
            assert p.word(0x0201D1E0+0x48)==pointer
            p.g.screen().save(out/"podium.png")
            podium=True
        elif mode==11 and age==180:
            p.g.screen().save(out/"ending.png")
            ending=True
        elif mode==3 and podium and ending:
            p.g.screen().save(out/"title-return.png")
            return stage_modes
        elif mode==9:
            p.g.screen().save(out/"continue.png")
            raise AssertionError(f"Continue at stage {stage}")
        elif mode in (4,5,6,8,11,12,13,20):
            keys=["A"] if step%32<3 else []
        p.wait(1,keys)
        prior=keys
    raise AssertionError("Campaign frame bound reached")


def gallery(root):
    """Combine native-sized captures only after checking every source ROM hash."""
    from PIL import Image, ImageDraw, ImageFont
    from check_eu105_live import LANGS
    verification = root/"verification.json"
    if not verification.exists():
        verification = root.parent/"verification.json"
    expected = json.loads(verification.read_text())["candidate_sha256"]
    try:
        face = ImageFont.truetype("DejaVuSans.ttf", 24)
    except OSError:
        face = ImageFont.truetype("segoeui.ttf", 24)
    sheets = {
        "battle-ending": (("campaign","result","Victory"),("draw","draw","Draw"),
                          ("draw","last-chance","Last chance"),("score","score","Score"),
                          ("campaign","podium","Podium"),("campaign","ending","Ending")),
        "earned-collection": (("campaign","unlocked-collection","Collection after restart"),
                              ("campaign","earned-tag","Earned Tamer Tag")),
    }
    for stem, rows in sheets.items():
        image = Image.new("RGB", (1980, 50+370*len(rows)), "#191b22")
        labels = ImageDraw.Draw(image)
        for i in range(4):
            language = i + 4
            x = 12 + i*492
            labels.text((x,6),LANGS[language],fill="white",font=face)
            for j,(category,scene,label) in enumerate(rows):
                y = 46 + j*370
                folder = root/category/str(language)
                report = json.loads((folder/"report.json").read_text())
                assert report["sha256"]==expected and report["language"]==language and report["guest_writes"]==0
                if stem=="earned-collection":
                    assert report["reopened_earned_save"]
                labels.text((x,y),label,fill="#e0c984",font=face.font_variant(size=22))
                with Image.open(folder/(scene+".png")) as frame:
                    assert frame.size==(240,160)
                    image.paste(frame.resize((480,320),Image.Resampling.NEAREST),(x,y+30))
        image.save(root/(stem+"-4lang.png"))
        image.thumbnail((988,1140),Image.Resampling.NEAREST)
        image.save(root/(stem+"-overview.png"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("core","rom","out"):parser.add_argument("--"+key,type=Path,required=True)
    parser.add_argument("--language",type=int,choices=range(4,8),required=True)
    parser.add_argument("--campaign",action="store_true")
    parser.add_argument("--draw",action="store_true")
    args=parser.parse_args()
    capture(args.core,args.rom,args.out,args.language,args.campaign,args.draw)
