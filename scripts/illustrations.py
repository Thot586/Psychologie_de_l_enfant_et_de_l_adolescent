"""Fabrique l'iceberg au feutre, src/figures/iceberg-besoins.svg : trait d'encre et aplats pastel.

Usage : python3 scripts/illustrations.py        (bibliothèque standard seule, sortie identique à chaque fois)

Le trait (spline de Catmull-Rom, rééchantillonnage, tremblé, épaisseur qui varie, bouts ronds) reprend
scripts/doodle.py et la simplification Ramer-Douglas-Peucker reprend scripts/svg_theme.py du skill
« illustrations-autonomes » (bibliothèque de l'auteur du site). Réécrit ici sans numpy.

Aucune couleur ici : les classes « il-… » sont peintes par src/css/illustrations.css (clair et sombre).
Les textes de l'iceberg sont lus dans data/schemas.json, entrée « iceberg-besoins ».
Les scènes avec des personnes sont des images peintes : assets/img, textes dans data/images.json.
"""
from __future__ import annotations

import html
import json
import math
import pathlib
import random

RACINE = pathlib.Path(__file__).resolve().parent.parent
SORTIE = RACINE / 'src' / 'figures'

T = 2.3      # contour
D = 1.6      # détail : plis, petits objets
F = 1.3      # très fin


# ------------------------------------------------------------------ géométrie
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def vers(a, b, t): return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
def pol(c, angle, r): return (c[0] + r * math.cos(math.radians(angle)), c[1] + r * math.sin(math.radians(angle)))


def catmull(points, pas=10):
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 3:
        return pts
    ext = [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(pas):
            t = k / pas
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    out.append(ext[-2])
    return out


def reech(pts, pas):
    s = [0.0]
    for a, b in zip(pts, pts[1:]):
        s.append(s[-1] + dist(a, b))
    total = s[-1]
    if total < 1e-6:
        return [pts[0], pts[0]], [0.0, 0.0]
    n = max(int(total / pas), 2)
    out, so, j = [], [], 0
    for i in range(n + 1):
        v = total * i / n
        while j < len(s) - 2 and s[j + 1] < v:
            j += 1
        L = s[j + 1] - s[j]
        out.append(vers(pts[j], pts[j + 1], (v - s[j]) / L if L > 1e-9 else 0))
        so.append(v)
    return out, so


def normales(pts):
    out = []
    n = len(pts)
    for i in range(n):
        a, b = pts[max(i - 1, 0)], pts[min(i + 1, n - 1)]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1e-9
        out.append((-dy / L, dx / L))
    return out


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    garde = [False] * len(pts)
    garde[0] = garde[-1] = True
    pile = [(0, len(pts) - 1)]
    while pile:
        i, j = pile.pop()
        a, b = pts[i], pts[j]
        L = dist(a, b)
        pire, k = 0.0, None
        for m in range(i + 1, j):
            p = pts[m]
            d = dist(a, p) if L < 1e-9 else abs((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])) / L
            if d > pire:
                pire, k = d, m
        if k is not None and pire > eps:
            garde[k] = True
            pile += [(i, k), (k, j)]
    return [p for p, g in zip(pts, garde) if g]


def rond(c, r, n=12):
    return [(c[0] + r * math.cos(2 * math.pi * i / n), c[1] + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


# ------------------------------------------------------------------ la toile
class Dessin:
    def __init__(self, w, h, graine):
        self.w, self.h = w, h
        self.rng = random.Random(graine)
        self.el = []      # [classe, chemin] ou [None, balise]

    def _chemin(self, cls, poly):
        pts = [(int(round(x * 10)), int(round(y * 10))) for x, y in poly]
        net = [pts[0]]
        for p in pts[1:]:
            if p != net[-1]:
                net.append(p)
        if len(net) < 3:
            return
        aire = sum(net[i - 1][0] * net[i][1] - net[i][0] * net[i - 1][1] for i in range(len(net)))
        if aire < 0:      # même sens partout : les recouvrements d'encre ne font pas de trous
            net.reverse()

        def n(v):
            s = f'{abs(v) // 10}.{abs(v) % 10}' if abs(v) % 10 else str(abs(v) // 10)
            if s.startswith('0.'):
                s = s[1:]
            return ('-' if v < 0 else '') + s

        def suite(vals):
            out = ''
            for i, v in enumerate(vals):
                t = n(v)
                out += t if (i == 0 or t.startswith('-')) else ' ' + t
            return out

        rel = []
        for a, b in zip(net, net[1:]):
            rel += [b[0] - a[0], b[1] - a[1]]
        d = f'M{suite(list(net[0]))}l{suite(rel)}z'
        if self.el and self.el[-1][0] == cls:
            self.el[-1][1] += d
        else:
            self.el.append([cls, d])

    def aplat(self, cls, poly, dx=0.0, dy=0.0):
        self._chemin(cls, rdp([(x + dx, y + dy) for x, y in poly + [poly[0]]], 0.35)[:-1])

    def trait(self, pts, w=T, lisse=False, tremble=0.42, bouts=(0.62, 0.68), cls='il-e'):
        """Un coup de feutre le long d'une ligne brisée."""
        if lisse:
            pts = catmull(pts)
        pts, s = reech(pts, 2.0)
        L = s[-1]
        if L < 0.8:
            return
        ondes = [(lam, amp, self.rng.uniform(0, 6.283)) for lam, amp in ((43, 0.55), (19, 0.26), (9, 0.10))]
        epais = [(lam, amp, self.rng.uniform(0, 6.283)) for lam, amp in ((57, 0.10), (23, 0.06))]
        nr = normales(pts)
        pts = [add(p, mul(n, tremble * sum(a * math.sin(6.283 * v / l + f) for l, a, f in ondes))) for p, n, v in zip(pts, nr, s)]
        nr = normales(pts)
        rampe = w * 1.6
        larg = []
        for v in s:
            a, b = min(v / rampe, 1), min((L - v) / rampe, 1)
            k = 1 + sum(amp * math.sin(6.283 * v / l + f) for l, amp, f in epais)
            larg.append(w * k * (bouts[0] + (1 - bouts[0]) * a) * (bouts[1] + (1 - bouts[1]) * b))
        g = [add(p, mul(n, l / 2)) for p, n, l in zip(pts, nr, larg)]
        dr = [sub(p, mul(n, l / 2)) for p, n, l in zip(pts, nr, larg)]
        poly = list(g)
        a0 = math.degrees(math.atan2(nr[-1][1], nr[-1][0]))
        poly += [pol(pts[-1], a0 - 45 * k, larg[-1] / 2) for k in range(1, 4)]
        poly += dr[::-1]
        a0 = math.degrees(math.atan2(-nr[0][1], -nr[0][0]))
        poly += [pol(pts[0], a0 - 45 * k, larg[0] / 2) for k in range(1, 4)]
        self._chemin(cls, rdp(poly + [poly[0]], 0.24)[:-1])

    def ligne(self, a, b, w=T, courbe=0.02, **k):
        d = sub(b, a)
        L = math.hypot(*d) or 1
        c = add(vers(a, b, 0.5), mul((-d[1] / L, d[0] / L), L * courbe * self.rng.uniform(-1, 1)))
        m = max(int(L / 3), 6)
        self.trait([vers(vers(a, c, i / m), vers(c, b, i / m), i / m) for i in range(m + 1)], w=w, **k)

    def courbe(self, pts, w=D, **k):
        self.trait(catmull(pts), w=w, **k)

    def point(self, c, r, cls='il-e'):
        self._chemin(cls, rond(c, r))

    def texte(self, x, y, s, gras=False, ancre='middle'):
        c = 'il-t il-tb' if gras else 'il-t'
        self.el.append([None, f'<text class="{c}" x="{x:g}" y="{y:g}" text-anchor="{ancre}" font-size="18">{html.escape(s, quote=False)}</text>'])

    def svg(self):
        corps = ''.join(b if c is None else f'<path class="{c}" d="{b}"/>' for c, b in self.el)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" class="illu" '
                f'font-family="Public Sans, Segoe UI, system-ui, sans-serif">{corps}</svg>\n')


# ------------------------------------------------------------------ l’iceberg
def decoupe(texte, n):
    lignes, l = [], ''
    for m in texte.split():
        if l and len(l) + 1 + len(m) > n:
            lignes.append(l)
            l = m
        else:
            l = (l + ' ' + m).strip()
    return lignes + [l]


def iceberg():
    s = json.loads((RACINE / 'data' / 'schemas.json').read_text(encoding='utf-8'))['iceberg-besoins']
    # hauteur de la partie immergée : suit le texte
    blocs = [(decoupe(b['label'], 18), decoupe(b['detail'], 26)) for b in s['below']]
    ligne_eau = 196
    y = ligne_eau + 52
    poses = [(y, decoupe(s['below_label'], 24), True)]
    y += 22 * len(poses[0][1]) + 14
    for lib, det in blocs:
        poses.append((y, lib, True))
        y += 22 * len(lib)
        poses.append((y, det, False))
        y += 22 * len(det) + 16
    fond = y + 34
    H = int(fond + 14)
    d = Dessin(320, H, 23)

    # la mer : un aplat, sous une ligne qui ondule ; elle reste visible à droite de la glace
    bas = ligne_eau + 196
    gauche, droite = (160, ligne_eau), (299, ligne_eau)      # les deux points où la glace sort de l'eau
    def onde(x0, x1):      # une ondulation tous les 75 environ : un bout court reste presque plat
        k = (x1 - x0) / 75
        return [(x0 + (x1 - x0) * i / 24, ligne_eau + min(2.2, (x1 - x0) / 30) * math.sin(2 * math.pi * k * i / 24)) for i in range(25)]
    eau_g, eau_d = onde(4, gauche[0]), onde(droite[0], 316)
    mer = eau_g + eau_d + [(316, H - 16), (311, H - 6), (298, H - 3), (20, H - 4), (8, H - 9), (4, H - 22)]
    d.aplat('il-eau', mer)

    # l'iceberg : la pointe et le dessous partagent les deux points de la ligne d'eau
    pointe = [gauche, (174, 164), (182, 150), (192, 154), (207, 114), (217, 101), (225, 106), (240, 62),
              (247, 55), (254, 66), (265, 100), (273, 104), (281, 98), (289, 130), (291, 158), droite]
    masse = [gauche, (143, ligne_eau + 16), (108, ligne_eau + 17), (74, ligne_eau + 25), (42, ligne_eau + 26),
             (26, ligne_eau + 62), (14, ligne_eau + 112), (20, ligne_eau + 150), (10, bas)]
    reste = fond - bas
    masse += [(18, bas + reste * 0.42), (13, bas + reste * 0.62), (34, fond - 40), (58, fond - 30),
              (84, fond - 8), (132, fond - 14), (158, fond + 2), (190, fond - 18), (230, fond - 10), (258, fond - 36),
              (286, fond - 56), (292, bas + reste * 0.5), (299, ligne_eau + 214), (289, ligne_eau + 170),
              (300, ligne_eau + 108), (292, ligne_eau + 66), (301, ligne_eau + 30), droite]
    d.aplat('il-pa', masse)
    d.aplat('il-fond', masse)
    d.aplat('il-pa', pointe)
    d.aplat('il-glace', pointe)
    # facettes : pans à l'ombre et arêtes
    d.aplat('il-ombre', [(247, 57), (254, 66), (265, 100), (273, 104), (281, 98), (289, 130), (291, 158), (299, 197), (256, 197), (262, 150), (250, 112), (244, 86)])
    d.aplat('il-ombre', [(217, 103), (220, 136), (210, 165), (216, 197), (184, 197), (189, 172), (182, 150), (192, 154), (207, 114)])
    for a in ([(247, 55), (244, 86), (250, 112), (262, 150), (256, 192)], [(250, 112), (236, 140), (240, 168)],
              [(217, 101), (220, 136), (210, 165), (216, 192)], [(281, 98), (276, 128), (262, 150)], [(182, 150), (189, 172), (184, 192)]):
        d.trait(a, w=F)
    for a in ([(42, ligne_eau + 26), (48, ligne_eau + 58), (30, ligne_eau + 96)],
              [(292, ligne_eau + 66), (277, ligne_eau + 92), (285, ligne_eau + 124)],
              [(10, bas), (32, bas + 18), (30, bas + 54)],
              [(58, fond - 30), (74, fond - 52), (66, fond - 78)],
              [(292, bas + reste * 0.5), (270, bas + reste * 0.36), (272, bas + reste * 0.16)],
              [(258, fond - 36), (238, fond - 46), (230, fond - 10)]):
        d.trait(a, w=F)
    d.trait(pointe, w=T, tremble=0)
    d.trait(masse, w=T, tremble=0)
    # une seule ligne d'eau, de chaque côté, qui s'arrête contre la glace
    d.trait(eau_g, w=T, tremble=0, bouts=(0.6, 1))
    d.trait(eau_d, w=T, tremble=0, bouts=(1, 0.6))
    for x, yy in ((24, ligne_eau + 13), (112, ligne_eau - 9), (142, ligne_eau - 7)):
        d.courbe([(x - 9, yy + 2), (x - 3, yy - 2), (x + 3, yy + 2), (x + 9, yy - 1)], w=F)
    # un nuage et deux oiseaux situent le ciel
    d.courbe([(176, 44), (170, 40), (172, 31), (183, 29), (188, 18), (203, 17), (209, 27), (220, 27), (224, 37), (218, 43), (197, 45), (176, 44)], w=D)
    d.courbe([(286, 38), (291, 32), (296, 38), (301, 32), (306, 37)], w=F)

    # ce que je vois
    d.texte(12, 40, s['above_label'], gras=True, ancre='start')
    yy = 76
    for item in s['above']:
        d.point((17, yy - 6), 3)
        d.texte(27, yy, item, ancre='start')
        yy += 30
    # ce qui se passe dessous
    for y0, lignes, gras in poses:
        for i, l in enumerate(lignes):
            d.texte(155, y0 + 22 * i, l, gras=gras)
    y_titre = poses[0][0] + 22 * (len(poses[0][1]) - 1) + 10
    d.ligne((120, y_titre), (190, y_titre), w=D)
    return d


def main():
    s = json.loads((RACINE / 'data' / 'schemas.json').read_text(encoding='utf-8'))['iceberg-besoins']
    texte = iceberg().svg()
    (SORTIE / 'iceberg-besoins.svg').write_text(texte, encoding='utf-8')
    (SORTIE / 'iceberg-besoins.txt').write_text('\n'.join((s['title'], s['desc'], s['note'], s['source'])) + '\n', encoding='utf-8')
    print(f'iceberg-besoins : {len(texte.encode()) / 1024:.1f} Ko')


if __name__ == '__main__':
    main()
