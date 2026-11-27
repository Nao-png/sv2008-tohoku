"""Make "pre-quake" search candidates for an area from today's Street View coverage.

usage: area_candidates.py LAT0 LAT1 LON0 LON1 SPACING_M OUT.json

Reads every z17 coverage tile in the box (today's road panoramas), thins them to one point per
SPACING_M, and drops points within 60 m of a 2008 panorama already in panos.csv or a spot already
searched in probes.json. The result is a list of [lat, lon] to probe on the Mirai Kioku page.
"""
import asyncio, aiohttp, csv, json, math, os, sys
from streetlevel import streetview as sv

D = os.path.dirname(os.path.abspath(__file__))
la0, la1, lo0, lo1, sp = map(float, sys.argv[1:6]); out = sys.argv[6]
KY = 111320.0; KX = KY * math.cos(math.radians((la0 + la1) / 2))

def grid(pts, cell):
    g = {}
    for la, lo in pts: g.setdefault((int(la * KY // cell), int(lo * KX // cell)), []).append((la, lo))
    return g

def near(g, cell, la, lo, r):
    cy, cx = int(la * KY // cell), int(lo * KX // cell)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            for a, b in g.get((cy + dy, cx + dx), ()):
                if ((a - la) * KY) ** 2 + ((b - lo) * KX) ** 2 < r * r: return True
    return False

known = []
for r in csv.reader(open(os.path.join(D, "panos.csv"), encoding="utf-8")):
    try: la, lo = float(r[1]), float(r[2])
    except ValueError: continue
    if la0 - .01 < la < la1 + .01 and lo0 - .01 < lo < lo1 + .01: known.append((la, lo))
for p in json.load(open(os.path.join(D, "probes.json"), encoding="utf-8")):
    if la0 - .01 < p[0] < la1 + .01 and lo0 - .01 < p[1] < lo1 + .01: known.append((p[0], p[1]))
KG = grid(known, 60)

async def main():
    x0, y0 = sv.wgs84_to_tile_coord(la1, lo0, 17); x1, y1 = sv.wgs84_to_tile_coord(la0, lo1, 17)
    tiles = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    print("tiles", len(tiles), flush=True)
    pts = []
    async with aiohttp.ClientSession(connector=aiohttp.TCPConnector(limit=24)) as s:
        sem = asyncio.Semaphore(24)
        async def get(t):
            async with sem:
                for _ in range(4):
                    try: return await sv.get_coverage_tile_async(t[0], t[1], s)
                    except Exception: await asyncio.sleep(2)
                return []
        for i in range(0, len(tiles), 2000):
            for ps in await asyncio.gather(*[get(t) for t in tiles[i:i + 2000]]):
                pts += [(p.lat, p.lon) for p in ps if la0 <= p.lat <= la1 and lo0 <= p.lon <= lo1]
            print(" ", min(i + 2000, len(tiles)), "tiles,", len(pts), "panoramas", flush=True)
    pts = sorted(set(pts))
    chosen = []; CG = {}
    for la, lo in pts:
        if near(KG, 60, la, lo, 60): continue
        if near(CG, sp, la, lo, sp): continue
        chosen.append([round(la, 6), round(lo, 6)]); CG.setdefault((int(la * KY // sp), int(lo * KX // sp)), []).append((la, lo))
    json.dump(chosen, open(out, "w"))
    print("today panoramas", len(pts), "candidates", len(chosen))

asyncio.run(main())
