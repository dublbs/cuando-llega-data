#!/usr/bin/env python3
"""Convierte el GTFS oficial de Red en archivos livianos por zona.

Uso
    python build.py ruta/al/GTFS.zip salida/

Genera
    salida/meta.json            versión del GTFS y tamaño de zona
    salida/index.json           en qué zona está cada paradero
    salida/routes.json          color, nombre y frecuencias de cada recorrido
    salida/metro.json           estaciones de metro (nombre y coordenadas)
    salida/shapes/<id>.json     cada trazado completo
    salida/zones/<y>_<x>.json   paraderos de la zona, sus recorridos y los trazados cercanos
"""
import csv, io, json, math, os, sys, zipfile
sys.setrecursionlimit(10000)
from collections import defaultdict

ZONE = 0.02      # grados por zona, unos 2 km
MARGIN = 0.012   # margen para los trazados alrededor de la zona, unos 1,2 km


def zkey(lat, lon):
    return f"{math.floor(lat / ZONE)}_{math.floor(lon / ZONE)}"


def read(z, name):
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def simplify(pts, tol=0.00002):
    """Douglas-Peucker, tolerancia en grados (unos 2 m)."""
    if len(pts) < 3:
        return pts
    a, b = pts[0], pts[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy) or 1e-12
    far, idx = -1, 0
    loop = dx == 0 and dy == 0   # recorrido circular: parte y termina en el mismo punto
    for i in range(1, len(pts) - 1):
        p = pts[i]
        d = math.hypot(p[0] - a[0], p[1] - a[1]) if loop else abs(dy * (p[0] - a[0]) - dx * (p[1] - a[1])) / n
        if d > far:
            far, idx = d, i
    if far <= tol:
        return [a, b]
    return simplify(pts[:idx + 1], tol)[:-1] + simplify(pts[idx:], tol)


def hms(t):
    h, m, *_ = (int(x) for x in t.split(":"))
    return h * 60 + m


def main(src, out):
    z = zipfile.ZipFile(src)
    os.makedirs(os.path.join(out, "zones"), exist_ok=True)

    feed = next(read(z, "feed_info.txt"), {})

    routes = {}
    for r in read(z, "routes.txt"):
        routes[r["route_id"]] = {"c": r["route_color"] or "AF2B1E", "n": r["route_long_name"], "f": {}}

    trips = {}
    for t in read(z, "trips.txt"):
        trips[t["trip_id"]] = (t["route_id"], t["direction_id"], t["shape_id"], t["trip_headsign"], t["service_id"])

    # frecuencias por recorrido, sentido y tipo de día, en minutos desde medianoche
    for f in read(z, "frequencies.txt"):
        tr = trips.get(f["trip_id"])
        if not tr:
            continue
        r, d, _, _, svc = tr
        band = [hms(f["start_time"]), hms(f["end_time"]), int(f["headway_secs"])]
        routes[r]["f"].setdefault(d, {}).setdefault(svc, []).append(band)
    for r in routes.values():
        for d in r["f"].values():
            for svc in d:
                d[svc] = sorted({tuple(b) for b in d[svc]})

    stops = {}
    for s in read(z, "stops.txt"):
        if not s["stop_lat"] or not s["stop_id"].startswith("P"):
            continue
        name = s["stop_name"]
        if "-" in name and name.split("-", 1)[0] == s["stop_id"]:
            name = name.split("-", 1)[1]
        stops[s["stop_id"]] = {"id": s["stop_id"], "n": name.replace(" / esq. ", " esq. ").strip(),
                               "la": round(float(s["stop_lat"]), 6), "lo": round(float(s["stop_lon"]), 6)}

    # estaciones de metro: en el GTFS son las paradas de tipo estación (location_type 1) sin padre
    metro = [{"n": s["stop_name"].strip(), "la": round(float(s["stop_lat"]), 5), "lo": round(float(s["stop_lon"]), 5)}
             for s in read(z, "stops.txt")
             if s["location_type"] == "1" and not s["parent_station"] and s["stop_lat"]]

    # un viaje representativo por trazado, para saber en qué orden paran los paraderos
    rep = {}
    for tid, (_, _, sh, _, _) in trips.items():
        rep.setdefault(sh, tid)
    rep_trips = set(rep.values())
    seq = defaultdict(list)

    # qué recorrido, sentido y trazado pasa por cada paradero
    serves = defaultdict(set)
    for st in read(z, "stop_times.txt"):
        sid = st["stop_id"]
        if sid in stops:
            r, d, sh, head, _ = trips[st["trip_id"]]
            serves[sid].add((r, d, sh, head))
            if st["trip_id"] in rep_trips:
                seq[st["trip_id"]].append((int(st["stop_sequence"]), sid))

    # paraderos a menos de 300 m de una estación, y cuántas paradas faltan para llegar a cada una
    near = {}
    for sid, s in stops.items():
        best = min(range(len(metro)), key=lambda i: math.hypot((metro[i]["la"] - s["la"]) * 111320,
                                                                (metro[i]["lo"] - s["lo"]) * 92700))
        d = math.hypot((metro[best]["la"] - s["la"]) * 111320, (metro[best]["lo"] - s["lo"]) * 92700)
        if d < 300:
            near[sid] = best
    ahead = {}   # (trazado, paradero) -> [[estación, paradas]]
    for sh, tid in rep.items():
        order = [sid for _, sid in sorted(seq.get(tid, []))]
        for i, sid in enumerate(order):
            found = []
            for j in range(i + 1, len(order)):
                m = near.get(order[j])
                if m is not None and m not in [f[0] for f in found]:
                    found.append([m, j - i])
                    if len(found) == 3:
                        break
            if found:
                ahead[(sh, sid)] = found

    shapes = defaultdict(list)
    for p in read(z, "shapes.txt"):
        shapes[p["shape_id"]].append((int(p["shape_pt_sequence"]), float(p["shape_pt_lat"]), float(p["shape_pt_lon"])))
    for k in shapes:
        shapes[k] = [(round(a, 5), round(b, 5)) for a, b in simplify([(a, b) for _, a, b in sorted(shapes[k])])]

    # cada trazado completo en su archivo, para dibujar el camino de una micro sin unir pedazos
    os.makedirs(os.path.join(out, "shapes"), exist_ok=True)
    for k, pts in shapes.items():
        with open(os.path.join(out, "shapes", k + ".json"), "w") as f:
            json.dump(pts, f, separators=(",", ":"))

    zones = defaultdict(list)
    for sid, s in stops.items():
        if sid in serves:
            s["r"] = sorted([{"r": r, "d": d, "s": sh, "h": h, **({"m": ahead[(sh, sid)]} if (sh, sid) in ahead else {})}
                             for r, d, sh, h in serves[sid]],
                            key=lambda x: (x["r"], x["d"]))
            zones[zkey(s["la"], s["lo"])].append(s)

    sizes = []
    for key, zs in zones.items():
        y, x = (int(v) for v in key.split("_"))
        la0, la1 = y * ZONE - MARGIN, (y + 1) * ZONE + MARGIN
        lo0, lo1 = x * ZONE - MARGIN, (x + 1) * ZONE + MARGIN
        inside = lambda p: la0 <= p[0] <= la1 and lo0 <= p[1] <= lo1
        need = {r["s"] for s in zs for r in s["r"]}
        clip = {}
        for sh in need:
            pts = shapes.get(sh, [])
            segs, cur = [], []
            for i, p in enumerate(pts):
                if inside(p) or (i + 1 < len(pts) and inside(pts[i + 1])) or (i > 0 and inside(pts[i - 1])):
                    cur.append(p)
                elif cur:
                    segs.append(cur)
                    cur = []
            if cur:
                segs.append(cur)
            clip[sh] = segs
        data = {"z": key, "stops": sorted(zs, key=lambda s: s["id"]), "shapes": clip}
        path = os.path.join(out, "zones", key + ".json")
        with open(path, "w") as f:
            json.dump(data, f, separators=(",", ":"), ensure_ascii=False)
        sizes.append(os.path.getsize(path))

    index = {sid: zkey(s["la"], s["lo"]) for sid, s in stops.items() if sid in serves}
    with open(os.path.join(out, "index.json"), "w") as f:
        json.dump(index, f, separators=(",", ":"))
    with open(os.path.join(out, "routes.json"), "w") as f:
        json.dump(routes, f, separators=(",", ":"), ensure_ascii=False)
    with open(os.path.join(out, "metro.json"), "w") as f:
        json.dump(metro, f, separators=(",", ":"), ensure_ascii=False)
    with open(os.path.join(out, "meta.json"), "w") as f:
        json.dump({"version": feed.get("feed_version"), "start": feed.get("feed_start_date"),
                   "end": feed.get("feed_end_date"), "zone": ZONE, "zones": len(sizes)}, f)

    print(f"{len(stops)} paraderos, {len(zones)} zonas, zona promedio {sum(sizes) // max(len(sizes), 1) // 1024} KB, máxima {max(sizes) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
