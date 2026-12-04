"""Replay the existing Collection Shoot controller route from a campaign-earned cart."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

from check_eu105_live import MODE, TAG, Player

# Observed controller inputs (angle, power) from a cold boot with an earned
# Collection cart and Guilmon selected. Every decision is replayed in sequence.
VICTORY = (
    ((248,75),(136,75)), ((16,66),), ((248,75),(80,66),(136,75)),
    ((248,66),(224,66),(136,75)), ((8,75),(144,75)),
    ((16,45),(88,75),(224,66),(176,75)), ((248,45),(152,66),(152,75)),
)

def read_route():
    source = Path(__file__).with_name("bizhawk_probe_collection_seven_round_v90.lua").read_text()
    table, = re.findall(r"local plan=([^\n]+)", source)
    return {int(index): [tuple(map(int, shot.split(","))) for shot in re.findall(r"\{([\d,]+)\}", shots)]
            for index, shots in re.findall(r"\[(\d+)\]=\{((?:\{\d+,\d+,\d+,\d+\},?)+)\}", table)}


def enter_shoot(p,lang,snap):
    p.root()
    assert p.byte(TAG) == 0xA0+lang
    p.choose(4)
    p.until(lambda: p.byte(p.task(0x1000)+0x1C)==2, "collection")
    p.wait(88)
    p.press("Down")
    p.wait(16)
    assert p.byte(p.task(0x1000)+0x1D)==1 and p.g.read16(0x03002AC8+14)==9
    snap("selected")
    p.choose(1)
    p.until(lambda:p.g.read16(MODE)==4, "selection")
    p.wait(95)
    snap("character")
    for _ in range(60):
        if p.g.read16(MODE)==23:
            return
        p.press("A")
    raise RuntimeError("Shoot did not start")


def verify_victory(p,out):
    p.until(lambda:p.word(p.task(0x1000))==0x08DB29DC,"first decision")
    h = p.task(0x1000)
    ctx = h+24
    rounds = []
    for n in range(7):
        assert p.byte(ctx+0x2a)==n
        for target,power in VICTORY[n]:
            fired = False
            for _ in range(2500):
                cb = p.word(h)
                if (cb==0x08DB29DC and fired) or cb==0x08DB2850:
                    break
                button = 0
                if cb==0x08DB29DC:
                    angle = p.g.read16(p.word(ctx+12)+40)&255
                    button = "A" if angle//8==target//8 else ("Left" if (target-angle)%256<128 else "Right")
                elif cb==0x08DB2A24 and p.byte(ctx+0x2F)>=power:
                    button, fired = "A",True
                p.wait(1,button)
            assert fired
        assert p.word(h)==0x08DB2850 and not p.g.read16(ctx+0x24)&2
        rounds.append(n+1)
        p.wait(1,"A")
        if n<6:
            p.until(lambda:p.word(h)==0x08DB29DC,"next round",3000)
    p.until(lambda:p.word(h)==0x08DB294C,"seven-round completion")
    pending = p.byte(0x03002328)
    assert pending&16
    p.wait(75)
    p.g.screen().save(out/"completion.png")
    p.until(lambda:p.g.read16(MODE)==20,"scene retirement")
    p.title()
    p.wait(55)
    p.g.screen().save(out/"returned.png")
    earned = p.g.save()
    (out/"cleared.sav").write_bytes(earned)
    return {"rounds":rounds,"won":True,"returned":True,"pending_reward":pending,
            "saved_sha256":hashlib.sha256(earned).hexdigest()}


def capture(core, rom, save, lang, out, victory=False):
    out.mkdir(exist_ok=True, parents=True)
    p = Player(core, rom, save)
    route = read_route()
    evidence = {"rom": hashlib.sha256(rom.read_bytes()).hexdigest(),
                "save": hashlib.sha256(save.read_bytes()).hexdigest(), "rounds": [], "callbacks": {}}
    def snap(name):
        p.g.screen().save(out / (name+".png"))
    try:
        enter_shoot(p,lang,snap)
        if victory:
            evidence.update(verify_victory(p,out))
            p.g.close()
            p = Player(core,rom,out/"cleared.sav")
            p.root()
            assert p.byte(TAG)==0xA0+lang
            p.choose(4)
            p.until(lambda: p.byte(p.task(0x1000)+0x1C)==2,"collection after restart")
            p.wait(88)
            assert p.g.read16(0x03002AC8+14)==9
            evidence["collection_after_restart"] = True
            return
        header = previous = 0
        started = None
        active = None
        shift = 0
        prior_round = -1
        first = {}
        exit_frame = None
        turn = 0
        for frame in range(45000):
            mode = p.g.read16(MODE)
            button = 0
            if mode != 23:
                if exit_frame is None:
                    exit_frame = frame
                    evidence["exit_mode"] = mode
                if mode == 3:
                    p.title()
                    p.wait(55)
                    snap("returned")
                    evidence["returned"] = True
                    break
                p.wait(1)
                continue
            if not header:
                header = p.task(0x1000)
            if not header:
                p.wait(1)
                continue
            ctx = header+24
            cb = p.word(header)
            if cb != previous:
                previous = cb
                if cb not in first:
                    first[cb] = frame
                    evidence["callbacks"][hex(cb)] = frame
            if frame-first[cb] in (0, 18, 65, 125):
                snap(f"cb-{cb:08x}-{frame-first[cb]:03d}")
            if cb==0x08DB2850:
                state = "round-loss" if p.g.read16(ctx+0x24)&2 else "round-win"
                snap(state)
            if cb == 0x08DB2970 and started is None:
                started = frame
            if started is not None:
                elapsed = frame-started
                n = p.byte(ctx+0x2A)
                if n < 7 and n!=prior_round:
                    evidence["rounds"].append(n+1)
                    turn, active, prior_round = 0, None, n
                if cb == 0x08DB29DC:
                    me = p.word(ctx+12)+24
                    if not active:
                        shots = route[n]
                        if turn<len(shots):
                            then, angle, power, shift = shots[turn]
                            if elapsed >= then:
                                active = (angle, power)
                        else:
                            actors = [p.word(ctx+12+4*i)+24 for i in range(1,p.byte(ctx+0x2B))]
                            def sx(at):
                                return (p.g.read16(at)^0x8000)-0x8000
                            dxdy = [(sx(a+4)-sx(me+4), sx(a+6)-sx(me+6)) for a in actors if not p.g.read16(a)&1]
                            if dxdy:
                                dx,dy = min(dxdy, key=lambda d:d[0]**2+d[1]**2)
                                active = (round(math.atan2(dy,dx)*16/math.pi)*8%256,75)
                        if active:
                            turn += 1
                            evidence.setdefault("shots", []).append([n,elapsed,*active])
                    if active:
                        polar = p.g.read16(me+16)&255
                        target = active[0]
                        button = "A" if polar//8==target//8 else ("Left" if (target-polar)%256<128 else "Right")
                elif cb==0x08DB2A24 and active and p.byte(ctx+0x2F)>=active[1]:
                    button, active = "A", None
                elif cb==0x08DB2850 and (elapsed+(917 if n<=1 else shift-1867))%25==0:
                    button = "A"
            p.wait(1,button)
        assert evidence.get("returned"), evidence
        evidence["won"] = hex(0x08DB294C) in evidence["callbacks"]
        assert evidence["won"] or hex(0x08DB2904) in evidence["callbacks"]
    finally:
        (out/"trace.json").write_text(json.dumps(evidence, indent=2))
        p.g.close()
    print(lang, evidence["rounds"], "won", evidence["won"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("core","rom","save","out"):
        parser.add_argument("--"+key, type=Path, required=True)
    parser.add_argument("--lang",type=int,choices=range(4,8),required=True)
    parser.add_argument("--victory",action="store_true")
    capture(**vars(parser.parse_args()))
