#!/usr/bin/env python3
"""Corta las calles de OpenStreetMap en celdas hexagonales.

Uso    python calles.py Santiago.osm.pbf data/zones calles/
Genera calles/<q>_<r>.json  {"n": [nombres], "w": [[avenida, nombre, lat, lon, dlat, dlon, ...]]}
Las coordenadas son enteros (grados x 100000), la primera absoluta y el resto diferencias.
Datos (c) colaboradores de OpenStreetMap, licencia ODbL.
"""
import collections, json, math, os, sys
import osmium

ZONE = 0.02   # zonas de paraderos, igual que build.py
LADO = 0.01   # lado del hexágono en grados de latitud (unos 1,1 km), igual que en el widget
ANCHO = 0.8344   # cuánto se angosta un grado de longitud en Santiago


def celda(lat, lon):
    """Coordenadas axiales (q, r) del hexágono de punta arriba que contiene el punto."""
    x, y = lon * ANCHO, lat
    q, r = (math.sqrt(3) / 3 * x - y / 3) / LADO, (2 / 3 * y) / LADO
    s = -q - r
    a, b, c = math.floor(q + .5), math.floor(r + .5), math.floor(s + .5)
    da, db, dc = abs(a - q), abs(b - r), abs(c - s)
    if da > db and da > dc:
        a = -b - c
    elif db > dc:
        b = -a - c
    return a, b
MAYORES = {"primary", "secondary", "tertiary", "trunk"}
TIPOS = MAYORES | {"residential", "unclassified", "living_street", "pedestrian"}


def simplificar(pts, tol=3):
    """Douglas-Peucker sin recursión, tolerancia en unidades de 1e-5 grados (unos 3 m)."""
    if len(pts) < 3:
        return pts
    guarda, pila = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while pila:
        i, j = pila.pop()
        (ay, ax), (by, bx) = pts[i], pts[j]
        dy, dx = by - ay, bx - ax
        n = math.hypot(dx, dy)
        lejos, k = 0, None
        for m in range(i + 1, j):
            py, px = pts[m]
            d = abs(dy * (px - ax) - dx * (py - ay)) / n if n else math.hypot(py - ay, px - ax)
            if d > lejos:
                lejos, k = d, m
        if lejos > tol:
            guarda.add(k)
            pila += [(i, k), (k, j)]
    return [pts[m] for m in sorted(guarda)]


def main(pbf, zonas_paraderos, salida):
    quiero = set()   # solo las celdas cercanas a algún paradero
    for f in os.listdir(zonas_paraderos):
        y, x = map(int, f[:-5].split("_"))
        for i in range(-4, 9):
            for j in range(-4, 9):
                quiero.add(celda((y + i / 4) * ZONE, (x + j / 4) * ZONE))
    zonas = {}
    clave = lambda p: celda(p[0] / 1e5, p[1] / 1e5)

    usos = collections.Counter()   # los puntos que comparten dos calles son cruces y no se pueden quitar

    class Cruces(osmium.SimpleHandler):
        def way(self, w):
            if w.tags.get("highway") in TIPOS:
                usos.update(n.ref for n in w.nodes)

    Cruces().apply_file(pbf)

    class Vias(osmium.SimpleHandler):
        def way(self, w):
            tipo = w.tags.get("highway")
            if tipo not in TIPOS:
                return
            nodos = [n for n in w.nodes if n.location.valid()]
            todos = [(round(n.lat * 1e5), round(n.lon * 1e5)) for n in nodos]
            if len(todos) < 2:
                return
            # se aligera cada tramo entre cruces, así las caminatas pueden doblar donde corresponde
            cortes = [0] + [i for i in range(1, len(nodos) - 1) if usos[nodos[i].ref] > 1] + [len(todos) - 1]
            pts = todos[:1]
            for i, j in zip(cortes, cortes[1:]):
                pts += simplificar(todos[i:j + 1])[1:]
            nombre = w.tags.get("name", "")
            # cada zona recibe los tramos que la tocan, con un punto extra a cada lado
            for z in {clave(p) for p in pts} & quiero:
                tramo = []
                for i, p in enumerate(pts):
                    cerca = any(clave(q) == z for q in pts[max(0, i - 1):i + 2])
                    if cerca:
                        tramo.append(p)
                    if tramo and (not cerca or i == len(pts) - 1):
                        if len(tramo) > 1:
                            zonas.setdefault(z, []).append((int(tipo in MAYORES), nombre, tramo))
                        tramo = []

    Vias().apply_file(pbf, locations=True)
    os.makedirs(salida, exist_ok=True)
    for (q, r), vias in zonas.items():
        nombres = {"": 0}
        filas = []
        for mayor, nombre, t in vias:
            fila = [mayor, nombres.setdefault(nombre, len(nombres)), t[0][0], t[0][1]]
            for a, b in zip(t, t[1:]):
                fila += [b[0] - a[0], b[1] - a[1]]
            filas.append(fila)
        with open(os.path.join(salida, f"{q}_{r}.json"), "w", encoding="utf-8") as f:
            json.dump({"n": list(nombres), "w": filas}, f, ensure_ascii=False, separators=(",", ":"))
    print(len(zonas), "celdas")


if __name__ == "__main__":
    main(*sys.argv[1:4])
