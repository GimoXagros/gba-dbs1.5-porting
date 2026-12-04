"""Build the eight-language candidate from verified v1.0.4 and original European retail data."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile

import eu105_options
import eu105_character_events
import eu105_interstitials
import eu105_dark_wait
import eu105_native
import eu105_stage_caption
import eu105_shoot_gauge
import eu105_shoot_locale
import eu105_results
import eu105_tag_text
import eu105_title

BASE = "fa46fc35a84559c89cfe0d9bd3df0e5c6657c00a7287c878a69470812ee5b9b5"
EU = "2bd62ed8e9a35a4295966f38146bf580bb93c980c62f2541f6aff6cb13d2471b"
US = "996de33330ac729d10d761d1901e7a335191c9503b0470569e8f294acf6618ed"


def checked(path, expected):
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"Unexpected input revision: {path.name}")
    return data


def build(base, europe):
    rom = bytearray(base)
    for module in (eu105_options, eu105_title, eu105_results, eu105_tag_text,
                   eu105_interstitials, eu105_native, eu105_stage_caption, eu105_dark_wait,
                   eu105_character_events, eu105_shoot_gauge, eu105_shoot_locale):
        before = bytes(rom)
        module.apply(rom, europe)
        if len(rom) != len(base):
            raise ValueError(f"{module.__name__} changed the cartridge size")
        for start in range(0, len(rom), 4096):
            end = start + 4096
            if before[start:end] != rom[start:end] and base[start:end] != before[start:end]:
                if any(old != new and old != original for old,new,original in
                       zip(before[start:end], rom[start:end], base[start:end])):
                    raise ValueError(f"Overlapping locale writes in block {start:x}")
    return bytes(rom)


def package(flips, sources, candidate, output):
    reports = {}
    image = candidate.read_bytes()
    for region, original in sources.items():
        other = sources["EUR" if region == "USA" else "USA"]
        name = f"DBS15-GBA-v1.0.5-{region}.bps"
        with tempfile.TemporaryDirectory(dir=output) as tmp:
            patch, result = Path(tmp)/name, Path(tmp)/'verified.gba'
            def run(*args,check=True):
                return subprocess.run([flips, *args],check=check,capture_output=True)
            run('--create','--bps',original,candidate,patch)
            run('--apply',patch,original,result)
            if result.read_bytes() != image:
                raise ValueError(f"{region} patch does not reproduce candidate")
            result.unlink()
            rejected = run('--apply',patch,other,result,check=False)
            if rejected.returncode == 0 or result.exists():
                raise ValueError(f"{region} patch accepted mismatched input")
            raw = patch.read_bytes()
            (output/name).write_bytes(raw)
            reports[region] = dict(bps_sha256=sha256(raw).hexdigest(),bytes=len(raw),
                                   roundtrip=True,wrong_region_rejected=True)
    return reports


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("base","eur","out"):
        p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--usa",type=Path)
    p.add_argument("--flips",type=Path)
    a = p.parse_args()
    if bool(a.usa) != bool(a.flips):
        p.error("Provide --usa and --flips together for region patches")
    if a.usa:
        checked(a.usa,US)
    image = build(checked(a.base,BASE), checked(a.eur,EU))
    a.out.mkdir(parents=True, exist_ok=True)
    candidate = a.out/"DBS15-GBA-v1.0.5-preview.gba"
    if candidate.resolve() in {a.base.resolve(), a.eur.resolve(), a.usa and a.usa.resolve()}:
        raise ValueError("Output aliases an input")
    candidate.write_bytes(image)
    report = dict(candidate_sha256=sha256(image).hexdigest(),base_sha256=BASE,eu_sha256=EU)
    if a.usa:
        report['usa_sha256'] = US
        report['patches'] = package(a.flips.resolve(),{"USA":a.usa,"EUR":a.eur},candidate,a.out)
    (a.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding="utf8")
    print(json.dumps(report))
