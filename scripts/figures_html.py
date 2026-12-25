"""Fabrique le HTML des figures, appelé par build.py.

Deux familles :
  - les schémas faits de boîtes de texte (grid, columns, chain, flow, fork) et les barres (hbar, gbar) sont
    mis en page par CSS : vrai tableau, listes, cartes, qui se replient seuls ;
  - les autres dessins restent en SVG, en deux versions : large (640 de large) et téléphone (280 de large),
    avec un texte de 16 unités. La feuille de styles montre l'une ou l'autre selon la largeur du conteneur.
Aucun style en ligne : tout passe par des classes et par les attributs de géométrie du SVG.
"""
from __future__ import annotations

import html
import json
import re
import math
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCHEMAS = json.loads((ROOT / 'data' / 'schemas.json').read_text(encoding='utf-8'))
DONNEES = json.loads((ROOT / 'data' / 'figures.json').read_text(encoding='utf-8'))

TYPES_HTML = {'grid', 'columns', 'chain', 'flow', 'fork', 'hbar', 'gbar'}
AUTRE_AUTEUR = {'iceberg-besoins'}          # dessin fait à part : on garde le SVG fourni

# Un sens constant pour les couleurs : brique = ce qui nuit, vert = ce qui protège, bleu = neutre.
# Ces boîtes avaient une couleur qui ne disait pas cela.
TONS_CORRIGES = {
    ('fihavanana-deux-effets', 'Ce qui fait taire'): 'b',
    ('genre-deux-violences', 'Filles'): 'p',
    ('deux-profils-auteurs', 'Comprend mal les autres'): 'p',
    ('deux-profils-auteurs', 'Lit très bien les relations'): 'p',
}

# Chasses de Public Sans pour un corps de 1000, relevées dans le navigateur : {chasse: caractères}.
CHASSES = {
    400: {225: '.', 226: ':', 230: '·', 232: '’', 240: ';‘', 242: ',î', 243: ' \xa0', 248: "'i", 251: '!', 263: 'j|', 283: 'IÎÏ', 302: 'ï', 303: '([]l', 309: ')', 328: '{', 332: '}', 351: '/', 378: '-', 389: 'Jt', 391: 'r', 394: '*', 396: 'f', 407: '1', 411: '”', 419: '“', 426: '"', 455: '«', 463: '°', 479: '»', 481: 'z', 500: '↑↓', 505: 'v', 506: 's', 518: '_', 521: '?', 535: 'y', 540: '×', 544: 'cç', 546: '<>', 549: '≥≤', 553: 'aàâ', 555: '+=÷−–', 562: 'k', 565: 'x', 566: 'oôö', 567: 'eèéêë', 568: '~', 577: 'hn', 578: 'L', 581: 'uùûü', 594: 'FT', 596: '2pq', 597: 'bd', 600: '€', 601: '7', 603: '#', 607: 'Y', 612: '0', 621: 'EÈÉÊË', 623: '6g', 625: '9', 629: '4', 630: '3', 637: 'PZ', 641: '5', 648: '8', 659: '$', 670: 'S', 671: 'B', 673: 'V', 677: 'R', 682: 'K', 688: 'X', 689: 'CÇ', 694: 'D', 701: 'UÙÛÜ', 709: '&', 710: 'AÀÂ', 733: 'G', 734: 'OÔ', 748: 'Q', 754: 'N', 766: 'H', 768: '…', 780: 'w', 831: '@', 865: 'm', 886: 'M', 904: '%', 948: 'œ', 954: 'W', 1000: '→←', 1118: 'Œ'},
    700: {226: ' \xa0', 259: '·', 261: "'", 262: '’', 263: '‘', 265: 'î', 267: 'i', 269: '|', 270: '.:', 277: ',', 279: ';', 282: '!', 289: 'j', 308: 'IÎÏ', 329: 'l', 333: '(', 337: ')[]', 381: '/', 384: '}ï', 385: '{', 393: '-', 397: 'f', 402: 'J', 412: 'r', 417: 't', 428: '1', 473: '*', 474: '°', 478: '”', 480: '"“', 497: 'z', 500: '«↑↓', 511: '»', 521: 'v', 527: 's', 535: '?', 547: 'cç', 549: '≥≤', 553: '_', 563: 'y', 567: 'aàâ', 576: 'oôö', 577: 'e×èéêë', 578: '<>L', 580: 'k', 588: 'x', 589: '+=÷−', 593: 'hn–', 595: 'uùûü', 607: 'pq', 609: 'bd', 612: '~', 614: 'F', 616: '#T', 626: '7', 629: 'g', 635: '2EÈÉÊË', 645: '0', 652: '€', 653: 'P', 656: '4', 659: '9', 661: '6', 665: '3', 668: 'Y', 670: 'Z', 671: '8', 675: '5', 681: '$', 685: 'B', 692: 'S', 696: 'R', 704: 'V', 717: 'KX', 718: 'CÇ', 720: 'D', 724: 'UÙÛÜ', 727: 'AÀÂ', 759: 'G', 761: 'OÔ', 770: 'H', 773: 'Q', 782: 'N', 784: '&', 789: 'w', 828: '@', 895: '…', 896: 'm', 918: 'M', 934: 'œ', 939: '%', 969: 'W', 1000: '→←', 1127: 'Œ'},
}


def esc(s):
    return html.escape(str(s), quote=True)


def fmt(v, nd=1):
    s = f'{v:.{nd}f}'.replace('.', ',')
    return s.rstrip('0').rstrip(',') if ',' in s else s


# ====================================================================== mise en page HTML
def ton(name, titre, t):
    return 't-' + (TONS_CORRIGES.get((name, titre), t) or 'n')


def phrase(l):
    """« Intitulé : détail » : l'intitulé court est mis en évidence, le texte reste le même."""
    tete, sep, reste = str(l).partition(' : ')
    if sep and len(tete) <= 34 and not tete.startswith('«') and reste.strip():
        return f'<b>{esc(tete)}</b> : {esc(reste)}'
    return esc(l)


def liste(lines, cls='fh-l'):
    if not lines:
        return ''
    out = []
    for l in lines:
        s = str(l)
        if s.startswith('→'):
            out.append(f'<li class="fh-concl">{esc(s)}</li>')
        elif s.startswith(('+ ', '− ')):
            out.append(f'<li class="fh-signe"><span class="fh-s">{s[0]}</span> {esc(s[2:])}</li>')
        elif len(s) > 2 and s[0].isdigit() and s[1:3] in ('. ', ' '):
            out.append(f'<li class="fh-num-l">{esc(s)}</li>')
        else:
            out.append(f'<li>{phrase(s)}</li>')
    return f'<ul class="{cls}" role="list">{"".join(out)}</ul>'


def carte(name, b, extra='', balise='div', avant=''):
    titre = b.get('title', '')
    corps = (f'<p class="fh-t">{esc(titre)}</p>' if titre else '') + liste(b.get('lines') or b.get('items'))
    return f'<{balise} class="fh-card {ton(name, titre, b.get("tone"))} {extra}">{avant}{corps}</{balise}>'


def motif_pyramide(etages):
    lignes = ''.join(f'<li class="fh-e{i + 1}">{esc(e)}</li>' for i, e in enumerate(etages))
    return (f'<div class="fh-pyramide"><ul role="list" aria-label="Pyramide barrée">{lignes}</ul>'
            '<svg class="fh-barre" viewBox="0 0 10 10" preserveAspectRatio="none" aria-hidden="true">'
            '<line x1="0" y1="10" x2="10" y2="0"/></svg></div>')


def motif_cercle(parts, centre):
    """Anneau en parts égales, numérotées. Les noms des parts sont dans la liste en dessous."""
    n = max(1, len(parts))
    out = []
    cx = cy = 100
    for i in range(n):
        a0 = -math.pi / 2 + 2 * math.pi * i / n + 0.03
        a1 = -math.pi / 2 + 2 * math.pi * (i + 1) / n - 0.03
        p = lambda r, a: f'{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}'
        out.append(f'<path class="part" d="M{p(62, a0)} L{p(98, a0)} A98,98 0 0 1 {p(98, a1)} L{p(62, a1)} A62,62 0 0 0 {p(62, a0)} Z"/>')
        am = (a0 + a1) / 2
        out.append(f'<text class="t-b on-fill" x="{cx + 80 * math.cos(am):.1f}" y="{cy + 80 * math.sin(am) + 6:.1f}" text-anchor="middle">{i + 1}</text>')
    mots = [m.strip() for m in centre.split('·')]
    for i, m in enumerate(mots):
        y = cy - (len(mots) - 1) * 10 + i * 20 + 6
        out.append(f'<text x="{cx}" y="{y:.1f}" text-anchor="middle">{esc(m)}{" ·" if i < len(mots) - 1 else ""}</text>')
    return f'<svg class="fh-cercle" viewBox="0 0 200 200" aria-hidden="true">{"".join(out)}</svg>'


def h_columns(name, s):
    cols = s['columns']
    items = []
    for c in cols:
        m = c.get('motif')
        avant = ''
        if m == 'pyramide-barree':
            avant = motif_pyramide(c.get('motif_labels') or [])
        elif m == 'cercle-egal':
            avant = motif_cercle(c.get('motif_labels') or [], c.get('motif_centre', ''))
        items.append(carte(name, c, balise='li', avant=avant))
    fleches = ' fh-suite' if s.get('arrows') else ''
    return f'<ul class="fh fh-cols c{len(cols)}{fleches}" role="list">{"".join(items)}</ul>'


def h_chain(name, s):
    steps = s['steps']
    out = f'<ol class="fh fh-chain n{len(steps)}" role="list">' + ''.join(carte(name, st, balise='li') for st in steps) + '</ol>'
    fb = s.get('feedback')
    if fb:
        lab = f'<p class="fh-retour-l">{esc(fb["label"])}</p>' if fb.get('label') else ''
        out = f'<div class="fh">{out}<div class="fh-retour n{len(steps)} vers{fb.get("to", len(steps) - 2) + 1}">{carte(name, fb)}{lab}</div></div>'
    return out


def h_flow(name, s):
    out = []
    for i, st in enumerate(s['steps']):
        br = st.get('branches')
        branches = ''
        if br:
            cartes = ''.join(carte(name, dict(b, tone=b.get('tone', 's' if j == 0 else 'b')), balise='li') for j, b in enumerate(br))
            branches = f'<ul class="fh-br b{len(br)}" role="list">{cartes}</ul>'
        t = st.get('title', '')
        corps = f'<p class="fh-t">{esc(t)}</p>' + liste(st.get('lines'))
        out.append(f'<li class="fh-step"><span class="fh-num" aria-hidden="true">{i + 1}</span>'
                   f'<div class="fh-card {ton(name, t, st.get("tone", "p"))}">{corps}</div>{branches}</li>')
    return f'<ol class="fh fh-flow" role="list">{"".join(out)}</ol>'


def h_fork(name, s):
    common = s.get('common')
    haut = carte(name, dict(common, tone=common.get('tone', 's')), 'fh-commun') if common else ''
    racine = carte(name, dict(s['root'], tone=s['root'].get('tone', 'p')), 'fh-racine')
    branches = ''.join(carte(name, b, balise='li') for b in s['branches'])
    return f'<div class="fh fh-fork">{haut}<div class="fh-arbre">{racine}<ul class="fh-branches" role="list">{branches}</ul></div></div>'


def h_grid(name, s):
    cols, rows, aside = s['cols'], s['rows'], s.get('aside')
    tete = ''.join(f'<th scope="col" role="columnheader">{esc(c)}</th>' for c in cols)
    corps = []
    for r in rows:
        cells = []
        for j, c in enumerate(r['cells']):
            txt = c.get('text', '') if isinstance(c, dict) else c
            t = c.get('tone', '') if isinstance(c, dict) else ''
            cells.append(f'<td role="cell" class="t-{t or "n"}"><span class="fh-col" aria-hidden="true">{esc(cols[j])}</span>{esc(txt)}</td>')
        corps.append(f'<tr role="row"><th scope="row" role="rowheader">{esc(r["label"])}</th>{"".join(cells)}</tr>')
    large = ' fh-large' if len(cols) >= 4 else ''
    table = (f'<table class="fh-grid g{len(cols)}{large}" role="table" aria-label="{esc(s["title"])}"><thead role="rowgroup"><tr role="row"><td role="cell"></td>{tete}</tr></thead>'
             f'<tbody role="rowgroup">{"".join(corps)}</tbody></table>')
    if aside:
        a = carte(name, aside, 'fh-aside')
        return f'<div class="fh fh-avec-aside">{table}{a}</div>'
    return f'<div class="fh">{table}</div>'


def barre(cls, pct, extra=''):
    """Barre : droite à la base, arrondie au bout. La largeur est un attribut de géométrie, pas un style."""
    return (f'<svg class="fh-bar" aria-hidden="true"><rect class="{cls}" y="2" width="{pct:.2f}%" height="18" rx="4"/>'
            f'<rect class="{cls}" y="2" width="{min(pct, 1.2):.2f}%" height="18"/>{extra}<line class="fh-base" x1="0.5" y1="0" x2="0.5" y2="100%"/></svg>')


def h_hbar(name, d):
    items = d['items']
    vmax = d.get('max', max(i.get('hi', i['value']) for i in items) * 1.15)
    unit = d.get('unit', '')
    ref = d.get('refline')
    haut = ''
    if ref:
        haut = ('<p class="fh-ref"><svg class="fh-ref-s" aria-hidden="true"><line class="ref" x1="50%" y1="0" x2="50%" y2="100%"/></svg>'
                f'{esc(ref["label"])}</p>')
    lis = []
    for it in items:
        extra = ''
        if 'lo' in it:
            a, b = 100 * it['lo'] / vmax, 100 * it['hi'] / vmax
            extra += (f'<line class="fh-ic" x1="{a:.2f}%" y1="11" x2="{b:.2f}%" y2="11"/><line class="fh-ic" x1="{a:.2f}%" y1="5" x2="{a:.2f}%" y2="17"/>'
                      f'<line class="fh-ic" x1="{b:.2f}%" y1="5" x2="{b:.2f}%" y2="17"/>')
        if ref:
            x = 100 * ref['value'] / vmax
            extra += f'<line class="ref" x1="{x:.2f}%" y1="0" x2="{x:.2f}%" y2="100%"/>'
        etendue = f'<span class="fh-rng">{esc(it["range_label"])}</span>' if it.get('range_label') else ''
        lis.append(f'<li><span class="fh-lab">{esc(it["label"])}</span><span class="fh-plot">{barre("f1", 100 * it["value"] / vmax, extra)}</span>'
                   f'<span class="fh-val">{fmt(it["value"])} {esc(unit)}</span>{etendue}</li>')
    return f'<div class="fh fh-bars">{haut}<ul role="list">{"".join(lis)}</ul></div>'


def h_gbar(name, d):
    series = d['series']
    vmax = d.get('max', max(v for i in d['items'] for v in i['values']) * 1.15)
    unit = d.get('unit', '')
    lis = []
    for it in d['items']:
        rangs = ''.join(f'<li><span class="fh-serie">{esc(series[k])}</span><span class="fh-plot">{barre(f"f{k + 1}", 100 * v / vmax)}</span>'
                        f'<span class="fh-val">{fmt(v)} {esc(unit)}</span></li>' for k, v in enumerate(it['values']))
        lis.append(f'<li><span class="fh-lab">{esc(it["label"])}</span><ul role="list">{rangs}</ul></li>')
    return f'<div class="fh fh-bars fh-groupes"><ul role="list">{"".join(lis)}</ul></div>'


# ====================================================================== dessins SVG
def largeur(s, gras=False, corps=16):
    table = CHASSES[700 if gras else 400]
    total = 0
    for ch in str(s):
        for w, chars in table.items():
            if ch in chars:
                total += w
                break
        else:
            total += 640
    return total * corps / 1000


def couper(s, maxw, gras=False):
    lignes, cur = [], ''
    for mot in str(s).split(' '):
        essai = (cur + ' ' + mot).strip()
        if cur and largeur(essai, gras) > maxw:
            # une ponctuation double ne commence pas une ligne
            if mot in (':', ';', '?', '!', '»', '%', '·'):
                tete = cur.rsplit(' ', 1)
                if len(tete) == 2:
                    lignes.append(tete[0])
                    cur = tete[1] + ' ' + mot
                    continue
            lignes.append(cur)
            cur = mot
        else:
            cur = essai
    if cur:
        lignes.append(cur)
    return lignes


LH = 20          # interligne des textes de 16


class Dessin:
    def __init__(self, ident, w):
        self.ident, self.w, self.o = ident, w, []

    def add(self, s):
        self.o.append(s)

    def txt(self, x, y, s, cls='', anchor='start'):
        a = f' text-anchor="{anchor}"' if anchor != 'start' else ''
        c = f' class="{cls}"' if cls else ''
        self.o.append(f'<text{c} x="{x:.1f}" y="{y:.1f}"{a}>{esc(s)}</text>')

    def bloc(self, x, y, s, maxw, cls='', anchor='start'):
        """Pose un texte coupé à la largeur donnée ; y est la ligne de base de la première ligne. Rend le nombre de lignes."""
        lignes = couper(s, maxw, 't-b' in cls)
        for i, l in enumerate(lignes):
            self.txt(x, y + i * LH, l, cls, anchor)
        return len(lignes)

    def ligne(self, x1, y1, x2, y2, cls='line-soft'):
        self.add(f'<line class="{cls}" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}"/>')

    def fleche(self, x1, y1, x2, y2):
        a = math.atan2(y2 - y1, x2 - x1)
        p = lambda d: f'{x2 + 8 * math.cos(a + d):.1f},{y2 + 8 * math.sin(a + d):.1f}'
        self.add(f'<path class="arrow" d="M{x1:.1f},{y1:.1f} L{x2:.1f},{y2:.1f} M{p(2.6)} L{x2:.1f},{y2:.1f} L{p(-2.6)}"/>')

    def rect(self, x, y, w, h, cls='box', rx=10):
        self.add(f'<rect class="{cls}" x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}"/>')

    def rond(self, x, y, r, cls):
        self.add(f'<circle class="{cls}" cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>')

    def pastille(self, x, y, s):
        self.rond(x, y, 11, 'halo')
        self.txt(x, y + 5.5, s, 't-b', 'middle')

    def fin(self, h, titre, desc, variante):
        n = f'fg-{self.ident}-{variante}'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {math.ceil(h)}" class="fg fg-{variante}" role="img" '
                f'aria-labelledby="{n}-t {n}-d" font-family="Public Sans, Segoe UI, system-ui, sans-serif" font-size="16">'
                f'<title id="{n}-t">{esc(titre)}</title><desc id="{n}-d">{esc(desc)}</desc>{"".join(self.o)}</svg>')


BOITE = {'p': 'box-p', 'a': 'box-a', 's': 'box-s', 'b': 'box-b'}


def boite(t):
    return BOITE.get(t, 'box')


# ---------------------------------------------------------------- frises
def croise(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def placer(d, items, sous_axe, maxw):
    """Étiquettes d'une piste sans aucun recouvrement, et sans qu'un trait de rappel traverse une étiquette.
    items : [(x, texte)] ; sous_axe : l'axe est au-dessus des étiquettes (jalons) ou en dessous (pistes).
    On essaie les places les plus proches de l'axe d'abord et on revient en arrière si une étiquette ne
    trouve plus la sienne. Les hauteurs sont comptées depuis l'axe des jalons, ou depuis le haut de la piste
    (rangs retournés). Rend [(x, lignes, ancre, rect)] dans l'ordre reçu."""
    PAS = 8

    def candidats(x, texte, largeurs):
        vus = set()
        for mw in largeurs:
            lignes = couper(texte, mw)
            lw = max(largeur(l) for l in lignes) * 1.03
            for ancre, xa in (('start', x - 4), ('end', x + 4 - lw), ('middle', x - lw / 2)):
                if xa < 3 or xa + lw > d.w - 3 or (ancre, len(lignes)) in vus:
                    continue
                vus.add((ancre, len(lignes)))
                yield lignes, ancre, xa, lw, len(lignes) * LH + 2

    def libre(x, rect, poses):
        for px, r in poses:
            if croise(rect, r):
                return False
            # le trait d'une étiquette plus loin de l'axe ne traverse pas une étiquette plus proche
            if rect[1] < r[1] and rect[0] <= px <= rect[2]:
                return False
            if r[1] < rect[1] and r[0] <= x <= r[2]:
                return False
        return True

    def essayer(largeurs, sens):
        ordre = sorted(range(len(items)), key=lambda i: sens * items[i][0])
        choix = {}
        budget = [4000]

        def pose(k, poses):
            if k == len(ordre):
                return True
            i = ordre[k]
            x, texte = items[i]
            options = []
            for lignes, ancre, xa, lw, h in candidats(x, texte, largeurs):
                trouvees = 0
                for n in range(0, 60):
                    rect = (xa - 5, n * PAS, xa + lw + 5, n * PAS + h)
                    if libre(x, rect, poses):
                        options.append((rect[3], len(lignes), lignes, ancre, rect))
                        trouvees += 1
                        if trouvees == 4:
                            break
            for _, _, lignes, ancre, rect in sorted(options, key=lambda o: (o[0], o[1])):
                budget[0] -= 1
                if budget[0] < 0:
                    return False
                choix[i] = (x, lignes, ancre, rect)
                if pose(k + 1, poses + [(x, rect)]):
                    return True
            return False

        return [choix[i] for i in range(len(items))] if pose(0, []) else None

    res = None
    for largeurs in ((maxw,), (maxw, 130), (maxw, 130, 96), (240, maxw, 130, 96, 70)):
        for sens in (-1, 1):
            res = res or essayer(largeurs, sens)
        if res:
            break
    if res is None:
        raise ValueError(f'{d.ident} : étiquettes impossibles à placer')
    if not sous_axe:                       # l'axe est en bas : on retourne les hauteurs
        haut = max(r[3] for _, _, _, r in res)
        res = [(x, l, a, (r[0], haut - r[3], r[2], haut - r[1])) for x, l, a, r in res]
    return res


def liste_datee(s):
    """Des couloirs d'un seul fait, sous une zone qui couvre tout l'axe : une seule liste dans l'ordre des dates."""
    lanes, ax = s.get('lanes') or [], s['axis']
    return (len(lanes) > 1 and all(len(l.get('events', [])) <= 1 for l in lanes)
            and any(z['from'] <= ax['start'] and z['to'] >= ax['end'] for z in s.get('zones') or []))


def en_annees(ax):
    return ax['start'] >= 1000


def datee(texte, at):
    """L'année du fait devant son intitulé, sauf s'il donne déjà sa date ou sa période."""
    if texte.startswith(str(at)) or re.search(r'\((?:années )?\d{4}(?:-\d{4})?\)', texte):
        return texte
    return f'{at} · {texte}'


def t_large(name, s, ident):
    if liste_datee(s):
        return t_etroit(name, s, ident, 640, 'l')
    d = Dessin(ident, 640)
    ax = s['axis']
    x0, x1 = 16, 624
    xo = lambda v: x0 + (x1 - x0) * (v - ax['start']) / (ax['end'] - ax['start'])
    zones = s.get('zones') or []
    y = 8
    zh = 0
    if zones:
        zl = [couper(z['label'], xo(z['to']) - xo(z['from']) - 6, True) for z in zones]
        zh = max(map(len, zl)) * LH + 10
    fond = len(d.o)
    yy = y + zh
    lanes = s.get('lanes') or []
    for k, ln in enumerate(lanes):
        yy += 8 if k else 0
        n = d.bloc(x0 + 4, yy + 16, ln['title'], 600, 't-b')
        yy += n * LH + 8
        ev = sorted(ln.get('events', []), key=lambda e: e['at'])
        poses = placer(d, [(xo(e['at']), datee(e['label'], e['at']) if en_annees(ax) else e['label']) for e in ev], False, 176)
        hmax = max(r[3] for _, _, _, r in poses)
        base = yy + hmax + 12
        d.ligne(x0, base, x1, base)
        for x, lignes, ancre, r in poses:
            d.ligne(x, yy + r[3], x, base, 'line-soft')
            d.rond(x, base, 4, 'dot-ink')
            for i, l in enumerate(lignes):
                tx = x - 4 if ancre == 'start' else x + 4 if ancre == 'end' else x
                d.txt(tx, yy + r[1] + 15 + i * LH, l, '', ancre)
        yy = base + 8
    bas_pistes = yy
    if zones:
        rects = []
        for i, z in enumerate(zones):
            zx, zw = xo(z['from']), xo(z['to']) - xo(z['from'])
            k = min(i + 1, 4)
            rects.append(f'<rect class="fa{k}s band" x="{zx:.1f}" y="{y}" width="{zw:.1f}" height="{bas_pistes - y:.1f}" rx="6"/>')
            for j, l in enumerate(zl[i]):
                rects.append(f'<text class="t-b ta{k}" x="{zx + zw / 2:.1f}" y="{y + 18 + j * LH}" text-anchor="middle">{esc(l)}</text>')
        d.o[fond:fond] = rects
    yy += 4
    d.ligne(x0, yy, x1, yy, 'line')
    fin_rang = [-99, -99, -99]
    haut_rang = 0
    for t in ax['ticks']:
        x = xo(t)
        lib = ax.get('format', '{}').format(t)
        w = largeur(lib)
        xa = min(max(x - w / 2, 2), 638 - w)
        r = next((i for i in range(3) if xa > fin_rang[i] + 6), 2)
        fin_rang[r] = xa + w
        haut_rang = max(haut_rang, r)
        d.ligne(x, yy - 4, x, yy + 4 + r * LH, 'line-soft')
        d.txt(xa, yy + 22 + r * LH, lib, 't-muted')
    yy += 30 + haut_rang * LH
    ms = sorted(s.get('milestones') or [], key=lambda m: m['at'])
    if ms:
        poses = placer(d, [(xo(m['at']), datee(m['label'], m['at']) if en_annees(ax) else m['label']) for m in ms], True, 190)
        axe = yy + 4
        d.ligne(x0, axe, x1, axe, 'line-soft')
        for (x, lignes, ancre, r), m in zip(poses, ms):
            d.ligne(x, axe, x, axe + 14 + r[1], 'line-soft')
            d.rond(x, axe, 5, {'p': 'f1', 'a': 'f2', 'b': 'f5', 's': 'f4'}.get(m.get('tone'), 'dot-ink'))
            for i, l in enumerate(lignes):
                tx = x - 4 if ancre == 'start' else x + 4 if ancre == 'end' else x
                d.txt(tx, axe + 30 + r[1] + i * LH, l, '', ancre)
        yy = axe + 16 + max(r[3] for _, _, _, r in poses)
    return d.fin(yy + 4, s['title'], s['desc'], 'l')


def t_etroit(name, s, ident, w=280, suf='e'):
    """La frise à la verticale : les faits dans l'ordre, avec leur année, leur âge ou leur tranche d'âge."""
    d = Dessin(ident, w)
    ax = s['axis']
    zones = s.get('zones') or []
    fmt_t = lambda t: ax.get('format', '{}').format(t)
    entiere = [z for z in zones if z['from'] <= ax['start'] and z['to'] >= ax['end']]
    zones = [z for z in zones if z not in entiere]
    y = 4
    for z in entiere:
        n = len(couper(z['label'], w - 32, True))
        d.rect(1, y, w - 2, n * LH + 14, 'fa1s', 8)
        d.bloc(w / 2, y + 21, z['label'], w - 32, 't-b ta1', 'middle')
        y += n * LH + 24

    def repere(at):
        """La tranche d'âge qui contient le fait, sinon son âge ; entre deux repères de l'axe si l'âge n'est pas entier."""
        for i, z in enumerate(zones):
            if z['from'] <= at < z['to'] or (i == len(zones) - 1 and at == z['to']):
                return ('z', i, z['label'])
        if at == int(at):
            n = int(at)
            age = f'{n} an' if n == 1 else f'{n} ans'
            return ('t', n, f'vers {age}' if 'ans' in ax.get('format', '') else age)
        avant = max(t for t in ax['ticks'] if t < at)
        apres = min(t for t in ax['ticks'] if t > at)
        return ('t', (avant, apres), f'entre {avant} et {fmt_t(apres)}')

    def fil(events, y):
        dernier, haut = None, None
        for at, texte, classe, titre in events:
            if en_annees(ax):          # en années, chaque fait porte la sienne : pas de repère
                r = None
                if titre:
                    titre = datee(titre, at)
                else:
                    texte = datee(texte, at)
            else:
                r = repere(at)
            if r != dernier:
                if r[0] == 'z':
                    k = min(r[1] + 1, 4)
                    d.rect(1, y, w - 2, 26, f'fa{k}s', 6)
                    d.txt(10, y + 18, r[2], f't-b ta{k}')
                else:
                    d.ligne(4, y + 13, 20, y + 13, 'line')
                    d.txt(26, y + 18, r[2], 't-muted')
                y += 32
                dernier = r
            y0 = y
            if titre:
                n = d.bloc(28, y + 15, titre, w - 32, 't-b')
                y += n * LH
            n = d.bloc(28, y + 15, texte, w - 32)
            y += n * LH + 8
            d.rond(12, y0 + 10, 5, classe)
        return y

    lanes = s.get('lanes') or []
    fusion = liste_datee(s)
    if fusion:
        tous = sorted(((e['at'], e['label'], 'dot-ink', l['title']) for l in lanes for e in l.get('events', [])), key=lambda e: e[0])
        y = fil(tous, y)
    else:
        for ln in lanes:
            y += 6
            n = d.bloc(2, y + 16, ln['title'], w - 6, 't-b')
            y += n * LH + 8
            y = fil(sorted(((e['at'], e['label'], 'dot-ink', '') for e in ln.get('events', [])), key=lambda e: e[0]), y)
    ms = sorted(s.get('milestones') or [], key=lambda m: m['at'])
    if ms:
        if lanes:
            d.ligne(0, y + 4, w, y + 4)
            y += 14
        y = fil([(m['at'], m['label'], {'p': 'f1', 'a': 'f2', 'b': 'f5', 's': 'f4'}.get(m.get('tone'), 'dot-ink'), '') for m in ms], y)
    return d.fin(y + 4, s['title'], s['desc'], suf)


# ---------------------------------------------------------------- courbes
TIRETS = ['', ' stroke-dasharray="9 5"', ' stroke-dasharray="2 6"']


def lisse(pts):
    out = f'M{pts[0][0]:.1f},{pts[0][1]:.1f}'
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        cx = (ax + bx) / 2
        out += f' C{cx:.1f},{ay:.1f} {cx:.1f},{by:.1f} {bx:.1f},{by:.1f}'
    return out


def courbes(name, s, ident, etroit):
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    ax = s['x']
    x0, x1 = (8, 268) if etroit else (16, 396)
    y = 4
    if s.get('y_label'):
        y += d.bloc(x0, y + 16, s['y_label'], w - 2 * x0, 't-muted') * LH + 4
    bandes = s.get('bands', [])
    hb = 0
    xo = lambda v: x0 + (x1 - x0) * (v - ax['start']) / (ax['end'] - ax['start'])
    for b in bandes:
        lw = max(xo(b['to']) - xo(b['from']), 130)
        cx = min(max((xo(b['from']) + xo(b['to'])) / 2, x0 + lw / 2), x1 - lw / 2)
        hb = max(hb, d.bloc(cx, y + 17, b['label'], lw, 't-muted', 'middle') * LH + 6)
    y_haut = y + hb
    y_bas = y_haut + (190 if etroit else 230)
    yo = lambda v: y_bas - (y_bas - y_haut) * v / 100
    for b in bandes:
        d.add(f'<rect class="f2 area" x="{xo(b["from"]):.1f}" y="{y_haut}" width="{xo(b["to"]) - xo(b["from"]):.1f}" height="{y_bas - y_haut}"/>')
    d.ligne(x0, y_bas, x1, y_bas, 'line')
    d.ligne(x0, y_haut, x0, y_bas, 'line')
    fin_rang = [-99, -99]
    rang_max = 0
    for t in ax['ticks']:
        x = xo(t)
        lw = largeur(str(t))
        xa = min(max(x - lw / 2, 1), w - 1 - lw)
        r = 0 if xa > fin_rang[0] + 5 else 1
        rang_max = max(rang_max, r)
        fin_rang[r] = xa + lw
        d.ligne(x, y_bas, x, y_bas + 5 + r * LH, 'line-soft')
        d.txt(xa, y_bas + 22 + r * LH, t, 't-muted')
    bas = y_bas + 26 + rang_max * LH
    bas += d.bloc(w / 2 if etroit else (x0 + x1) / 2, bas + 18, ax.get('label', ''), w - 8 if etroit else x1 - x0, 't-muted', 'middle') * LH + 8
    fins = []
    for i, se in enumerate(s['series']):
        pts = [(xo(px), yo(py)) for px, py in se['points']]
        d.add(f'<path class="curve s{i + 1}" d="{lisse(pts)}"{TIRETS[i % 3]}/>')
        fins.append((pts[-1][1], pts[-1][0], se['label'], i))
    if etroit:
        y = bas + 8
        for i, se in enumerate(s['series']):
            d.add(f'<path class="curve s{i + 1}" d="M2,{y + 10} L30,{y + 10}"{TIRETS[i % 3]}/>')
            y += d.bloc(38, y + 15, se['label'], 238) * LH + 8
        return d.fin(y, s['title'], s['desc'], 'e')
    bas_lab = y_haut
    for fy, fx, label, i in sorted(fins):
        lignes = couper(label, 204)
        ly = max(fy - len(lignes) * LH / 2 + 15, bas_lab + 15)
        d.add(f'<path class="curve s{i + 1}" d="M{fx:.1f},{fy:.1f} L{fx + 8:.1f},{ly - 5:.1f} L{x1 + 22},{ly - 5:.1f}"{TIRETS[i % 3]}/>')
        for j, l in enumerate(lignes):
            d.txt(x1 + 28, ly + j * LH, l)
        bas_lab = ly - 15 + len(lignes) * LH + 8
    return d.fin(max(bas, bas_lab) + 4, s['title'], s['desc'], 'l')


# ---------------------------------------------------------------- anneaux
def anneaux(name, s, ident, etroit):
    rings = s['rings']
    n = len(rings)
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    rmax = 134 if etroit else 150
    cx = 140 if etroit else 154
    pas = rmax / n
    cy = rmax + 4
    for i in range(n - 1, -1, -1):
        d.rond(cx, cy, pas * (i + 1), boite(rings[i].get('tone')))
    for i in range(n):
        d.pastille(cx, cy - pas * (i + 0.5) if i else cy, i + 1)
    lx, y = (2, 2 * rmax + 20) if etroit else (322, 4)
    for i, rg in enumerate(rings):
        d.rond(lx + 11, y + 12, 11, boite(rg.get('tone')))
        d.txt(lx + 11, y + 17.5, i + 1, 't-b', 'middle')
        y += d.bloc(lx + 30, y + 17, rg['title'], w - lx - 34, 't-b') * LH + 2
        for it in rg.get('items', []):
            y += d.bloc(lx + 30, y + 17, it, w - lx - 34) * LH + 2
        y += 12
    return d.fin(max(y, 2 * rmax + 8), s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- ensembles qui se recoupent
def disque(d, x, y, r, k):
    d.add(f'<circle class="f{k} area" cx="{x}" cy="{y}" r="{r}"/><circle class="s{k}" fill="none" stroke-width="1" cx="{x}" cy="{y}" r="{r}"/>')


def venn2(name, s, ident, etroit):
    sets = s['sets']
    teinte = lambda i: {'p': 1, 'a': 2, 's': 4, 'b': 5}.get(sets[i].get('tone'), i + 1)
    w = 280 if etroit else 640
    d = Dessin(ident, w)

    def tete(i, cx, y, lw):
        d.pastille(cx, y + 11, i + 1)
        y += 28
        y += d.bloc(cx, y + 15, sets[i]['label'], lw, 't-b', 'middle') * LH
        if sets[i].get('note'):
            y += d.bloc(cx, y + 17, sets[i]['note'], lw, '', 'middle') * LH + 2
        return y

    if etroit:
        y = tete(0, 140, 2, 270) + 8
        r = 104
        c1, c2 = y + r, y + r + 140
        disque(d, 140, c1, r, teinte(0))
        disque(d, 140, c2, r, teinte(1))
        d.pastille(140, c1 - 44, 1)
        d.pastille(140, c2 + 44, 2)
        if s.get('center'):
            lignes = couper(s['center'], 136, True)
            for j, l in enumerate(lignes):
                d.txt(140, (c1 + c2) / 2 + 6 - (len(lignes) - 1) * LH / 2 + j * LH, l, 't-b', 'middle')
        y = tete(1, 140, c2 + r + 10, 270) + 8
    else:
        bas = max(tete(0, 164, 2, 292), tete(1, 476, 2, 292)) + 10
        r = 130
        cy = bas + r
        disque(d, 240, cy, r, teinte(0))
        disque(d, 400, cy, r, teinte(1))
        d.pastille(180, cy, 1)
        d.pastille(460, cy, 2)
        if s.get('center'):
            lignes = couper(s['center'], 88, True)
            for j, l in enumerate(lignes):
                d.txt(320, cy + 6 - (len(lignes) - 1) * LH / 2 + j * LH, l, 't-b', 'middle')
        y = cy + r + 12
    for p in s.get('pairs', []):
        d.ligne(w / 2 - 20, y, w / 2 + 20, y)
        y += 8
        y += d.bloc(w / 2, y + 17, p['label'], 268 if etroit else 560, '', 'middle') * LH + 8
    return d.fin(y + 4, s['title'], s['desc'], 'e' if etroit else 'l')


def venn3(name, s, ident, etroit):
    sets = s['sets']
    teinte = lambda i: {'p': 1, 'a': 2, 's': 4, 'b': 5}.get(sets[i].get('tone'), i + 1)
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    r, sep = (84, 88) if etroit else (110, 116)
    cx = 140 if etroit else 172
    centres = [(cx - sep / 2, r + 4), (cx + sep / 2, r + 4), (cx, r + 4 + sep * 0.87)]
    for i, (x, y) in enumerate(centres):
        disque(d, x, y, r, teinte(i))
    mx = cx
    my = r + 4 + sep * 0.29
    for i, (x, y) in enumerate(centres):
        d.pastille(x + (x - mx) * 0.55, y + (y - my) * 0.55, i + 1)

    def losange(x, y):
        d.add(f'<path class="dot-ink" d="M{x},{y - 9} L{x + 9},{y} L{x},{y + 9} L{x - 9},{y} z"/>')
    losange(mx, my)
    bas = centres[2][1] + r + 4
    lx, y = (2, bas + 16) if etroit else (336, 24)
    tw = w - lx - 34
    for i, st in enumerate(sets):
        d.pastille(lx + 12, y + 11, i + 1)
        y += d.bloc(lx + 30, y + 17, st['label'], tw, 't-b') * LH + 2
        if st.get('note'):
            y += d.bloc(lx + 30, y + 17, st['note'], tw) * LH + 2
        y += 12
    if s.get('center'):
        losange(lx + 12, y + 11)
        y += d.bloc(lx + 30, y + 17, s['center'], tw, 't-b') * LH + 4
    return d.fin(max(y, bas) + 4, s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- cycles : quatre temps aux quatre coins
def cycle(name, s, ident, etroit):
    cycles = s['cycles'] if 'cycles' in s else [s]
    deux = len(cycles) > 1
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    if etroit:
        bw, ex, colonnes = 120, 34, [1]
    elif deux:
        bw, ex, colonnes = 132, 32, [1, 321]
    else:
        bw, ex, colonnes = 200, 56, [92]
    large_cycle = 2 * bw + ex + (32 if not deux and not etroit else 0)
    if not deux and not etroit:
        colonnes = [(640 - (2 * bw + ex)) / 2]
    y = 4
    bas = 4
    for ci, c in enumerate(cycles):
        x = colonnes[ci % len(colonnes)]
        if len(colonnes) > 1:
            y = 4
        if etroit and ci:
            y = bas + 20
        milieu = x + (2 * bw + ex) / 2
        if c.get('title'):
            y += d.bloc(milieu, y + 16, c['title'], 2 * bw + ex, 't-b', 'middle') * LH + 8
        lignes = [couper(st, bw - 14) for st in c['steps']]
        h_haut = max(len(lignes[0]), len(lignes[1])) * LH + 18
        h_bas = max(len(lignes[2]), len(lignes[3])) * LH + 18
        ey = 36
        pos = [(x, y, h_haut), (x + bw + ex, y, h_haut), (x + bw + ex, y + h_haut + ey, h_bas), (x, y + h_haut + ey, h_bas)]
        for (bx, by, bh), ls in zip(pos, lignes):
            d.rect(bx, by, bw, bh, boite(c.get('tone')))
            for j, l in enumerate(ls):
                d.txt(bx + bw / 2, by + bh / 2 - (len(ls) - 1) * LH / 2 + j * LH + 5.5, l, '', 'middle')
        d.fleche(x + bw + 3, y + h_haut / 2, x + bw + ex - 3, y + h_haut / 2)
        d.fleche(x + bw + ex + bw / 2, y + h_haut + 4, x + bw + ex + bw / 2, y + h_haut + ey - 4)
        d.fleche(x + bw + ex - 3, y + h_haut + ey + h_bas / 2, x + bw + 3, y + h_haut + ey + h_bas / 2)
        d.fleche(x + bw / 2, y + h_haut + ey - 4, x + bw / 2, y + h_haut + 4)
        bas = max(bas, y + h_haut + ey + h_bas)
    return d.fin(bas + 4, s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- bandes et courbe
def bandes(name, s, ident, etroit):
    bs = s['bands']
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    poids = [b.get('weight', 1) for b in bs]
    tot = sum(poids)
    hauts = []
    for b in bs:
        h = 70 * b.get('weight', 1)
        if not etroit:
            texte = len(couper(b['title'], 236, True)) + len(couper(' · '.join(b.get('lines', [])), 236))
            h = max(h + 20, texte * LH + 26)
        hauts.append(h)
    y0 = 4
    bornes_d = [0]
    for p in poids:
        bornes_d.append(bornes_d[-1] + 100 * p / tot)
    bornes_y = [y0]
    for h in hauts:
        bornes_y.append(bornes_y[-1] + h)

    def yv(v):          # la courbe reste dans la même bande que dans les données
        for i in range(len(bs)):
            if v <= bornes_d[i + 1] or i == len(bs) - 1:
                return bornes_y[i] + (v - bornes_d[i]) / (bornes_d[i + 1] - bornes_d[i]) * hauts[i]

    x0, x1 = (36, 272) if etroit else (272, 628)
    xv = lambda v: x0 + (x1 - x0) * v / 100
    for i, b in enumerate(bs):
        d.rect(1, bornes_y[i] + 1, w - 2, hauts[i] - 3, boite(b.get('tone')), 10)
        if etroit:
            d.pastille(18, bornes_y[i] + 18, 'ABC'[i])
        else:
            n = d.bloc(12, bornes_y[i] + 23, b['title'], 236, 't-b')
            d.bloc(12, bornes_y[i] + 23 + n * LH + 2, ' · '.join(b.get('lines', [])), 236)
    if s.get('line'):
        d.add(f'<path class="curve s1" d="{lisse([(xv(a), yv(b)) for a, b in s["line"]])}"/>')
    for k, m in enumerate(s.get('markers', [])):
        d.pastille(xv(m['x']), yv(m['y']), k + 1)
    y = bornes_y[-1] + 10
    if etroit:
        for i, b in enumerate(bs):
            d.rect(2, y, 24, 24, boite(b.get('tone')), 6)
            d.txt(14, y + 17.5, 'ABC'[i], 't-b', 'middle')
            y += d.bloc(34, y + 17, b['title'], 240, 't-b') * LH + 2
            y += d.bloc(34, y + 17, ' · '.join(b.get('lines', [])), 240) * LH + 12
    x = 2
    for k, m in enumerate(s.get('markers', [])):
        lw = largeur(m['label']) + 30
        if etroit or x + lw > w - 4:
            if x > 2:
                x, y = 2, y + 28
        d.pastille(x + 12, y + 12, k + 1)
        if etroit:
            y += d.bloc(x + 30, y + 18, m['label'], 244) * LH + 10
        else:
            d.txt(x + 30, y + 18, m['label'])
            x += lw + 28
    if not etroit:
        y += 28
    return d.fin(y + 2, s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- triangle
def triangle(name, s, ident, etroit):
    v = s['vertices']
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    c = s.get('center') or {}
    y = 4
    y += d.bloc(w / 2, y + 16, v[0]['title'], w - 20, 't-b', 'middle') * LH
    y += d.bloc(w / 2, y + 17, v[0].get('question', ''), w - 20, '', 'middle') * LH
    haut = y + 10
    base = haut + (210 if etroit else 240)
    demi = 132 if etroit else 184
    d.add(f'<polygon class="box" points="{w / 2},{haut} {w / 2 - demi},{base} {w / 2 + demi},{base}"/>')
    for x, yy in ((w / 2, haut), (w / 2 - demi, base), (w / 2 + demi, base)):
        d.rond(x, yy, 5, 'dot-ink')
    if c:
        bw = 134 if etroit else 200
        lignes = couper(c.get('title', ''), bw - 12, True)
        sous = couper(' '.join(c.get('lines', [])), bw - 12) if etroit else c.get('lines', [])
        bh = (len(lignes) + len(sous)) * LH + 16
        by = base - bh - 12
        d.rect(w / 2 - bw / 2, by, bw, bh, boite(c.get('tone', 'b')))
        for i, l in enumerate(lignes):
            d.txt(w / 2, by + 21 + i * LH, l, 't-b', 'middle')
        for i, l in enumerate(sous):
            d.txt(w / 2, by + 21 + (len(lignes) + i) * LH, l, '', 'middle')
    bas = base
    for k, cx in ((1, 70 if etroit else 150), (2, 210 if etroit else 490)):
        lw = 130 if etroit else 270
        y = base + 14
        y += d.bloc(cx, y + 16, v[k]['title'], lw, 't-b', 'middle') * LH
        y += d.bloc(cx, y + 17, v[k].get('question', ''), lw, '', 'middle') * LH
        bas = max(bas, y)
    return d.fin(bas + 8, s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- iceberg
def iceberg(name, s, ident, etroit):
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    cx = w / 2
    lw_h = 226 if etroit else 230
    lw_b = 224 if etroit else 330
    entree = lambda x: (x.get('label', '') + ' ' + x.get('detail', '')).strip() if isinstance(x, dict) else x
    haut_l = [couper(entree(x), lw_h, True) for x in s.get('above', [])]
    bas_l = [couper(entree(x), lw_b) for x in s.get('below', [])]
    y = 4
    y += d.bloc(cx, y + 16, s.get('above_label', ''), w - 16, 't-muted', 'middle') * LH + 6
    hh = sum(map(len, haut_l)) * LH + 26
    eau = y + hh
    demi_t, demi_m = (122, 137) if etroit else (132, 180)
    d.add(f'<polygon class="box" points="{cx - demi_m},{eau} {cx + demi_m},{eau} {cx + demi_t},{y} {cx - demi_t},{y}"/>')
    yy = y + 26
    for l in (l for bloc in haut_l for l in bloc):
        d.txt(cx, yy, l, 't-b', 'middle')
        yy += LH
    d.ligne(2, eau, w - 2, eau, 'ref')
    y = eau + 6
    y += d.bloc(cx, y + 17, s.get('below_label', ''), w - 16, 't-muted', 'middle') * LH + 8
    hb = sum(len(b) * LH + 12 for b in bas_l) + 16
    fond_m, fond_b = (126, 139) if etroit else (196, 260)
    d.add(f'<polygon class="box-p" points="{cx - fond_m},{y} {cx + fond_m},{y} {cx + fond_b},{y + hb} {cx - fond_b},{y + hb}"/>')
    yy = y + 26
    for i, bloc in enumerate(bas_l):
        if i:
            d.ligne(cx - 24, yy - 21, cx + 24, yy - 21, 'line-soft')
        for l in bloc:
            d.txt(cx, yy, l, '', 'middle')
            yy += LH
        yy += 12
    return d.fin(y + hb + 4, s['title'], s['desc'], 'e' if etroit else 'l')


# ---------------------------------------------------------------- avant / après, et points
def cle(d, x, y, forme, texte, maxw):
    d.rond(x + 8, y + 12, 8, 'halo')
    d.rond(x + 8, y + 12, 6, forme)
    return d.bloc(x + 24, y + 18, texte, maxw) * LH + 6


def graduations(d, xo, vmax, pas, unit, y0, y1, rangs=None):
    """Avec `rangs`, la grille ne se trace qu'autour des rangées : elle ne barre pas les intitulés."""
    v = 0
    while v <= vmax + 1e-9:
        x = xo(v)
        for haut, bas in ([(ym - 12, ym + 12) for ym in rangs] if rangs else [(y0, y1)]):
            d.ligne(x, haut, x, bas, 'grid')
        lib = fmt(v) + (f' {unit}' if unit and v + pas > vmax else '')
        lw = largeur(lib)
        d.txt(min(max(x - lw / 2, 1), d.w - 1 - lw), y1 + 20, lib, 't-muted')
        v += pas
    return y1 + 26


def dumbbell(name, s, ident, etroit):
    items = s['items']
    series = s.get('series') or ['Avant', 'Après']
    unit = s.get('unit', '%')
    vmax = s.get('max', 100)
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    y = 4
    if etroit:
        x0, x1 = 12, 260
        y += cle(d, 2, y, 'dot-ring', series[0], 250)
        y += cle(d, 2, y, 'f1', series[1], 250) + 6
    else:
        x0, x1 = 250, 596
        cle(d, x0, y, 'dot-ring', series[0], 300)
        cle(d, x0 + 34 + largeur(series[0]) + 24, y, 'f1', series[1], 300)
        y += 34
    xo = lambda v: x0 + (x1 - x0) * v / vmax
    rangs = []
    for it in items:
        if etroit:
            y += d.bloc(2, y + 16, it['label'], 274) * LH + 4
            rangs.append(y + 34)
            y += 56
        else:
            n = len(couper(it['label'], 232))
            h = max(56, n * LH + 16)
            d.bloc(x0 - 14, y + h / 2 + 10 - (n - 1) * LH / 2, it['label'], 232, '', 'end')
            rangs.append(y + h / 2 + 4)
            y += h
    debut = len(d.o)
    fin = graduations(d, xo, vmax, 10, unit, rangs[0] - 14, y, rangs if etroit else None)
    grille = d.o[debut:]
    del d.o[debut:]
    d.o[0:0] = grille
    for it, ym in zip(items, rangs):
        a, b = xo(it['from']), xo(it['to'])
        sens = -1 if b < a else 1
        d.add(f'<line class="line" x1="{a:.1f}" y1="{ym}" x2="{b - sens * 14:.1f}" y2="{ym}" stroke-width="3"/>')
        d.add(f'<path class="f1" d="M{b - sens * 14:.1f},{ym - 5} L{b - sens * 14:.1f},{ym + 5} L{b - sens * 8:.1f},{ym} z"/>')
        d.rond(a, ym, 9, 'halo')
        d.rond(a, ym, 7, 'dot-ring')
        d.rond(b, ym, 9, 'halo')
        d.rond(b, ym, 7, 'f1')
        d.txt(a, ym - 17, f'{fmt(it["from"])} {unit}', 't-num', 'middle')
        d.txt(b, ym - 17, f'{fmt(it["to"])} {unit}', 't-num', 'middle')
    return d.fin(fin, s['title'], s['desc'], 'e' if etroit else 'l')


def dotplot(name, s, ident, etroit):
    items = s['items']
    vmax = s.get('max', 4)
    w = 280 if etroit else 640
    d = Dessin(ident, w)
    x0, x1 = (12, 222) if etroit else (290, 580)
    xo = lambda v: x0 + (x1 - x0) * v / vmax
    ref = '1 = aucune différence'
    xr = min(max(xo(1) - largeur(ref) / 2, 1), w - 1 - largeur(ref))
    d.txt(xr, 18, ref, 't-muted')
    y = 30
    rangs = []
    for it in items:
        if etroit:
            y += d.bloc(2, y + 18, it['label'], 274) * LH + 4
            rangs.append(y + 14)
            y += 32
        else:
            n = len(couper(it['label'], 268))
            h = max(36, n * LH + 14)
            d.bloc(x0 - 16, y + h / 2 + 6 - (n - 1) * LH / 2, it['label'], 268, '', 'end')
            rangs.append(y + h / 2)
            y += h
    debut = len(d.o)
    fin = graduations(d, xo, vmax, 1, '', 26, y, rangs if etroit else None)
    grille = d.o[debut:]
    del d.o[debut:]
    d.o[0:0] = grille
    r1 = xo(1)
    if etroit:                      # la ligne de repère s'arrête aux rangées : elle ne barre pas les intitulés
        for ym in rangs:
            d.ligne(r1, ym - 13, r1, ym + 13, 'ref')
    else:
        d.ligne(r1, 26, r1, y, 'ref')
    for it, ym in zip(items, rangs):
        x = xo(it['value'])
        d.ligne(r1, ym, x, ym, 'line-soft')
        d.rond(x, ym, 8, 'halo')
        d.rond(x, ym, 6, 'f1')
        d.txt(x + 12, ym + 5.5, fmt(it['value'], 2), 't-num')
    return d.fin(fin, s['title'], s['desc'], 'e' if etroit else 'l')


# ====================================================================== entrée
HTML_RENDU = {'grid': h_grid, 'columns': h_columns, 'chain': h_chain, 'flow': h_flow, 'fork': h_fork,
              'hbar': h_hbar, 'gbar': h_gbar}
SVG_RENDU = {
    'timeline': lambda n, s, i, e: (t_etroit if e else t_large)(n, s, i),
    'curves': courbes, 'rings': anneaux, 'venn2': venn2, 'venn3': venn3, 'cycle': cycle, 'bands': bandes,
    'triangle': triangle, 'iceberg': iceberg, 'dumbbell': dumbbell, 'dotplot': dotplot,
}


def paire(large, etroit):
    return f'<div class="fg-w">{large}{etroit}</div>'


def rendre(name):
    """Rend (contenu, titre, description, note, source) ou None si la figure n'est pas de ce module."""
    if name in AUTRE_AUTEUR:
        return None
    s = SCHEMAS.get(name) or DONNEES.get(name)
    if not s:
        return None
    t = s['type']
    if t in TYPES_HTML:
        corps = f'<div class="fh-w">{HTML_RENDU[t](name, s)}</div>'
    elif t in SVG_RENDU:
        corps = paire(SVG_RENDU[t](name, s, name, False), SVG_RENDU[t](name, s, name, True))
    else:
        return None
    return corps, s['title'], s['desc'], s.get('note') or '', s.get('source') or ''
