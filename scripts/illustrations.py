"""Fabrique les illustrations au feutre de src/figures/ : trait d'encre, un aplat pastel décalé, bonhommes ronds.

Usage : python3 scripts/illustrations.py        (bibliothèque standard seule, sortie identique à chaque fois)

Le trait (spline de Catmull-Rom, rééchantillonnage, tremblé, épaisseur qui varie, bouts ronds) reprend
scripts/doodle.py et la simplification Ramer-Douglas-Peucker reprend scripts/svg_theme.py du skill
« illustrations-autonomes » (bibliothèque de l'auteur du site). Réécrit ici sans numpy.

Principe du dessin : chaque pièce (tête, corps, bras, main) efface d'abord sa surface avec la couleur du fond,
pose son aplat, puis son contour. Le contour d'une pièce est celui de l'union de ses formes : les bras sortent
de l'épaule, les mains du poignet, sans ligne en travers d'une jointure.

Aucune couleur ici : les classes « il-… » sont peintes par src/css/illustrations.css (clair et sombre).
Les textes de l'iceberg sont lus dans data/schemas.json, entrée « iceberg-besoins ».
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
D = 1.6      # détail : visage, plis, petits objets
F = 1.3      # très fin


# ------------------------------------------------------------------ géométrie
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def vers(a, b, t): return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
def pol(c, angle, r): return (c[0] + r * math.cos(math.radians(angle)), c[1] + r * math.sin(math.radians(angle)))


def tourne(pts, centre, deg):
    a = math.radians(deg)
    cr, sr = math.cos(a), math.sin(a)
    cx, cy = centre
    return [(cx + (x - cx) * cr - (y - cy) * sr, cy + (x - cx) * sr + (y - cy) * cr) for x, y in pts]


def catmull(points, ferme=False, pas=10):
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 3:
        return pts
    ext = [pts[-1]] + pts + [pts[0], pts[1]] if ferme else [pts[0]] + pts + [pts[-1]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(pas):
            t = k / pas
            t2, t3 = t * t, t * t * t
            out.append(tuple(0.5 * (2 * p1[j] + (-p0[j] + p2[j]) * t + (2 * p0[j] - 5 * p1[j] + 4 * p2[j] - p3[j]) * t2
                                    + (-p0[j] + 3 * p1[j] - 3 * p2[j] + p3[j]) * t3) for j in (0, 1)))
    if not ferme:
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


def dedans(p, poly):
    x, y = p
    c = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            c = not c
        j = i
    return c


def bord(p, poly):
    """Distance d'un point au bord d'un polygone."""
    m = 1e9
    px, py = p
    for i in range(len(poly)):
        ax, ay = poly[i - 1]
        bx, by = poly[i]
        dx, dy = bx - ax, by - ay
        L = dx * dx + dy * dy
        t = 0 if L < 1e-12 else max(0, min(1, ((px - ax) * dx + (py - ay) * dy) / L))
        m = min(m, math.hypot(px - ax - t * dx, py - ay - t * dy))
    return m


def bien_dedans(p, poly, marge=0.35):
    return dedans(p, poly) and bord(p, poly) > marge


# ------------------------------------------------------------------ formes
def ell(cx, cy, rx, ry=None, rot=0.0, n=44):
    ry = rx if ry is None else ry
    pts = [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]
    return tourne(pts, (cx, cy), rot) if rot else pts


def capsule(p0, p1, r0, r1=None, n=10):
    """Segment épais à bouts ronds, de rayon r0 à r1 : un bras, une cuisse, un pouce."""
    r1 = r0 if r1 is None else r1
    L = dist(p0, p1)
    if L <= abs(r0 - r1) + 0.01:
        return ell(*(p0 if r0 > r1 else p1), max(r0, r1))
    th = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    al = math.acos((r0 - r1) / L)
    out = []
    for i in range(n + 1):   # bout p1
        a = th - al + 2 * al * i / n
        out.append((p1[0] + r1 * math.cos(a), p1[1] + r1 * math.sin(a)))
    for i in range(n + 1):   # bout p0
        a = th + al + (2 * math.pi - 2 * al) * i / n
        out.append((p0[0] + r0 * math.cos(a), p0[1] + r0 * math.sin(a)))
    return out


def blob(ctrl, pas=8):
    return catmull(ctrl, ferme=True, pas=pas)


def rect(x, y, w, h, r=3):
    r = min(r, w / 2, h / 2)
    out = []
    for cx, cy, a0 in ((x + w - r, y + r, -90), (x + w - r, y + h - r, 0), (x + r, y + h - r, 90), (x + r, y + r, 180)):
        out += [pol((cx, cy), a0 + 90 * k / 5, r) for k in range(6)]
    return out


def gonfle(poly, e):
    """Écarte chaque sommet de `e` vers l'extérieur : l'aplat couvre le bord du fond effacé."""
    n = len(poly)
    sens = 1 if sum(poly[i - 1][0] * poly[i][1] - poly[i][0] * poly[i - 1][1] for i in range(n)) > 0 else -1
    out = []
    for i in range(n):
        a, b = poly[i - 1], poly[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy) or 1
        out.append((poly[i][0] + sens * e * dy / L, poly[i][1] - sens * e * dx / L))
    return out


def membre(p0, p1, p2, r0, r1, r2):
    return [capsule(p0, p1, r0, r1), capsule(p1, p2, r1, r2)]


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

    def arc(self, c, r, a0, a1, w=D, ry=None, **k):
        ry = r if ry is None else ry
        self.trait([(c[0] + r * math.cos(math.radians(a0 + (a1 - a0) * i / 16)),
                     c[1] + ry * math.sin(math.radians(a0 + (a1 - a0) * i / 16))) for i in range(17)], w=w, **k)

    def courbe(self, pts, w=D, **k):
        self.trait(catmull(pts), w=w, **k)

    def point(self, c, r, cls='il-e'):
        self._chemin(cls, ell(c[0], c[1], r, r, n=12))

    def piece(self, formes, couleur=None, deca=(0, 0), w=T, fusion=(), encre=True, papier=True):
        """Une pièce : fond effacé, aplat (décalé de `deca`), contour de l'union des formes.
        fusion : [(formes de la pièce d'en dessous, centre, rayon)] : près de la jointure, le contour
        ne se trace pas à l'intérieur de la pièce d'en dessous."""
        if papier:
            for f in formes:
                self.aplat('il-pa', f)
        if couleur:
            for f in formes:
                self.aplat(couleur, gonfle(f, 0.45), *deca)
        if encre:
            self.contour(formes, w=w, fusion=fusion)

    def contour(self, formes, w=T, fusion=()):
        morceaux = []
        for i, f in enumerate(formes):
            dense, _ = reech(f + [f[0]], 0.8)
            dense = dense[:-1]
            garde = []
            for p in dense:
                ok = not any((j < i and (dedans(p, g) or bord(p, g) < 0.28)) or (j > i and bien_dedans(p, g, 0.28)) for j, g in enumerate(formes))
                if ok:
                    for base, centre, rayon in fusion:
                        if dist(p, centre) < rayon and any(bien_dedans(p, g, 0.5) for g in base):
                            ok = False
                            break
                garde.append(ok)
            n = len(dense)
            if all(garde):
                k = self.rng.randrange(n)
                tour = dense[k:] + dense[:k]
                self.trait(tour + tour[:5], w=w, tremble=0.3, bouts=(0.8, 0.8))
                continue
            debut = garde.index(False)
            suite = []
            for m in range(1, n + 1):
                q = (debut + m) % n
                if garde[q]:
                    suite.append(dense[q])
                elif suite:
                    morceaux.append(suite)
                    suite = []
        # raccorder bout à bout les morceaux voisins
        morceaux = [m for m in morceaux if len(m) > 1]
        while morceaux:
            ligne = morceaux.pop(0)
            for _ in (0, 1):
                while morceaux:
                    fin = ligne[-1]
                    d, k, sens = min((dist(fin, m[0 if sens > 0 else -1]), k, sens) for k, m in enumerate(morceaux) for sens in (1, -1))
                    if d > 2.2:
                        break
                    ligne = ligne + morceaux.pop(k)[::sens]
                ligne = ligne[::-1]
            if dist(ligne[0], ligne[-1]) < 2.2 and len(ligne) > 12:
                ligne = ligne + ligne[:3]
            if len(ligne) > 3:
                self.trait(ligne, w=w, tremble=0.3, bouts=(0.85, 0.85))

    def texte(self, x, y, s, gras=False, ancre='middle'):
        c = 'il-t il-tb' if gras else 'il-t'
        self.el.append([None, f'<text class="{c}" x="{x:g}" y="{y:g}" text-anchor="{ancre}" font-size="18">{html.escape(s, quote=False)}</text>'])

    def svg(self):
        corps = ''.join(b if c is None else f'<path class="{c}" d="{b}"/>' for c, b in self.el)
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" class="illu" '
                f'font-family="Public Sans, Segoe UI, system-ui, sans-serif">{corps}</svg>\n')


# ------------------------------------------------------------------ le bonhomme
def visage(d, c, r, incline=0.0, regard=(0.0, 0.0), yeux='traits', bouche='sourire', sourcils=None):
    """Visage posé sur une tête de rayon r. `regard` déplace les traits : (dx, dy) en parts du rayon."""
    dx, dy = regard

    def P(u, v):
        return tourne([(c[0] + u * r, c[1] + v * r)], c, incline)[0]

    w = max(1.35, min(2.3, r * 0.105))
    ecart = 0.29 - 0.12 * abs(dx)
    for cote in (-1, 1):
        ex, ey = dx + cote * ecart, dy - 0.04
        if yeux == 'traits':
            d.ligne(P(ex, ey - 0.09), P(ex, ey + 0.08), w=w * 1.1, courbe=0)
        elif yeux == 'fermes':
            d.courbe([P(ex - 0.11, ey), P(ex, ey + 0.07), P(ex + 0.11, ey)], w=w * 0.85, tremble=0.15)
        elif yeux == 'rieurs':
            d.courbe([P(ex - 0.1, ey + 0.04), P(ex, ey - 0.04), P(ex + 0.1, ey + 0.04)], w=w * 0.85, tremble=0.15)
        if sourcils:
            yb = ey - 0.27
            interieur, exterieur = P(ex - cote * 0.11, yb), P(ex + cote * 0.13, yb)
            if sourcils == 'faches':
                interieur, exterieur = P(ex - cote * 0.1, yb + 0.09), P(ex + cote * 0.14, yb - 0.07)
            elif sourcils == 'inquiets':
                interieur, exterieur = P(ex - cote * 0.1, yb - 0.06), P(ex + cote * 0.14, yb + 0.07)
            elif sourcils == 'doux':
                interieur, exterieur = P(ex - cote * 0.1, yb - 0.01), P(ex + cote * 0.12, yb + 0.02)
            d.ligne(interieur, exterieur, w=w * 0.8, courbe=0.05, tremble=0.15)
    mx, my = dx * 1.05, dy + 0.38
    if bouche == 'sourire':
        d.courbe([P(mx - 0.24, my - 0.05), P(mx - 0.11, my + 0.07), P(mx + 0.11, my + 0.07), P(mx + 0.24, my - 0.05)], w=w, tremble=0.15)
    elif bouche == 'grand':
        forme = blob([P(mx - 0.27, my - 0.05), P(mx, my - 0.02), P(mx + 0.27, my - 0.05), P(mx + 0.14, my + 0.18), P(mx - 0.14, my + 0.18)], pas=5)
        d.piece([forme], w=w * 0.9)
    elif bouche == 'petit':
        d.courbe([P(mx - 0.14, my), P(mx, my + 0.07), P(mx + 0.14, my)], w=w * 0.95, tremble=0.15)
    elif bouche == 'neutre':
        d.ligne(P(mx - 0.13, my + 0.02), P(mx + 0.13, my + 0.02), w=w * 0.95, courbe=0.04, tremble=0.15)
    elif bouche == 'moue':
        d.courbe([P(mx - 0.2, my + 0.13), P(mx, my), P(mx + 0.2, my + 0.13)], w=w, tremble=0.15)
    elif bouche == 'parle':
        d.piece([ell(*P(mx, my + 0.04), 0.11 * r, 0.085 * r, rot=incline)], w=w * 0.85)


def tete(d, c, r, couleur, deca=(2.4, 1.8), w=T, **traits):
    d.piece([ell(c[0], c[1], r, r * 0.985, n=44)], couleur, deca=deca, w=w)
    if traits:
        visage(d, c, r, **traits)


def main_(d, poignet, angle, s, couleur, bras=None, pouce=1, w=None, type_='moufle', fusion=()):
    """Moufle avec un vrai pouce. `angle` : direction des doigts en degrés ; `pouce` : côté (1 ou -1)."""
    w = min(T, max(D, s * 0.23)) if w is None else w
    u = pol((0, 0), angle, 1)
    n = (-u[1] * pouce, u[0] * pouce)
    L = lambda a, b: add(poignet, add(mul(u, a * s), mul(n, b * s)))
    if type_ == 'poing':
        formes = [ell(*L(0.5, 0), s * 0.62, s * 0.55, rot=angle)]
    else:
        paume = blob([L(-0.05, -0.36), L(0.45, -0.52), L(0.98, -0.42), L(1.17, -0.04), L(0.98, 0.34), L(0.5, 0.44), L(-0.05, 0.36)], pas=5)
        formes = [paume, capsule(L(0.22, 0.28), L(0.68, 0.76), s * 0.21, s * 0.17)]
    base = list(fusion)
    if bras:
        base.append((bras, poignet, s * 0.95))
    d.piece(formes, couleur, w=w, fusion=base)
    if type_ == 'poing':
        d.courbe([L(0.42, 0.44), L(0.78, 0.14), L(0.66, -0.16)], w=F)
    return formes


def bras(d, epaule, coude, poignet, r, couleur, corps=None, main=None, angle=None, pouce=1, w=T, type_='moufle', zone=None):
    """Bras de l'épaule au poignet, qui s'affine ; la main suit l'avant-bras sauf angle donné."""
    formes = membre(epaule, coude, poignet, r, r * 0.86, r * 0.68)
    fusion = [(corps, epaule, zone or r * 2.1)] if corps else []
    d.piece(formes, couleur, w=w, fusion=fusion)
    if main:
        a = math.degrees(math.atan2(poignet[1] - coude[1], poignet[0] - coude[0])) if angle is None else angle
        main_(d, poignet, a, main, couleur, bras=formes, pouce=pouce, type_=type_)
    return formes


def soulier(d, cheville, sens, s, couleur, jambe=None, w=None):
    """Chaussure de profil, semelle à plat ; le sol est à cheville[1] + 0.5 s."""
    ax, ay = cheville
    w = min(T, max(D, s * 0.2)) if w is None else w
    P = lambda x, y: (ax + sens * x * s, ay + y * s)
    forme = blob([P(-0.45, -0.12), P(-0.05, -0.3), P(0.38, -0.2), P(0.72, 0.02), P(1.06, 0.14), P(1.14, 0.38),
                  P(0.95, 0.5), P(0.3, 0.5), P(-0.32, 0.5), P(-0.52, 0.34)], pas=5)
    d.piece([forme], couleur, w=w)
    d.ligne(P(-0.42, 0.29), P(1.06, 0.29), w=F, courbe=0.01)


def soulier_face(d, cheville, s, couleur, vers_=0.0, w=None):
    """Chaussure vue de face, la pointe un peu ouverte du côté `vers_` (-1 à 1) ; sol à cheville[1] + 0.55 s."""
    ax, ay = cheville
    w = min(T, max(D, s * 0.2)) if w is None else w
    P = lambda x, y: (ax + (x + vers_ * 0.3) * s, ay + y * s)
    forme = blob([P(-0.42, -0.14), P(0, -0.26), P(0.42, -0.14), P(0.68, 0.24), P(0.56, 0.52), P(0, 0.56),
                  P(-0.56, 0.52), P(-0.68, 0.24)], pas=5)
    d.piece([forme], couleur, w=w)
    d.courbe([P(-0.52, 0.34), P(0, 0.26), P(0.52, 0.34)], w=F)


def sol(d, x0, x1, y, touffes=()):
    d.ligne((x0, y), (x1, y), w=D, courbe=0.004, tremble=0.8, bouts=(0.3, 0.3))
    for x in touffes:
        for dx, dy, h in ((-4, -5, 0), (0, -8, 0), (4, -5, 0)):
            d.ligne((x + dx * 0.45, y - 0.5), (x + dx, y + dy - h), w=F, courbe=0.08)


# ------------------------------------------------------------------ 1. grandir
def enfant_debout(d, x, gy, h, r, jambe, lse, lh, pose, incline=0.0, **traits):
    """Le même enfant à un âge donné, de face. h : taille ; r : tête ; jambe : hanche au sol ;
    lse, lh : demi-largeurs des épaules et des hanches. `pose` place les bras et l'objet."""
    C = 'il-ciel'
    cy = gy - h + r                      # centre de la tête
    ys = cy + r * 0.93                   # haut du buste
    hy = gy - jambe                      # hanches
    k = lse / 17                         # épaisseur des membres
    corps = [blob([(x - lse * 0.45, ys), (x, ys - 2), (x + lse * 0.45, ys), (x + lse * 0.93, ys + 7), (x + lse, ys + 17),
                   (x + lh * 1.02, hy - 8), (x + lh, hy + 2), (x, hy + 6), (x - lh, hy + 2), (x - lh * 1.02, hy - 8),
                   (x - lse, ys + 17), (x - lse * 0.93, ys + 7)], pas=6)]
    s = 9.6 * k                          # chaussure
    ya = gy - s * 0.56
    jambes = []
    for c in (-1, 1):
        jambes += membre((x + c * lh * 0.52, hy - 3), (x + c * lh * 0.55, vers((0, hy), (0, ya), 0.52)[1]),
                         (x + c * lh * 0.6, ya - 1), 6.2 * k, 4.7 * k, 3.6 * k)
    ep = {c: (x + c * (lse - 3.6 * k), ys + 10) for c in (-1, 1)}
    if pose == 'sac':                    # le sac dépasse derrière, à gauche
        sac = blob([(x - lse - 9, ys + 10), (x - lse - 2, ys + 3), (x - lse + 10, ys + 8), (x - lse + 10, ys + 45),
                    (x - lse - 2, ys + 50), (x - lse - 10, ys + 40)], pas=6)
        d.piece([sac], 'il-gris', deca=(2, 1.5))
        d.courbe([(x - lse - 9, ys + 27), (x - lse - 2, ys + 25), (x - lse + 4, ys + 27)], w=D)
        d.courbe([(x - lse - 6, ys + 5), (x - lse - 7, ys - 2), (x - lse + 1, ys)], w=D)
    d.piece(corps + jambes, C, deca=(2.2, 1.6))
    for c in (-1, 1):
        soulier_face(d, (x + c * lh * 0.6, ya), s, C, vers_=c * 0.55)
    tete(d, (x + (2 if pose == 'sac' else 0), cy + (1 if pose == 'sac' else 0)), r, C, incline=incline, **traits)
    rb = 5.0 * k
    m = 9.4 * k
    z = lse * 0.8
    if pose == 'ballon':
        bras(d, ep[-1], (x - lse - 7, ys + 24), (x - lse - 8, ys + 41), rb, C, corps=corps, main=m, pouce=-1, zone=z)
        b, rr = (x + lse + 4, hy - 13), 12.5
        d.piece([ell(*b, rr)], 'il-peche', deca=(2, 1.6))
        d.courbe([(b[0] - 3, b[1] - rr + 1), (b[0] - 7, b[1] - 1), (b[0] - 2, b[1] + rr - 1)], w=F)
        d.courbe([(b[0] + 4, b[1] - rr + 2), (b[0] + 1, b[1]), (b[0] + 6, b[1] + rr - 2)], w=F)
        d.courbe([(b[0] - rr + 1, b[1] - 2), (b[0], b[1] + 2), (b[0] + rr - 1, b[1] - 1)], w=F)
        bras(d, ep[1], (x + lse + 14, ys + 19), (x + lse + 9, hy - 2), rb, C, corps=corps, main=m, angle=196, pouce=1, zone=z)
    elif pose == 'cahier':
        cx, cyy = x - 1, ys + 33
        bras(d, ep[-1], (x - lse - 14, ys + 30), (cx - 13, cyy + 9), rb, C, corps=corps, zone=z)
        bras(d, ep[1], (x + lse + 14, ys + 30), (cx + 13, cyy + 11), rb, C, corps=corps, zone=z)
        cahier = tourne(rect(cx - 12, cyy - 15, 25, 31, 2.5), (cx, cyy), -6)
        d.piece([cahier], 'il-gris', deca=(2, 1.5), w=D * 1.15)
        d.ligne(*tourne([(cx - 8, cyy - 13), (cx - 8, cyy + 14)], (cx, cyy), -6), w=F, courbe=0)
        d.piece([tourne(rect(cx - 5, cyy - 9, 14, 8, 1.5), (cx, cyy), -6)], w=F)
        main_(d, (cx - 14, cyy + 8), -8, m, C, pouce=-1)
        main_(d, (cx + 14, cyy + 10), 188, m, C, pouce=1)
    elif pose == 'sac':
        d.courbe([(x - lse + 7, ys + 7), (x - lse + 5, ys + 17), (x - lse + 6, ys + 32), (x - lse + 3, ys + 45)], w=D * 1.15)
        d.courbe([(x - lse + 13, ys + 7), (x - lse + 11, ys + 18), (x - lse + 12, ys + 32), (x - lse + 9, ys + 45)], w=D * 1.15)
        bras(d, ep[1], (x + lse + 3, ys + 37), (x + lse + 2, ys + 62), rb, C, corps=corps, main=m, pouce=1, zone=z)
        bras(d, ep[-1], (x - lse - 6, ys + 34), (x - lse + 4, ys + 26), rb, C, corps=corps, main=m, angle=-20, type_='poing', zone=z)
    elif pose == 'telephone':
        bras(d, ep[-1], (x - lse - 7, ys + 37), (x - lse - 4, ys + 66), rb, C, corps=corps, main=m, pouce=-1, zone=z)
        bras(d, ep[1], (x + lse + 6, ys + 37), (x + 7, ys + 37), rb, C, corps=corps, zone=z)
        tel = tourne(rect(x - 6, ys + 19, 13, 23, 3), (x, ys + 30), -12)
        d.piece([tel], 'il-gris', deca=(1.2, 1), w=D * 1.15)
        d.ligne(*tourne([(x - 2, ys + 22.5), (x + 3, ys + 22.5)], (x, ys + 30), -12), w=F)
        main_(d, (x + 10, ys + 37), 182, m, C, pouce=1)


def grandir():
    d = Dessin(320, 258, 11)
    gy = 222
    sol(d, 5, 315, gy, touffes=(78, 236))
    enfant_debout(d, 37, gy, 132, 18.0, 47, 15.5, 12.0, 'ballon', incline=-7,
                  regard=(0.1, -0.08), bouche='grand')
    enfant_debout(d, 113, gy, 156, 19.0, 61, 17.5, 13.0, 'cahier', incline=3,
                  regard=(0.0, 0.0), bouche='sourire')
    enfant_debout(d, 195, gy, 172, 19.5, 71, 19.0, 13.8, 'sac', incline=10,
                  regard=(-0.08, 0.14), bouche='neutre')
    enfant_debout(d, 279, gy, 192, 20.0, 83, 22.0, 14.5, 'telephone', incline=-3,
                  regard=(-0.06, 0.0), bouche='petit')
    for x, s in ((38, '7 ans'), (114, '11 ans'), (194, '13 ans'), (280, '16 ans')):
        d.texte(x, 249, s, gras=True)
    return d


# ------------------------------------------------------------------ 2. iceberg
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


# ------------------------------------------------------------------ 3. la nuit, le téléphone
def nuit():
    d = Dessin(320, 250, 31)
    gy = 208
    # murs : plafond, cloison vue en coupe, plancher
    d.ligne((6, 14), (314, 14), w=D)
    d.piece([rect(196, 14, 10, gy - 14, 1)], 'il-gris', deca=(1.5, 0), w=D * 1.15)
    for y in range(22, gy - 6, 15):
        d.ligne((197, y + 8), (205, y), w=F, courbe=0)
    sol(d, 4, 316, gy)
    # fenêtre sur la nuit
    d.piece([rect(34, 34, 66, 62, 2)], 'il-nuit', deca=(1.5, 1.5))
    d.ligne((67, 35), (67, 95), w=D)
    d.ligne((35, 65), (99, 65), w=D)
    d.ligne((29, 100), (105, 100), w=T)
    lune = [pol((52, 50), a, 9.5) for a in range(55, 306, 10)] + [pol((57.5, 50), a, 7.8) for a in range(266, 93, -10)]
    d.piece([lune], 'il-pa', w=F)
    for x, y in ((84, 45), (91, 57), (78, 56), (45, 82), (88, 83)):
        d.ligne((x - 2.6, y), (x + 2.6, y), w=F, courbe=0)
        d.ligne((x, y - 2.6), (x, y + 2.6), w=F, courbe=0)
    # table de nuit et réveil
    d.piece([rect(10, 168, 28, 6, 2)], 'il-gris', deca=(1.5, 1), w=D)
    d.piece([rect(13, 174, 22, 22, 1)], 'il-gris', deca=(1.5, 1), w=D)
    d.ligne((14, 185), (34, 185), w=F)
    d.point((24, 179.5), 1.5)
    for x in (15, 33):
        d.ligne((x, 196), (x, gy), w=D)
    d.piece([ell(24, 156, 10)], 'il-peche', deca=(1.3, 1), w=D)
    for c in (-1, 1):
        d.piece([ell(24 + c * 8, 146, 4.6, 3.8, rot=c * 35)], 'il-peche', w=F)
        d.ligne((24 + c * 6, 164), (24 + c * 9, 168), w=D)
    d.ligne((24, 146), (24, 143), w=F)
    d.ligne((24, 156), (24, 150.5), w=F, courbe=0)
    d.ligne((24, 156), (28.5, 157.5), w=F, courbe=0)
    # le lit : tête de lit, sommier, pieds
    d.piece([rect(42, 122, 9, 76, 3)], 'il-gris', deca=(1.5, 1))
    d.ligne((45, 198), (45, gy), w=T)
    d.piece([rect(50, 172, 132, 13, 3)], 'il-pa')
    d.piece([rect(49, 185, 137, 8, 2)], 'il-gris', deca=(1.5, 1))
    d.piece([rect(180, 150, 8, 48, 3)], 'il-gris', deca=(1.5, 1))
    d.ligne((184, 198), (184, gy), w=T)
    # oreiller et dormeur
    d.piece([blob([(52, 172), (53, 161), (62, 157), (80, 161), (94, 162), (96, 171), (74, 173)])], 'il-pa', w=D)
    d.courbe([(57, 166), (63, 163), (68, 164)], w=F)
    tete(d, (75, 148), 17, 'il-ciel', incline=-14, regard=(0.14, 0.06), yeux='fermes', bouche='petit')
    drap = blob([(87, 154), (97, 146), (108, 142), (120, 147), (132, 153), (146, 146), (158, 152), (166, 156), (172, 147),
                 (180, 151), (181, 164), (180, 180), (150, 181), (110, 180), (88, 181), (84, 168)], pas=7)
    d.piece([drap], 'il-ciel', deca=(2.4, 1.8))
    d.courbe([(88, 161), (104, 156), (118, 160), (126, 166)], w=D)      # revers du drap
    d.courbe([(146, 148), (141, 160), (146, 172)], w=F)
    d.courbe([(166, 157), (170, 166), (166, 175)], w=F)
    for x, y, k in ((95, 124, 7), (108, 110, 9), (123, 92, 11)):
        d.trait([(x, y), (x + k, y), (x, y + k), (x + k, y + k)], w=D if k < 10 else T * 0.85, tremble=0.2)
    # l'autre pièce : console, téléphone qui charge, prise et câble
    d.piece([rect(230, 148, 66, 7, 2)], 'il-gris', deca=(1.5, 1))
    for x0, x1 in ((236, 233), (290, 293)):
        d.ligne((x0, 156), (x1, gy), w=T)
    d.ligne((235, 184), (291, 184), w=D)
    d.piece([rect(249, 111, 23, 37, 4)], 'il-gris', deca=(1.6, 1.2))
    d.piece([rect(252, 116, 17, 26, 1.5)], 'il-pa', w=F)
    d.piece([rect(255, 124, 10, 15, 1.5)], w=F)
    d.ligne((258, 122), (262, 122), w=D, courbe=0)
    d.aplat('il-e', [(261, 126), (257, 133), (260, 133), (258.5, 138), (263.5, 130.5), (260.5, 130.5), (263, 126)])
    d.courbe([(264, 148), (268, 160), (284, 166), (298, 156), (303, 138), (306, 126), (307, 121)], w=D)
    d.piece([rect(298, 100, 17, 20, 3)], 'il-pa', w=D)
    d.piece([rect(301.5, 112, 11, 10, 3)], 'il-gris', w=D)
    d.point((303.5, 106), 1.3)
    d.point((310, 106), 1.3)
    # un cadre et sa suspension au mur
    d.ligne((250, 45), (261, 35), w=F, courbe=0)
    d.ligne((261, 35), (272, 45), w=F, courbe=0)
    d.piece([rect(241, 45, 40, 30, 2)], 'il-pa', w=D)
    d.courbe([(244, 70), (253, 58), (260, 66), (267, 55), (278, 70)], w=F)
    d.piece([ell(251, 54, 3.4)], w=F)
    d.texte(100, 236, 'La chambre', gras=True)
    d.texte(261, 236, 'À côté', gras=True)
    return d


# ------------------------------------------------------------------ personnage de profil, pour l'accroupi
def adulte_accroupi(d, x, gy, couleur='il-sauge', bouche='neutre', sourcils='doux', regard=(0.3, 0.1), incline=6,
                    bras_avant=None):
    """Adulte accroupi, tourné vers la droite, cheville proche en (x, gy-6). Le bras : (coude, poignet, angle, pouce).
    Le bras du fond est caché par le buste."""
    cheville, genou, hanche = (x, gy - 6), (x + 29, gy - 37), (x - 9, gy - 31)
    poitrine = (x + 2, gy - 72)
    epaule = (x + 4, gy - 71)
    # jambe et bras du fond
    d.piece([capsule((x + 9, gy - 29), (cheville[0] - 14, cheville[1]), 7.5, 5)], couleur, deca=(1.6, 1.2))
    soulier(d, (cheville[0] - 14, cheville[1]), 1, 12, couleur)
    buste = [capsule(hanche, poitrine, 13.5, 16.5)]
    jambe = membre(hanche, genou, cheville, 12.5, 8.6, 5.6)
    d.piece(buste, couleur, deca=(2.4, 1.8))
    d.piece(jambe, couleur, fusion=[(buste, hanche, 25)])
    soulier(d, cheville, 1, 13, couleur)
    tete(d, (x + 11, gy - 100), 20.5, couleur, incline=incline, regard=regard, bouche=bouche, sourcils=sourcils)
    if bras_avant:
        co, po, an, pc = bras_avant
        bras(d, epaule, co, po, 7.2, couleur, corps=buste, main=12.5, angle=an, pouce=pc)


def cube(d, x, y, c, couleur, angle=0, w=D * 1.2):
    """Cube de bois posé sur sa base (x : centre, y : bas), avec le dessus visible."""
    face = tourne(rect(x - c / 2, y - c, c, c, 2), (x, y - c / 2), angle)
    dessus = tourne([(x - c / 2 + 1, y - c), (x - c / 2 + 5, y - c - 4), (x + c / 2 + 4, y - c - 4), (x + c / 2, y - c)], (x, y - c / 2), angle)
    cote = tourne([(x + c / 2, y - c), (x + c / 2 + 4, y - c - 4), (x + c / 2 + 4, y - 4), (x + c / 2, y)], (x, y - c / 2), angle)
    d.piece([dessus], 'il-pa', w=D)
    d.piece([cote], 'il-pa', w=D)
    d.piece([face], couleur, deca=(1.4, 1), w=w)
    d.arc((x, y - c / 2), c * 0.2, 0, 360, w=F)


# ------------------------------------------------------------------ 4. arrêter, nommer, réparer
def enfant_debout_colere(d, x, gy, pose):
    """L'enfant tourné vers la gauche (vers l'adulte)."""
    C = 'il-ciel'
    hanche, poitrine = (x + 2, gy - 37), (x, gy - 62)
    buste = [capsule(hanche, poitrine, 11.5, 13.5)]
    jambes = []
    pieds = ((x - 9, gy - 6), (x + 11, gy - 6))
    for i, p in enumerate(pieds):
        jambes += membre((hanche[0] - 4 + 8 * i, hanche[1] + 2), (vers(hanche, p, 0.5)[0] - 1, gy - 21), p, 7.2, 5.4, 4.2)
    if pose == 'leve':
        bras(d, (x + 6, gy - 62), (x + 22, gy - 52), (x + 27, gy - 36), 5.4, C, main=9.5, type_='poing')
    else:
        bras(d, (x + 8, gy - 62), (x + 20, gy - 48), (x + 19, gy - 32), 5.4, C, main=9.8, type_='poing')
    d.piece(buste + jambes, C, deca=(2.2, 1.6))
    for p in pieds:
        soulier(d, p, -1, 10.5, C)
    if pose == 'leve':
        tete(d, (x - 1, gy - 88), 18, C, incline=-4, regard=(-0.3, 0.04), bouche='parle', sourcils='faches')
        co, po = (x - 17, gy - 56), (x - 34, gy - 79)
        arm = bras(d, (x - 7, gy - 63), co, po, 5.6, C, corps=buste, zone=10)
        cube(d, x - 39, gy - 85, 15, 'il-peche', angle=-18)
        main_(d, po, -114, 10, C, bras=arm, pouce=1)
    else:
        tete(d, (x - 3, gy - 86), 18, C, incline=-10, regard=(-0.26, 0.12), bouche='moue', sourcils='faches')
        bras(d, (x - 6, gy - 62), (x - 18, gy - 48), (x - 19, gy - 32), 5.4, C, corps=buste, main=9.8, type_='poing', zone=10)


def bulle(d, x, y, w, h, pointe, lignes):
    corps = rect(x, y, w, h, 16)
    a = (x + w * 0.2, y + h - 2)
    queue = [a, (a[0] + 20, a[1]), pointe]
    d.piece([corps, queue], w=D * 1.2)
    for i, l in enumerate(lignes):
        d.texte(x + w / 2, y + h / 2 + 6 - 11 * (len(lignes) - 1) + 22 * i, l)


def arreter():
    d = Dessin(320, 640, 47)
    # 1. il arrête le geste
    d.texte(12, 26, '1. Il arrête le geste', gras=True, ancre='start')
    gy = 182
    sol(d, 8, 312, gy)
    cube(d, 252, gy, 18, 'il-gris')
    cube(d, 279, gy, 17, 'il-peche')
    cube(d, 266, gy - 22, 16, 'il-gris', angle=8)
    cube(d, 30, gy, 15, 'il-gris', angle=0)
    enfant_debout_colere(d, 196, gy, 'leve')
    # la main de l'adulte entoure l'avant-bras de l'enfant
    adulte_accroupi(d, 100, gy, regard=(0.34, 0.06), bouche='neutre',
                    bras_avant=((129, gy - 61), (158, gy - 68), -6, 1))
    for a, b in (((143, gy - 104), (136, gy - 110)), ((150, gy - 110), (147, gy - 120))):
        d.ligne(a, b, w=D)
    d.ligne((12, 204), (308, 204), w=F, courbe=0.004)
    # 2. il nomme l'émotion
    d.texte(12, 232, '2. Il nomme l’émotion', gras=True, ancre='start')
    gy = 414
    sol(d, 8, 312, gy)
    cube(d, 260, gy, 18, 'il-gris')
    cube(d, 286, gy, 15, 'il-peche', angle=0)
    cube(d, 34, gy, 16, 'il-gris')
    enfant_debout_colere(d, 208, gy, 'serre')
    adulte_accroupi(d, 92, gy, regard=(0.36, 0.08), bouche='parle',
                    bras_avant=((122, gy - 56), (148, gy - 61), -12, -1))
    bulle(d, 108, 248, 172, 38, (125, 299), ['Tu es en colère'])
    for p in (((232, gy - 112), (239, gy - 118)), ((237, gy - 100), (247, gy - 101))):
        d.ligne(*p, w=D)
    d.ligne((12, 436), (308, 436), w=F, courbe=0.004)
    # 3. l'enfant répare
    d.texte(12, 464, '3. L’enfant répare', gras=True, ancre='start')
    gy = 620
    sol(d, 8, 312, gy)
    cube(d, 165, gy, 20, 'il-peche')
    cube(d, 165, gy - 24, 19, 'il-gris')
    cube(d, 164, gy - 47, 18, 'il-peche', angle=-6)
    cube(d, 288, gy, 15, 'il-gris', angle=0)
    enfant_genou(d, 225, gy)
    adulte_accroupi(d, 86, gy, regard=(0.34, 0.16), bouche='sourire', incline=10,
                    bras_avant=((119, gy - 51), (143, gy - 21), 4, 1))
    return d


def enfant_genou(d, x, gy):
    """L'enfant à genou, tourné vers la gauche, qui pose un cube sur la tour."""
    C = 'il-ciel'
    hanche, poitrine = (x + 8, gy - 28), (x, gy - 52)
    # jambe arrière : genou au sol
    arriere = membre(hanche, (x + 2, gy - 7), (x + 30, gy - 7), 8.5, 6.6, 4.4)
    d.piece(arriere, C, deca=(1.8, 1.4))
    soulier(d, (x + 31, gy - 7), 1, 10, C)
    buste = [capsule(hanche, poitrine, 11.5, 13)]
    d.piece(buste, C, deca=(2.2, 1.6))
    avant = membre((x + 6, gy - 27), (x - 19, gy - 34), (x - 16, gy - 7), 8.5, 6.4, 4.4)
    d.piece(avant, C, fusion=[(buste, hanche, 12)])
    soulier(d, (x - 16, gy - 6), -1, 10.5, C)
    tete(d, (x - 5, gy - 76), 18, C, incline=-12, regard=(-0.28, 0.14), bouche='petit')
    bras(d, (x + 2, gy - 52), (x - 17, gy - 49), (x - 38, gy - 66), 5.6, C, corps=buste, main=9.8, angle=192, pouce=-1, zone=10)


# ------------------------------------------------------------------ 5. côte à côte
def jambes_assises(d, x, gy, siege, couleur, ecart, pied_y, r, buste):
    """Jambes de face d'une personne assise : cuisses vers nous (raccourcies), puis les tibias."""
    formes = []
    for c in (-1, 1):
        hanche, genou = (x + c * ecart * 0.7, siege - 6), (x + c * ecart, siege + 9)
        formes += membre(hanche, genou, (x + c * ecart * 0.95, pied_y - r), r * 1.55, r * 1.3, r * 0.8)
    d.piece(formes, couleur, fusion=[(buste, (x, siege), ecart + r * 2.4)])
    for c in (-1, 1):
        soulier_face(d, (x + c * ecart * 0.95, pied_y - r * 1.0), r * 2.0, couleur, vers_=c * 0.5)
        d.arc((x + c * ecart, siege + 7), r * 1.1, 25, 155, w=F)


def ecouter():
    d = Dessin(320, 236, 53)
    gy = 214
    siege = 158
    sol(d, 6, 314, gy, touffes=(22, 300))
    # arbre derrière
    d.piece([[(27, 104), (36, 104), (37, 180), (41, gy), (25, gy), (28, 180)]], 'il-gris', w=D)
    feuilles = blob([(10, 104), (3, 84), (16, 70), (14, 52), (34, 46), (48, 58), (62, 68), (57, 88), (65, 106), (48, 118), (34, 112), (20, 122)], pas=6)
    d.piece([feuilles], 'il-sauge', deca=(3, 2), w=D)
    d.courbe([(31, 120), (28, 104), (21, 93)], w=D)
    d.courbe([(32, 112), (42, 98)], w=D)
    for x, y in ((22, 68), (44, 76), (46, 102)):
        d.courbe([(x - 5, y), (x, y - 4), (x + 5, y)], w=F)
    # nuage
    d.courbe([(246, 52), (240, 47), (244, 38), (255, 38), (261, 29), (275, 30), (280, 39), (291, 40), (293, 50), (284, 54), (246, 52)], w=D)
    # dossier du banc
    for x in (58, 270):
        d.piece([rect(x, 100, 7, siege - 98, 2)], 'il-gris', w=D)
    for y in (106, 126):
        d.piece([rect(48, y, 236, 11, 4)], 'il-peche', deca=(2, 1.5))
    # pieds en fonte, derrière les jambes
    for x, c in ((60, -1), (268, 1)):
        d.piece([capsule((x + 4, siege + 8), (x + 4 + c * 3, gy - 3), 4.2, 3.4)], 'il-gris', w=D)
        d.piece([rect(x + c * 3 - 4, gy - 5, 16, 5, 2)], 'il-gris', w=D)
    d.ligne((64, 190), (272, 190), w=D)
    # assise
    d.piece([rect(46, siege, 240, 11, 4)], 'il-peche', deca=(2, 1.5))
    # accoudoirs
    for x in (48, 272):
        d.piece([rect(x + 2, 141, 7, siege - 141, 2)], 'il-gris', w=D)
        d.piece([rect(x - 6, 135, 23, 7, 3.5)], 'il-gris', deca=(1.2, 1), w=D)

    # l'adulte, tourné vers l'enfant, se tait
    A, x = 'il-sauge', 126
    buste_a = [blob([(x - 8, 92), (x + 6, 89), (x + 19, 93), (x + 28, 103), (x + 26, 130), (x + 22, siege - 2), (x, siege + 2),
                     (x - 22, siege - 2), (x - 26, 130), (x - 24, 102), (x - 17, 94)], pas=7)]
    d.piece(buste_a, A, deca=(2.6, 2))
    jambes_assises(d, x - 1, gy, siege, A, 14, gy + 1, 7, buste_a)
    tete(d, (x + 8, 70), 23, A, incline=11, regard=(0.32, 0.08), bouche='petit', sourcils='doux')
    bras(d, (x - 19, 108), (x - 29, 132), (x - 15.5, 145), 7.4, A, corps=buste_a, main=12, angle=76, pouce=-1, zone=15)
    bras(d, (x + 20, 108), (x + 29, 132), (x + 15.5, 145), 7.4, A, corps=buste_a, main=12, angle=104, pouce=1, zone=15)

    # l'enfant, les mains sur l'assise, les pieds qui ne touchent pas le sol
    E, x = 'il-ciel', 208
    buste_e = [blob([(x - 8, 113), (x, 111), (x + 9, 113), (x + 18, 122), (x + 17, 142), (x + 15, siege - 2), (x, siege + 1),
                     (x - 15, siege - 2), (x - 17, 142), (x - 18, 122)], pas=7)]
    d.piece(buste_e, E, deca=(2.4, 1.8))
    jambes_assises(d, x, gy, siege, E, 10, 198, 5.4, buste_e)
    tete(d, (x - 2, 95), 19, E, incline=4, regard=(-0.12, 0.12), bouche='parle')
    bras(d, (x - 13, 124), (x - 26, 138), (x - 29, 152), 5.2, E, corps=buste_e, main=9.5, angle=100, pouce=-1, zone=10)
    bras(d, (x + 13, 124), (x + 26, 138), (x + 29, 152), 5.2, E, corps=buste_e, main=9.5, angle=80, pouce=1, zone=10)
    return d


# ------------------------------------------------------------------ 6. adulte refuge
def refuge():
    d = Dessin(320, 232, 61)
    gy = 212
    sol(d, 6, 314, gy)
    # fenêtre : dehors il pleut
    d.piece([rect(20, 20, 72, 70, 2)], 'il-gris', deca=(1.5, 1.5))
    d.courbe([(31, 46), (28, 40), (33, 34), (42, 35), (47, 27), (59, 28), (63, 36), (74, 36), (77, 45), (70, 48), (31, 46)], w=D)
    for x, y in ((32, 56), (44, 62), (58, 54), (70, 64), (80, 55), (36, 74), (50, 77), (64, 73), (78, 76)):
        d.ligne((x, y), (x - 3.5, y + 9), w=F, courbe=0)
    d.ligne((56, 49), (56, 89), w=D)
    d.ligne((15, 94), (97, 94), w=T)
    # lampe allumée, avec son fil et son interrupteur
    d.ligne((278, 0), (278, 26), w=F)
    d.piece([blob([(263, 44), (268, 30), (278, 26), (288, 30), (293, 44), (278, 46)], pas=6)], 'il-peche', deca=(2, 1.5), w=D)
    for a, b in (((264, 52), (259, 60)), ((278, 53), (278, 63)), ((292, 52), (297, 60))):
        d.ligne(a, b, w=F)
    # tapis
    d.piece([ell(166, gy - 1, 132, 10)], 'il-gris', deca=(2.5, 1.8), w=D)
    for c in (-1, 1):
        for k in (-5, 0, 5):
            d.ligne((166 + c * 131, gy - 1 + k), (166 + c * 138, gy - 1 + k * 1.3), w=F)

    # l'adulte, assis en tailleur, stable
    A, x = 'il-sauge', 122
    buste = [blob([(x - 10, 115), (x + 4, 112), (x + 18, 115), (x + 29, 126), (x + 28, 150), (x + 24, 174), (x, 183),
                   (x - 24, 174), (x - 28, 150), (x - 27, 125), (x - 19, 117)], pas=7)]
    cuisses = [capsule((x - 14, 173), (x - 49, 183), 11.5, 10), capsule((x + 14, 173), (x + 49, 183), 11.5, 10)]
    d.piece(buste + cuisses, A, deca=(2.8, 2))
    # les tibias reviennent vers l'avant et se croisent aux chevilles : celui de dessous d'abord
    for c in (1, -1):
        cheville = (x - c * 18, gy - 4)
        d.piece([capsule((x + c * 50, 184), cheville, 9, 5)], A)
        soulier(d, cheville, -c, 11.5, A)
    tete(d, (x + 7, 91), 23.5, A, incline=10, regard=(0.3, 0.1), bouche='sourire', sourcils='doux')
    # une main posée sur son genou, l'autre ouverte, tournée vers l'enfant, sans le saisir
    bras(d, (x - 20, 132), (x - 41, 153), (x - 49, 167), 7.6, A, corps=buste, main=12.5, angle=97, pouce=-1, zone=15)
    bras(d, (x + 20, 132), (x + 39, 154), (x + 59, 157), 7.6, A, corps=buste, main=14, angle=-14, pouce=-1, zone=15)

    # l'enfant, genoux remontés, qui penche la tête de son côté
    E, x = 'il-ciel', 236
    buste_e = [capsule((x + 9, 195), (x - 2, 162), 15, 14)]
    loin = membre((x + 4, 196), (x - 12, 173), (x - 22, 202), 9, 6.6, 4.8)
    d.piece(loin, E, deca=(1.8, 1.4))
    soulier(d, (x - 23, 204), -1, 10.5, E)
    d.piece(buste_e, E, deca=(2.4, 1.8))
    pres = membre((x + 10, 198), (x - 18, 167), (x - 12, 204), 10, 7.6, 5)
    d.piece(pres, E, fusion=[(buste_e, (x + 9, 196), 16)])
    soulier(d, (x - 13, 206), -1, 11.5, E)
    tete(d, (x - 10, 137), 19.5, E, incline=-13, regard=(-0.18, 0.12), bouche='petit')
    bras(d, (x + 2, 163), (x + 6, 188), (x - 21, 180), 5.8, E, corps=buste_e, main=10.5, angle=186, pouce=-1, zone=10)
    return d


# ------------------------------------------------------------------ 7. les témoins vont vers l'enfant seul
def marcheur(d, x, gy, r, couleur, sens, k=1.0, salut=False, **traits):
    """Enfant qui marche, de trois quarts, vers `sens` (-1 : la gauche)."""
    S = lambda dx, h: (x + sens * dx * k, gy - h * k)
    hanche, poitrine = S(-1, 41), S(2, 66)
    # bras et jambe du fond
    bras(d, S(-4, 66), S(-15, 53), S(-18, 38), 5.3 * k, couleur, main=9.3 * k, w=T * min(1, k + 0.15))
    arriere = membre(S(-3, 40), S(-9, 24), S(-19, 9), 7.4 * k, 5.4 * k, 4 * k)
    d.piece(arriere, couleur, deca=(1.8, 1.4))
    soulier(d, S(-20, 8), sens, 10.5 * k, couleur)
    buste = [capsule(hanche, poitrine, 12 * k, 14 * k)]
    d.piece(buste, couleur, deca=(2.2, 1.6))
    avant = membre(S(2, 40), S(12, 25), S(13, 6), 7.6 * k, 5.6 * k, 4.2 * k)
    d.piece(avant, couleur, fusion=[(buste, hanche, 13 * k)])
    soulier(d, S(13, 5.6), sens, 11 * k, couleur)
    tete(d, S(5, 91), r, couleur, **traits)
    if salut:
        bras(d, S(7, 66), S(23, 56), S(33, 72), 5.6 * k, couleur, corps=buste, main=10.5 * k, angle=-90 + sens * 22, pouce=-sens, zone=11 * k)
    else:
        bras(d, S(5, 66), S(12, 50), S(24, 45), 5.6 * k, couleur, corps=buste, main=10 * k, pouce=-sens, zone=11 * k)


def temoins():
    d = Dessin(320, 232, 71)
    gy = 212
    # l'école au fond : mur, toit en tôle, porte, fenêtres à volets
    base = 142
    d.piece([rect(100, 62, 208, base - 62, 1)], 'il-pa', w=D)
    d.piece([[(92, 63), (112, 36), (296, 36), (316, 63)]], 'il-gris', deca=(2, 1.5), w=D)
    for x in range(120, 292, 13):
        d.ligne((x, 39), (x - 3 + (x - 204) * 0.06, 61), w=F, courbe=0)
    for x in (112, 182):
        d.piece([rect(x, 80, 26, 30, 1)], 'il-gris', deca=(1, 1), w=D)
        d.ligne((x + 13, 81), (x + 13, 109), w=F)
        for c, x0 in ((-1, x), (1, x + 26)):
            d.piece([rect(x0 - 11 if c < 0 else x0 + 1, 80, 10, 30, 1)], w=F)
            for y in (88, 95, 102):
                d.ligne((x0 + c * 3, y), (x0 + c * 9, y), w=F, courbe=0)
        d.ligne((x - 3, 112), (x + 29, 112), w=D)
    d.piece([rect(236, 90, 30, base - 90, 2)], 'il-gris', deca=(1, 1), w=D)
    d.ligne((251, 91), (251, base - 1), w=F)
    d.point((247, 118), 1.7)
    d.ligne((232, base + 4), (270, base + 4), w=D)
    d.ligne((88, base), (316, base), w=D, courbe=0.004)

    # au loin, un camarade : il ne rit plus, il regarde
    x, y = 291, 168
    G = 'il-gris'
    buste = [capsule((x, y - 24), (x, y - 38), 7.6, 8.6)]
    jambes = membre((x - 4, y - 23), (x - 5, y - 13), (x - 5, y - 4), 4.6, 3.4, 2.7) + membre((x + 4, y - 23), (x + 5, y - 13), (x + 6, y - 4), 4.6, 3.4, 2.7)
    d.piece(buste + jambes, G, deca=(1.4, 1), w=D)
    for c in (-1, 1):
        soulier_face(d, (x + c * 5.5, y - 3.4), 6.2, G, vers_=c * 0.5, w=D * 0.9)
    tete(d, (x - 1, y - 57), 12, G, deca=(1.4, 1), w=D, incline=-6, regard=(-0.3, 0.06), bouche='neutre', sourcils='inquiets')
    for c in (-1, 1):
        bras(d, (x + c * 6, y - 38), (x + c * 12, y - 27), (x + c * 12, y - 17), 3.2, G, corps=buste, main=5.8, pouce=c, w=D, zone=7)

    d.ligne((x - 19, y + 1), (x + 19, y + 1), w=F, courbe=0.01)      # le sol sous les pieds de celui qui est loin

    # l'enfant seul, tête basse, les bras qui pendent
    E, x = 'il-ciel', 48
    buste = [capsule((x, gy - 40), (x + 1, gy - 64), 12, 14.5)]
    jambes = membre((x - 6, gy - 39), (x - 7, gy - 22), (x - 8, gy - 6), 7.4, 5.5, 4.2) + membre((x + 6, gy - 39), (x + 6, gy - 22), (x + 7, gy - 6), 7.4, 5.5, 4.2)
    d.piece(buste + jambes, E, deca=(2.2, 1.6))
    for c, px in ((-1, -8), (1, 7)):
        soulier_face(d, (x + px, gy - 6), 10, E, vers_=c * 0.2 + 0.35)
    tete(d, (x + 8, gy - 87), 18.5, E, incline=14, regard=(0.14, 0.24), bouche='neutre', sourcils='inquiets')
    for c in (-1, 1):
        bras(d, (x + 1 + c * 9, gy - 63), (x + c * 21, gy - 48), (x + c * 21, gy - 33), 5.2, E, corps=buste, main=9.4, angle=90 - c * 6, pouce=c, zone=10)

    # deux camarades viennent vers lui
    marcheur(d, 207, gy, 17.5, 'il-sauge', -1, k=0.95, incline=-5, regard=(-0.3, 0.04), bouche='sourire')
    marcheur(d, 140, gy, 18.5, 'il-sauge', -1, k=1.03, salut=True, incline=-8, regard=(-0.3, 0.06), bouche='grand')
    sol(d, 6, 314, gy, touffes=(98, 262))
    return d


# ------------------------------------------------------------------ 8. vignettes de l'accueil, sans texte
def vignette_comprendre():
    d = Dessin(240, 150, 83)
    gy = 139
    sol(d, 8, 232, gy, touffes=(30, 204))
    # soleil et fleur
    d.piece([ell(204, 26, 10)], 'il-peche', deca=(1.5, 1.2), w=D)
    for a in range(0, 360, 45):
        d.ligne(pol((204, 26), a, 14), pol((204, 26), a, 19), w=F)
    d.ligne((214, gy), (215, 124), w=D)
    for a in range(0, 360, 72):
        d.piece([ell(*pol((215, 119), a - 90, 4.4), 3.6, 3.6)], 'il-peche', w=F)
    d.point((215, 119), 2)
    main = (112, 92)
    # l'adulte marche vers la droite et regarde l'enfant
    A = 'il-sauge'
    bras(d, (78, 69), (65, 86), (61, 101), 5.4, A, main=9)
    arr = membre((80, 94), (71, 113), (60, 131), 8, 5.8, 4.2)
    d.piece(arr, A, deca=(1.6, 1.2))
    soulier(d, (59, 132), 1, 10, A)
    buste = [capsule((82, 90), (84, 68), 12.5, 15)]
    d.piece(buste, A, deca=(2, 1.5))
    av = membre((85, 94), (94, 114), (96, 133), 8.2, 6, 4.4)
    d.piece(av, A, fusion=[(buste, (83, 92), 14)])
    soulier(d, (96, 133.6), 1, 10.5, A)
    tete(d, (89, 39), 18, A, incline=12, regard=(0.3, 0.12), bouche='sourire', sourcils='doux')
    bras(d, (88, 68), (99, 85), main, 6, A, corps=buste, zone=11)
    # l'enfant lui donne la main et lève les yeux
    E = 'il-ciel'
    bras(d, (158, 90), (170, 101), (172, 113), 4.2, E, main=7.4)
    arr = membre((148, 109), (141, 121), (133, 133), 6, 4.4, 3.2)
    d.piece(arr, E, deca=(1.4, 1))
    soulier(d, (132, 134), 1, 8, E)
    buste_e = [capsule((150, 106), (151, 90), 9.5, 11)]
    d.piece(buste_e, E, deca=(1.8, 1.4))
    av = membre((153, 109), (159, 122), (160, 134), 6.2, 4.6, 3.4)
    d.piece(av, E, fusion=[(buste_e, (152, 108), 10)])
    soulier(d, (160, 134.6), 1, 8.4, E)
    tete(d, (150, 66), 15, E, incline=-12, regard=(-0.28, -0.1), bouche='sourire')
    bras(d, (145, 90), (132, 101), (118, 94), 4.6, E, corps=buste_e, zone=8)
    main_(d, main, 20, 8.6, A, pouce=-1)
    main_(d, (119, 94.5), 196, 7.4, E, pouce=1)
    return d


def vignette_harcelement():
    d = Dessin(240, 150, 97)
    gy = 139
    sol(d, 8, 232, gy, touffes=(22, 218))
    # muret de briques où ils sont assis
    d.piece([rect(38, 101, 164, 9, 3)], 'il-gris', deca=(1.6, 1.2))
    d.piece([rect(44, 110, 152, gy - 110, 1)], 'il-pa', w=D)
    d.ligne((45, 124), (195, 124), w=F)
    for x, y0, y1 in ((76, 110, 124), (164, 110, 124), (60, 124, 139), (120, 124, 139), (180, 124, 139)):
        d.ligne((x, y0), (x, y1), w=F, courbe=0)
    A, E = 'il-sauge', 'il-ciel'
    buste_e = [capsule((148, 92), (144, 70), 12.5, 14)]
    buste_a = [capsule((92, 92), (96, 68), 13, 15)]
    d.piece(buste_a, A, deca=(2, 1.5))
    # le bras passe derrière le dos ; la main revient sur l'autre épaule
    dos = bras(d, (104, 67), (131, 74), (156, 70), 5.2, A, corps=buste_a, zone=11)
    d.piece(buste_e, E, deca=(2, 1.5))
    main_(d, (157, 69), 62, 9.6, A, pouce=1)
    for x, c, buste in ((92, A, buste_a), (148, E, buste_e)):
        formes = []
        for k in (-1, 1):
            formes += membre((x + k * 6, 97), (x + k * 9, 110), (x + k * 9, 132), 8.2, 6.4, 4.2)
        d.piece(formes, c, fusion=[(buste, (x, 95), 18)])
        for k in (-1, 1):
            soulier_face(d, (x + k * 9, 133), 10, c, vers_=k * 0.5)
    tete(d, (101, 45), 17.5, A, incline=11, regard=(0.3, 0.08), bouche='sourire', sourcils='doux')
    tete(d, (141, 48), 17, E, incline=-4, regard=(-0.26, 0.14), bouche='petit', sourcils='inquiets')
    bras(d, (85, 70), (77, 87), (90, 98), 5.4, A, corps=buste_a, main=9.5, angle=14, pouce=-1, zone=11)
    bras(d, (137, 72), (132, 87), (138, 99), 5, E, corps=buste_e, main=9, angle=78, pouce=-1, zone=10)
    bras(d, (155, 72), (162, 87), (157, 99), 5, E, corps=buste_e, main=9, angle=100, pouce=1, zone=10)
    return d


def telephone(d, c, angle, w=D):
    d.piece([tourne(rect(c[0] - 4.5, c[1] - 9, 9, 18, 3), c, angle)], 'il-gris', deca=(1, 0.8), w=w)


def vignette_aide():
    d = Dessin(240, 150, 101)
    gy = 139
    sol(d, 8, 232, gy)
    E, A = 'il-ciel', 'il-sauge'
    # à gauche : un jeune appelle, debout
    bras(d, (38, 76), (28, 93), (29, 108), 4.8, E, main=8.6)
    jambes = membre((40, 101), (39, 117), (37, 133), 7, 5.2, 3.8) + membre((51, 101), (53, 117), (55, 133), 7, 5.2, 3.8)
    buste = [capsule((45, 99), (46, 75), 11.5, 13.5)]
    d.piece(buste + jambes, E, deca=(2, 1.5))
    soulier_face(d, (37, 133.5), 9.5, E, vers_=-0.4)
    soulier_face(d, (55, 133.5), 9.5, E, vers_=0.5)
    tete(d, (49, 49), 17, E, incline=6, regard=(0.2, 0.06), bouche='parle', sourcils='inquiets')
    telephone(d, (65, 53), -16)
    bras(d, (54, 76), (73, 84), (70, 63), 5.2, E, corps=buste, main=9.2, angle=-118, pouce=1, zone=10)
    # à droite : un adulte écoute, assis, la main ouverte
    d.piece([rect(186, 66, 7, 46, 3)], 'il-gris', deca=(1.2, 1), w=D)
    d.ligne((189, 112), (192, gy), w=T)
    d.ligne((154, 114), (151, gy), w=T)
    buste_a = [capsule((174, 100), (171, 75), 12.5, 15)]
    d.piece(buste_a, A, deca=(2, 1.5))
    d.piece([rect(147, 108, 46, 7, 3)], 'il-gris', deca=(1.2, 1), w=D)
    jambe = membre((172, 100), (146, 101), (142, 132), 9.5, 7, 4.6)
    d.piece(jambe, A, fusion=[(buste_a, (174, 100), 15)])
    soulier(d, (141, 133), -1, 11, A)
    tete(d, (166, 47), 18, A, incline=-12, regard=(-0.24, 0.08), yeux='traits', bouche='sourire', sourcils='doux')
    telephone(d, (184, 49), 18)
    bras(d, (180, 74), (198, 87), (190, 62), 5.6, A, corps=buste_a, main=9.6, angle=-104, pouce=-1, zone=11)
    bras(d, (163, 76), (160, 97), (140, 89), 5.6, A, corps=buste_a, main=10.5, angle=196, pouce=1, zone=11)
    # la voix qui passe de l'un à l'autre
    for r in (7, 13, 19):
        d.arc((74, 50), r, -36, 36, w=D)
    for r in (7, 13, 19):
        d.arc((110, 50), r, -30, 30, w=F)
    return d


IMAGES = {
    'grandir-quatre-ages': grandir,
    'iceberg-besoins': iceberg,
    'nuit-telephone': nuit,
    'arreter-nommer-reparer': arreter,
    'ecouter-cote-a-cote': ecouter,
    'adulte-refuge': refuge,
    'temoins-vers-la-cible': temoins,
    'vignette-comprendre': vignette_comprendre,
    'vignette-harcelement': vignette_harcelement,
    'vignette-aide': vignette_aide,
}


# Textes des figures : titre, description pour lecteur d'écran, note, source. Les notes reprennent la page.
# L'iceberg lit les siens dans data/schemas.json. Les vignettes sont décoratives : pas de texte.
# La légende visible sous chaque figure est la phrase de data/legendes.json suivie de la note.
SOURCE = 'Schéma construit pour ce site'
TEXTES = {
    'grandir-quatre-ages': (
        'Le même enfant à 7, 11, 13 et 16 ans',
        'Le même enfant debout, de plus en plus grand : à 7 ans avec un ballon, à 11 ans avec un cahier, à 13 ans avec un sac à dos et la tête un peu penchée, à 16 ans avec un téléphone.',
        'Chaque enfant suit la même grande séquence, mais à son rythme.', SOURCE),
    'nuit-telephone': (
        'La nuit, le téléphone se recharge hors de la chambre',
        'La nuit, un adolescent dort dans sa chambre, un réveil près du lit. De l’autre côté du mur, son téléphone se recharge sur une petite table.',
        'Un seul lieu de recharge, hors des chambres, pour tous les téléphones de la maison, adultes compris.', SOURCE),
    'arreter-nommer-reparer': (
        'Arrêter, nommer, réparer',
        'Un adulte accroupi à hauteur d’un enfant, en trois temps. Il retient le bras de l’enfant qui allait lancer un cube. Il dit « Tu es en colère ». L’enfant remet les cubes en tour et l’adulte l’aide.',
        'Pendant la colère, l’enfant ne peut pas entendre ; après, il le peut.', SOURCE),
    'ecouter-cote-a-cote': (
        'Écouter côte à côte',
        'Un adulte et un enfant sont assis côte à côte sur un banc. L’adulte est tourné vers l’enfant et se tait ; l’enfant parle.',
        'Beaucoup d’enfants se confient plus volontiers côte à côte qu’assis en face d’un adulte qui attend une réponse.', SOURCE),
    'adulte-refuge': (
        'Un adulte fiable, tout près',
        'Dehors il pleut. Un adulte assis par terre tend une main ouverte vers un enfant assis à côté de lui, les genoux serrés. Il ne le saisit pas ; l’enfant penche la tête vers lui.',
        'Un seul adulte fiable peut changer beaucoup.', SOURCE),
    'temoins-vers-la-cible': (
        'Les témoins vont vers l’enfant seul',
        'Dans la cour de l’école, un enfant se tient seul, tête basse. Deux camarades marchent vers lui et l’un le salue de la main. Plus loin, un troisième regarde sans rire.',
        'Un harcèlement s’affaiblit quand son public se retire ou bascule.', SOURCE),
}


def textes():
    s = json.loads((RACINE / 'data' / 'schemas.json').read_text(encoding='utf-8'))['iceberg-besoins']
    return dict(TEXTES, **{'iceberg-besoins': (s['title'], s['desc'], s['note'], s['source'])})


def main():
    for nom, fabrique in IMAGES.items():
        texte = fabrique().svg()
        (SORTIE / f'{nom}.svg').write_text(texte, encoding='utf-8')
        print(f'{nom} : {len(texte.encode()) / 1024:.1f} Ko')
    for nom, lignes in textes().items():
        (SORTIE / f'{nom}.txt').write_text('\n'.join(lignes) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
