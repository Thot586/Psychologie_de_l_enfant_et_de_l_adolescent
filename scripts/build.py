"""Assemble le site statique à partir de src/ et data/.

    python scripts/build.py            construit tout, échoue sur toute erreur de validation
    python scripts/build.py --lenient  signale les erreurs de contenu sans arrêter (développement)
    python scripts/build.py --check    n'écrit rien, liste les fichiers qui changeraient

Entrées :  src/site.json, src/shell/*.html, src/body/**, src/figures/**, src/css/*.css, src/sw.template.js,
           data/glossaire.json, data/references.json, data/quiz/*.json, data/wizard.json, data/ressources.json,
           data/interactifs/*.json
           src/site.json : « sessions » liste les cours ; « redirections » les anciennes adresses.
Sorties :  pages HTML à la racine et dans <cours>/, assets/css/styles.css, data/search-index.json,
           sitemap.xml, sw.js, 404.html, hors-ligne.html, une page de renvoi par ancienne adresse
Aucune dépendance hors bibliothèque standard.
"""
from __future__ import annotations

import datetime as dt
import html as htmlmod
import json
import math
import pathlib
import posixpath
import re
import sys as _sys

for _flux in (_sys.stdout, _sys.stderr):   # la console Windows n'est pas en UTF-8 par défaut
    try:
        _flux.reconfigure(encoding='utf-8', errors='replace')
    except Exception:  # noqa: BLE001
        pass
import sys
import unicodedata
from collections import OrderedDict, defaultdict

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / 'src'
DATA = ROOT / 'data'
SHELL = SRC / 'shell'

LENIENT = '--lenient' in sys.argv
CHECK = '--check' in sys.argv
BUILD_ID = dt.datetime.now().strftime('%Y-%m-%d.%H%M')
TODAY = dt.date.today().isoformat()

errors: list[str] = []
warnings: list[str] = []


def err(msg):
    (warnings if LENIENT else errors).append(msg)


def warn(msg):
    warnings.append(msg)


def load_json(path, default):
    p = pathlib.Path(path)
    if not p.exists():
        warn(f'fichier de données absent : {p.relative_to(ROOT)}')
        return default
    return json.loads(p.read_text(encoding='utf-8'))


site = load_json(SRC / 'site.json', {})
S = site['site']
GLOSS = load_json(DATA / 'glossaire.json', [])
REFS = load_json(DATA / 'references.json', [])
WIZARD = load_json(DATA / 'wizard.json', {})
RESSOURCES = load_json(DATA / 'ressources.json', {}) if (DATA / 'ressources.json').exists() else {}
GLOSS_BY_ID = {g['id']: g for g in GLOSS}
REFS_BY_KEY = {r['key']: r for r in REFS}
for _r in REFS:
    for _a in _r.get('aliases', []):
        REFS_BY_KEY.setdefault(_a, _r)

# Feuilles du socle commun (vendor/socle, copie vérifiée à ne pas modifier), chargées avant celle du site.
SOCLE_CSS = ['polices/polices.css', 'jetons.css', 'base.css', 'luxe.css', 'luxe-nuit.css', 'barre.css', 'naviguer.css']
CSS_ORDER = ['tokens.css', 'base.css', 'layout.css', 'components.css', 'figures.css', 'lecture.css', 'illustrations.css', 'print.css']
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr', 'path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'ellipse', 'use', 'stop'}
NO_GLOSS_TAGS = {'h1', 'h2', 'h3', 'h4', 'a', 'button', 'figure', 'svg', 'code', 'pre', 'script', 'style', 'summary', 'label', 'option', 'title', 'desc'}
NO_GLOSS_CLASS = {'no-gloss', 'mhead', 'refs', 'say', 'cite-group', 'kicker', 'objectifs'}
TAG_RE = re.compile(r'<!--.*?-->|<[^>]+>|[^<]+', re.S)


# ------------------------------------------------------------------ utilitaires
def strip_accents(s):
    return ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')


def slugify(s):
    s = strip_accents(s).lower()
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s[:60] or 'section'


def strip_tags(s):
    return htmlmod.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s))).strip()


def esc(s):
    return htmlmod.escape(str(s), quote=True)


def rel(from_out, to_path):
    d = posixpath.dirname(from_out)
    return posixpath.relpath(to_path, d or '.')


def root_prefix(out):
    depth = len(pathlib.PurePosixPath(out).parts) - 1
    return '../' * depth


def fill(tpl, mapping):
    def sub(m):
        k = m.group(1)
        if k not in mapping:
            raise KeyError(f'placeholder inconnu {{{{{k}}}}}')
        return str(mapping[k])
    return re.sub(r'\{\{(\w+)\}\}', sub, tpl)


def read(path):
    return pathlib.Path(path).read_text(encoding='utf-8')


def write_if_changed(path, content):
    p = pathlib.Path(path)
    old = p.read_text(encoding='utf-8') if p.exists() else None
    if old == content:
        return False
    if CHECK:
        print(f'  DIFF {p.relative_to(ROOT)}')
        return True
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding='utf-8', newline='\n')
    return True


# espaces insécables : dans les nœuds de texte seulement, jamais dans les balises, les attributs,
# les commentaires ni le contenu de script, style, pre et textarea
HORS_TEXTE_RE = re.compile(r'(<!--.*?-->|<(script|style|pre|textarea)\b[^>]*>.*?</\2\s*>|<(?:[^<>"\']|"[^"]*"|\'[^\']*\')*>)', re.S | re.I)
INSECABLE_RE = re.compile(r'(?<=«)[ \n]+|[ \n]+(?=[:;?!%»])')


def insecables(html):
    bouts = HORS_TEXTE_RE.split(html)      # texte, balise, nom de l'élément brut, texte, …
    for i in range(0, len(bouts), 3):
        bouts[i] = INSECABLE_RE.sub('\u00a0', bouts[i])
    return ''.join(b for i, b in enumerate(bouts) if i % 3 != 2 and b is not None)


def tag_name(tok):
    m = re.match(r'</?\s*([a-zA-Z][\w:-]*)', tok)
    return m.group(1).lower() if m else ''


def tag_attr(tok, name):
    m = re.search(r'\s' + name + r'\s*=\s*"([^"]*)"', tok)
    if m:
        return m.group(1)
    m = re.search(r"\s" + name + r"\s*=\s*'([^']*)'", tok)
    return m.group(1) if m else None


def tag_has_attr(tok, name):
    return re.search(r'\s' + name + r'(\s|=|>|/)', tok) is not None


# ------------------------------------------------------------------ pages
METHODE = 'aide/methode-et-limites.html'         # communes à tous les cours
ETHIQUE = 'aide/ethique-et-confidentialite.html'


def build_page_list():
    pages = []
    pages.append({'slug': 'index', 'type': 'hub', 'title': S['title'], 'description': S['description'],
                  'out': 'index.html', 'session': None, 'body': SRC / 'body' / 'index.html'})
    for sp in site.get('shared_pages', []):
        pages.append({**sp, 'session': None, 'body': SRC / 'body' / f'{sp["slug"]}-intro.html'})
    vus = set()                                 # un nom de module sert aussi à son quiz : unique sur tout le site
    for sess in site['sessions']:
        declarees = {p['slug']: p for p in sess['pages']}
        ordre = [m for st in sess['steps'] for m in st['modules']]
        modules = {slug for slug, p in declarees.items() if p['type'] == 'module'}
        if set(ordre) != modules or len(ordre) != len(modules):
            err(f'{sess["slug"]} : les étapes et les modules déclarés ne concordent pas')
        numero = {slug: i + 1 for i, slug in enumerate(ordre)}
        etape = {m: st['key'] for st in sess['steps'] for m in st['modules']}
        rang = [p for p in sess['pages'] if p['type'] == 'session-index'] + [declarees[m] for m in ordre if m in declarees] + [p for p in sess['pages'] if p['type'] == 'page']
        seq = []
        for p in rang:
            out = f'{sess["slug"]}/{p["slug"]}.html'
            page = {**p, 'session': sess, 'out': out, 'body': SRC / 'body' / sess['slug'] / f'{p["slug"]}.html'}
            if p['type'] == 'module':
                if p['slug'] in vus:
                    err(f'module en double : « {p["slug"]} »')
                vus.add(p['slug'])
                page['num'], page['step'] = numero[p['slug']], etape[p['slug']]
            pages.append(page)
            seq.append(page)
        sess['_seq'] = seq
        for i, p in enumerate(seq):
            p['_prev'] = seq[i - 1] if i > 0 else None
            p['_next'] = seq[i + 1] if i + 1 < len(seq) else None
        sess['_modules'] = [p for p in seq if p['type'] == 'module']
        sess['_step_of'] = {}
        for st in sess['steps']:
            for m in st['modules']:
                sess['_step_of'][m] = st
    return pages


# ------------------------------------------------------------------ figures
import figures_html   # noqa: E402  (mise en page HTML et SVG des figures)

FIG_ALIASES = load_json(SRC / 'figures' / 'aliases.json', {})
# Légende visible : une phrase. La description complète reste dans le <desc> du SVG, pour les lecteurs d'écran.
FIG_LEGENDES = load_json(DATA / 'legendes.json', {})
# Les six niveaux de preuve : une seule définition, rendue dans la légende et rappelée au clic sur une pastille.
NIVEAUX = load_json(DATA / 'niveaux-preuve.json', {})


def render_evidence_legend():
    lignes = ''.join(f'<div><span class="ev {c}">{esc(v["label"])}</span>{esc(v["def"])}</div>' for c, v in NIVEAUX.items())
    return f'<div class="legend" aria-label="Niveaux de preuve">{lignes}</div>'


LARGEURS_FIGURES = set()


def largeur_lisible(svg):
    """Pour un dessin fourni en une seule version large : largeur d'affichage qui garde le plus petit texte
    à 16 px, classe « fwNNN », dont la règle est ajoutée à la feuille de styles (le style en ligne est
    interdit dans les pages). Un dessin étroit, pensé pour le téléphone, se réduit avec l'écran."""
    vb = re.search(r'viewBox="0 0 ([\d.]+) ', svg)
    if not vb or float(vb.group(1)) <= 420:
        return svg
    plus_petit = 12 if 't-sm' in svg else 13      # tailles posées par figures.css
    w = math.ceil(float(vb.group(1)) * 16 / plus_petit)
    LARGEURS_FIGURES.add(w)
    classes = f'fw{w} large' if w > 700 else f'fw{w}'
    tete = re.match(r'<svg\b[^>]*>', svg).group(0)
    neuve = tete.replace('class="', f'class="{classes} ', 1) if 'class="' in tete else tete[:-1] + f' class="{classes}">'
    return neuve + svg[len(tete):]


def load_figure(name):
    # Une scène peinte (gouache) : l'image est dans assets/img, ses textes dans data/images.json.
    scene = json.loads(read(ROOT / 'data' / 'images.json')).get(name)
    if scene:
        img = (f'<img src="../assets/img/{name}.webp" width="880" height="{scene.get("hauteur", 733)}" loading="lazy" decoding="async" '
               f'alt="{esc(scene["alt"])}">')
        return img, scene['titre'], scene['alt'], scene['note'], scene['source']
    name = FIG_ALIASES.get(name, name)
    # un dessin fait à la main dans src/figures passe avant ; sinon figures_html.py le met en page depuis data/
    if not (SRC / 'figures' / f'{name}.svg').exists():
        rendu = figures_html.rendre(name)
        if rendu:
            return rendu
    for cand in (SRC / 'figures' / f'{name}.svg', SRC / 'figures' / 'gen' / f'{name}.svg'):
        if cand.exists():
            svg = read(cand).strip()
            txt = cand.with_suffix('.txt')
            title, desc = '', ''
            note, source = '', ''
            if txt.exists():
                lignes = read(txt).split('\n')
                title = lignes[0].strip() if lignes else ''
                desc = lignes[1].strip() if len(lignes) > 1 else ''
                note = lignes[2].strip() if len(lignes) > 2 else ''      # note de figure : mises en garde
                source = lignes[3].strip() if len(lignes) > 3 else ''    # d'où viennent les données
            svg = re.sub(r'<\?xml[^>]*>\s*', '', svg)
            if '<title' not in svg and title:
                tid = f'fig-{slugify(name)}-t'
                did = f'fig-{slugify(name)}-d'
                inject = f'<title id="{tid}">{esc(title)}</title>' + (f'<desc id="{did}">{esc(desc)}</desc>' if desc else '')
                svg = re.sub(r'(<svg\b[^>]*>)', lambda m: m.group(1) + inject, svg, count=1)
                labelled = f' aria-labelledby="{tid}{(" " + did) if desc else ""}"'
                svg = re.sub(r'<svg\b', '<svg role="img"' + labelled, svg, count=1)
            elif 'role=' not in svg[:200]:
                svg = re.sub(r'<svg\b', '<svg role="img"', svg, count=1)
            etroit = cand.with_name(f'{name}.etroit.svg')      # seconde version, pour le téléphone
            if etroit.exists():
                return figures_html.paire(svg, read(etroit).strip()), title, desc, note, source
            return largeur_lisible(svg), title, desc, note, source
    return None, '', '', '', ''


def expand_figures(body, page):
    """Chaque figure porte un numéro, un titre et une note, comme dans un mémoire.

    Le numéro court par page : on lit un module comme un document. L'appel « (Figure 3) »
    posé dans le texte par <a class="figref" data-fig="nom"> renvoie à la figure ; le numéro
    est résolu ici, après le comptage, pour qu'insérer une figure renumérote tout le reste.
    """
    numeros, ordre = {}, []

    def prochain(name):
        cle = FIG_ALIASES.get(name, name)
        if cle not in numeros:
            numeros[cle] = len(ordre) + 1
            ordre.append(cle)
        return numeros[cle]

    def bloc(name, classes, n, svg, title, visible, source=''):
        # Le bouton d'agrandissement se pose sur la ligne de légende, jamais sur le dessin.
        agrandir = ('<button type="button" class="fig-zoom lx-touche lx-touche--petite" title="Agrandir" aria-label="Agrandir la figure ' + esc(title or str(n))
                    + '"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9V4h5M20 15v5h-5M4 15v5h5M20 9V4h-5"/></svg></button>')
        cap = (f'<figcaption class="fig-cap"><span class="fig-lib"><span class="fig-n">Figure&nbsp;{n}</span>'
               f'<span class="fig-t">{esc(title)}</span></span>{agrandir}</figcaption>') if title else ''
        # la source est portée par la figure : on ne doit pas avoir à la chercher dans le texte
        if not source and not re.search(r'(19|20)[0-9]{2}', visible or ''):
            err(f'{page["out"]} : la figure « {name} » n\'indique pas d\'où viennent ses données')
        src = f'<span class="fig-src">{esc(source if source.startswith(("Schéma", "Dessin", "Pièces")) else "Source : " + source)}</span>' if source else ''
        note = (f'<p class="fig-note"><span class="fig-note-l">Note.</span> {esc(visible)}{(" " + src) if src else ""}</p>'
                if (visible or src) else '')
        return (f'<figure class="fig {classes}" id="fig-{slugify(name)}" data-fig-n="{n}">{cap}'
                f'<div class="fig-box lx-carte">{svg}{"" if title else agrandir}</div>{note}</figure>')

    def marker(m):
        name = m.group(1).strip()
        classes = (m.group(2) or '').strip()
        svg, title, desc, note_fig, source_fig = load_figure(name)
        if svg is None:
            err(f'{page["out"]} : figure introuvable « {name} »')
            return f'<!-- figure manquante : {name} -->'
        visible = FIG_LEGENDES.get(name) or FIG_LEGENDES.get(FIG_ALIASES.get(name, name)) or desc
        if note_fig:
            visible = (visible + ' ' + note_fig).strip()
        return bloc(name, classes, prochain(name), svg, title, visible, source_fig)
    body = re.sub(r'<!--\s*figure:\s*([\w./-]+)(?:\s+([\w\s-]+))?\s*-->', marker, body)

    def explicit(m):
        attrs, inner = m.group(1), m.group(2)
        name = tag_attr('<figure' + attrs + '>', 'data-figure')
        svg, title, desc, note_fig, source_fig = load_figure(name)
        if svg is None:
            err(f'{page["out"]} : figure introuvable « {name} »')
            return m.group(0)
        return f'<figure{attrs} data-fig-n="{prochain(name)}"><div class="fig-box lx-carte">{svg}</div>{inner}</figure>'
    body = re.sub(r'<figure((?:\s[^>]*)?\sdata-figure="[^"]+"[^>]*)>(.*?)</figure>', explicit, body, flags=re.S)

    def appel(m):
        name = m.group(1).strip()
        cle = FIG_ALIASES.get(name, name)
        if cle not in numeros:
            err(f'{page["out"]} : appel « {name} » sans figure correspondante dans la page')
            return ''
        av = m.group(2) or ''
        libelle = f'Figure&nbsp;{numeros[cle]}'
        return f'<a class="figref" href="#fig-{slugify(name)}">{"voir la " + libelle.lower() if av == "voir" else libelle}</a>'
    body = re.sub(r'<a\s+class="figref"\s+data-fig="([\w./-]+)"(?:\s+data-forme="(\w+)")?\s*></a>', appel, body)
    return body


# ------------------------------------------------------------------ quiz / assistant / ressources / interactifs
def render_quiz(page):
    path = DATA / 'quiz' / f'{page["slug"]}.json'
    if not path.exists():
        err(f'{page["out"]} : quiz manquant ({path.relative_to(ROOT)})')
        return ''
    q = load_json(path, {})
    letters = 'ABCDEFGH'
    kinds = {'comprendre': 'Comprendre', 'appliquer': 'Appliquer', 'trancher': 'Trancher'}
    qs = q.get('questions', [])
    out = [f'<section class="quiz" id="quiz" aria-labelledby="quiz-h" data-quiz="{esc(page["slug"])}">',
           f'<h2 id="quiz-h">{esc(q.get("title", "Testez-vous"))}</h2>']
    if page['type'] == 'module':
        out.append('<p>Reprenez la situation du début. Formulez votre réponse avant de regarder les choix '
                   'de la première question. Après votre choix, comparez votre raisonnement à la correction.</p>')
    elif q.get('intro'):
        out.append(f'<p>{q["intro"]}</p>')
    out.append('<p class="qprog" id="qprog" aria-live="polite" hidden></p>')
    out.append('<noscript><style>.qz .fb{display:block}.qz .fb::before{content:"Réponse : ";font-weight:700}.qz .qo button .w{display:block}</style></noscript>')
    for i, it in enumerate(qs):
        kind = f'<span class="qk lx-plaque">{esc(kinds.get(it.get("kind", ""), ""))}</span>' if it.get('kind') in kinds else ''
        out.append(f'<div class="qz lx-carte" data-q="{i}" data-a="{it["a"]}"><p class="qn">Question {i + 1} sur {len(qs)}{kind}</p><p class="qq">{it["q"]}</p><ul class="qo">')
        whys = it.get('why') or []
        for j, opt in enumerate(it['o']):
            w = f'<span class="w">{whys[j]}</span>' if j < len(whys) and whys[j] else ''
            out.append(f'<li><button type="button" class="lx-choix" data-i="{j}"><span class="l" aria-hidden="true">{letters[j]}</span><span class="ot">{opt}{w}</span></button></li>')
        sec = it.get('section') or ''
        link = f' <a href="#{esc(sec)}" class="qsec">Revoir la section</a>' if sec else ''
        out.append(f'</ul><div class="fb lx-creux" tabindex="-1">{it["x"]}{link}</div></div>')
    out.append('<div class="score lx-creux" id="score" aria-live="polite"></div>')
    out.append('<p class="wtools"><button type="button" class="lx-touche lx-touche--petite" data-quiz-reset hidden>Recommencer le quiz</button></p>')
    out.append('</section>')
    return chr(10).join(out)


def render_wizard(page):
    if not WIZARD:
        err(f'{page["out"]} : data/wizard.json absent')
        return ''
    start = WIZARD.get('start')
    nodes = WIZARD.get('nodes', {})
    out = [f'<div class="wiz lx-carte" id="wiz" data-start="{esc(start)}" aria-label="Assistant de repérage">']
    if WIZARD.get('intro'):
        out.append(f'<p class="small">{WIZARD["intro"]}</p>')
    n = 0
    for key, node in nodes.items():
        if 'q' in node:
            n += 1
            out.append(f'<div class="wnode" id="w-{esc(key)}" data-node="{esc(key)}" data-label="Question {n}"><p class="wq">{node["q"]}</p><ul class="wo">')
            for label, nxt in node['o']:
                out.append(f'<li><a class="lx-choix" href="#w-{esc(nxt)}" data-next="{esc(nxt)}">{label}</a></li>')
            out.append('</ul></div>')
        else:
            urg = ' urg lx-creux--garde' if node.get('urg') else ''
            out.append(f'<div class="wnode" id="w-{esc(key)}" data-node="{esc(key)}" data-label="Conclusion"><div class="wout lx-creux{urg}">{node["t"]}</div></div>')
    out.append('<p class="wtrail" id="wtrail" aria-live="polite"></p><div class="wtools"><button type="button" class="lx-touche lx-touche--petite" id="wreset" hidden>Recommencer</button></div></div>')
    return '\n'.join(out)


def render_ressources(key, page):
    grp = (RESSOURCES.get('groups') or {}).get(key)
    if not grp:
        err(f'{page["out"]} : groupe de ressources inconnu « {key} »')
        return ''
    conf_lbl = {'officiel': 'Source officielle', 'presse': 'Source de presse', 'a_confirmer': 'À confirmer'}
    out = [f'<div class="grid2 res-grid" data-res="{esc(key)}">']
    for it in grp.get('items', []):
        out.append('<div class="card res">')
        out.append(f'<h4>{esc(it["name"])}</h4>')
        if it.get('what'):
            out.append(f'<p>{it["what"]}</p>')
        if it.get('for'):
            out.append(f'<p class="small"><b>Pour qui :</b> {it["for"]}</p>')
        if it.get('contacts'):
            out.append('<ul class="contacts">')
            for c in it['contacts']:
                val = f'<a href="{esc(c["href"])}"{" target=_blank rel=noopener" if c["href"].startswith("http") else ""}>{esc(c["value"])}</a>' if c.get('href') else esc(c['value'])
                conf = c.get('confidence')
                badge = f' <span class="ev ev-{ {"officiel": "est", "presse": "low", "a_confirmer": "gap"}.get(conf, "gap") }">{conf_lbl.get(conf, conf)}</span>' if conf else ''
                out.append(f'<li><b>{esc(c["label"])} :</b> {val}{badge}</li>')
            out.append('</ul>')
        if it.get('note'):
            out.append(f'<p class="small">{it["note"]}</p>')
        if it.get('source_html'):
            out.append(f'<p class="small muted">{it["source_html"]}</p>')
        out.append('</div>')
    out.append('</div>')
    return '\n'.join(out)


def render_sort(key, page):
    d = load_json(DATA / 'interactifs' / f'sort-{key}.json', None)
    if not d:
        err(f'{page["out"]} : tri interactif inconnu « {key} »')
        return ''
    out = [f'<div class="sort" data-sort="{esc(key)}">']
    if d.get('intro'):
        out.append(f'<p>{d["intro"]}</p>')
    for i, it in enumerate(d['items']):
        out.append(f'<div class="item lx-carte" data-a="{it["a"]}"><p class="sit">{i + 1}. {it["sit"]}</p><div class="opts">')
        for j, o in enumerate(d['options']):
            out.append(f'<button type="button" class="lx-choix" data-i="{j}">{esc(o)}</button>')
        crit = it.get('crit')
        segs = ''
        if crit:
            segs = '<div class="segs" aria-hidden="true">' + ''.join(f'<div data-on="{str(bool(crit.get(k))).lower()}">{lbl}<i></i></div>' for k, lbl in (('rep', 'Répétition'), ('pow', 'Rapport de force'), ('ret', 'Retentissement'))) + '</div>'
        out.append(f'</div>{segs}<div class="why"><b>Réponse : {esc(d["options"][it["a"]])}.</b> {it["why"]}</div></div>')
    out.append('<noscript><style>.sort .why{display:block}</style></noscript></div>')
    return '\n'.join(out)


def render_simulator(key, page):
    d = load_json(DATA / 'interactifs' / f'sim-{key}.json', None)
    if not d:
        err(f'{page["out"]} : simulateur inconnu « {key} »')
        return ''
    out = [f'<div class="wiz sim lx-carte" data-sim="{esc(key)}">']
    if d.get('intro'):
        out.append(f'<p class="small">{d["intro"]}</p>')
    for i, t in enumerate(d['turns']):
        out.append(f'<div class="wnode" data-turn="{i}" data-label="Tour {i + 1}"><p class="wq">{t["prompt"]}</p><ul class="wo">')
        for j, c in enumerate(t['choices']):
            out.append(f'<li><button type="button" class="lx-choix" data-c="{j}" data-good="{str(bool(c.get("good"))).lower()}">{c["text"]}</button></li>')
        out.append('</ul><div class="reactions">')
        for j, c in enumerate(t['choices']):
            out.append(f'<div class="wout lx-creux{"" if c.get("good") else " urg lx-creux--garde"}" data-r="{j}" hidden><b>{esc(c["text"])}</b> {c["reaction"]}</div>')
        out.append('</div></div>')
    out.append(f'<div class="wnode" data-turn="end" data-label="Bilan"><div class="wout lx-creux">{d.get("end", "")}</div></div>')
    out.append('<div class="wtools"><button type="button" class="lx-touche lx-touche--petite" data-sim-reset hidden>Recommencer</button></div></div>')
    return '\n'.join(out)


def render_compare(key, page):
    d = load_json(DATA / 'interactifs' / f'compare-{key}.json', None)
    if not d:
        err(f'{page["out"]} : comparateur inconnu « {key} »')
        return ''
    cols = d['columns']
    out = [f'<div class="tw" data-compare="{esc(key)}"><table><thead><tr><th>{esc(d.get("row_label", ""))}</th>']
    out += [f'<th>{esc(c)}</th>' for c in cols]
    out.append('</tr></thead><tbody>')
    for r in d['rows']:
        out.append(f'<tr><td>{r["label"]}</td>' + ''.join(f'<td>{v}</td>' for v in r['values']) + '</tr>')
    out.append('</tbody></table></div>')
    return '\n'.join(out)


def nombre(n, mot):
    return f'{n} {mot}{"s" if n > 1 else ""}'


def render_kicker(page):
    sess = page['session']
    if page['type'] == 'module':
        texte = f'{sess["_step_of"][page["slug"]]["title"]} · Chapitre {page["num"]} sur {len(sess["_modules"])}'
    else:
        texte = f'{sess["date_label"]} · {nombre(len(sess["_modules"]), "module")} en {nombre(len(sess["steps"]), "étape")}'
    return f'<p class="kicker lx-plaque">{esc(texte)}</p>'


def render_plan_cours(page, label):
    session = page['session']
    sommaire = rel(page['out'], f'{session["slug"]}/index.html')
    etapes = []
    for etape in session['steps']:
        titre = esc(etape['title'])
        lien = f'{sommaire}#etape-{etape["key"].lower()}'
        if etape['key'] == page['step']:
            etapes.append(f'<li><strong aria-current="step">{titre}</strong></li>')
        else:
            etapes.append(f'<li><a href="{lien}">{titre}</a></li>')
    return (f'<nav class="plan-cours" aria-label="{label}">'
            f'<a href="{sommaire}">Plan du cours</a><ol>{"".join(etapes)}</ol></nav>')


def render_quiz_steps(page):
    etapes = [{'key': st['key'], 'title': st['title'], 'modules': [m for m in st['modules'] if m != page['slug']]} for st in page['session']['steps']]
    return f'<div data-quiz-steps="{esc(json.dumps(etapes, ensure_ascii=False))}"></div>'


def expand_markers(body, page):
    body = re.sub(r'<!--\s*include:\s*evidence-legend\s*-->', lambda m: render_evidence_legend(), body)
    body = re.sub(r'<!--\s*include:\s*([\w-]+)\s*-->', lambda m: read(SHELL / 'partials' / f'{m.group(1)}.html').strip().replace('{{root}}', root_prefix(page['out'])), body)
    if page['session']:
        body = body.replace('<!-- kicker -->', render_kicker(page)).replace('<!-- quiz-steps -->', render_quiz_steps(page))
    if page['type'] == 'module':
        # Le plan en tête reste après le repère de sécurité et les objectifs.
        objectifs = re.search(r'<div class="box objectifs">.*?</div>', body, re.S)
        if objectifs:
            position = objectifs.end()
            body = body[:position] + '\n' + render_plan_cours(page, 'Étapes du cours') + body[position:]
        body += '\n' + render_plan_cours(page, 'Étapes du cours après le quiz')
    body = expand_figures(body, page)
    body = re.sub(r'<!--\s*quiz\s*-->', lambda m: render_quiz(page), body)
    body = re.sub(r'<!--\s*wizard\s*-->', lambda m: render_wizard(page), body)
    body = re.sub(r'<!--\s*ressources:\s*([\w-]+)\s*-->', lambda m: render_ressources(m.group(1), page), body)
    body = re.sub(r'<!--\s*sort:\s*([\w-]+)\s*-->', lambda m: render_sort(m.group(1), page), body)
    body = re.sub(r'<!--\s*simulator:\s*([\w-]+)\s*-->', lambda m: render_simulator(m.group(1), page), body)
    body = re.sub(r'<!--\s*compare:\s*([\w-]+)\s*-->', lambda m: render_compare(m.group(1), page), body)
    body = body.replace('<!-- pagenav -->', render_pagenav(page))
    return body


# ------------------------------------------------------------------ citations
def short_cite(r):
    suf = r.get('suffixe', '') or ''
    return f'{r["auteurs_court"]}, {r["annee"]}{suf}'


def expand_citations(body, page):
    used = OrderedDict()

    def sub(m):
        keys = [k.strip() for k in m.group(1).split(',') if k.strip()]
        narrative = m.group(2) is not None
        parts = []
        for k in keys:
            r = REFS_BY_KEY.get(k)
            if not r:
                err(f'{page["out"]} : référence inconnue « {k} »')
                parts.append(f'<span class="cite-missing">[{esc(k)}]</span>')
                continue
            used[k] = r
            if narrative:
                parts.append(f'<a class="cite" href="#ref-{esc(k)}" data-ref="{esc(k)}">{esc(r["auteurs_court"])} ({esc(r["annee"])}{esc(r.get("suffixe") or "")})</a>')
            else:
                parts.append(f'<a class="cite" href="#ref-{esc(k)}" data-ref="{esc(k)}">{esc(short_cite(r))}</a>')
        if narrative:
            return ' ; '.join(parts)
        return '<span class="cite-group">(' + ' ; '.join(parts) + ')</span>'
    body = re.sub(r'<a class="cite" data-ref="([^"]+)"(\s+data-narrative)?\s*>\s*</a>', sub, body)
    leftovers = re.findall(r'<a class="cite"[^>]*>(?!</a>)', body)
    return body, used


# ------------------------------------------------------------------ glossaire
# variantes écrites avec leurs accents : affichées dans « Aussi », sans ajouter de liens dans les pages
VARIANTES_SANS_LIEN = {
    "anxiété de retour à l'école",
    'comité de lecture',
    'défenseur',
    'démarche réparatrice',
    'dénonciation',
    'effet dose-réponse',
    'geste de réparation',
    'information préoccupante',
    "limitation de l'accès aux moyens",
    'mettre hors de portée',
    'relation dose-réponse',
    "restriction de l'accès aux moyens",
    "réduire l'accès aux moyens",
    'réparer',
    'rôle participant',
    'rôles dans le groupe',
    'système de recommandation',
    'taux de réponse des élèves',
    'trajectoire de développement',
    'trajectoires développementales',
    'témoin passif',
    'échelle SCARED',
    'évaluation par les pairs',
}


def term_patterns():
    pats = []
    for g in GLOSS:
        forms = [g['terme']] + [v for v in g.get('variantes', []) if v not in VARIANTES_SANS_LIEN]
        forms = [f for f in forms if f and len(f) > 2]
        if not forms:
            continue
        forms.sort(key=len, reverse=True)
        alt = '|'.join(re.escape(f) for f in forms)
        rx = re.compile(r'(?<![\w-])(' + alt + r')(s|x)?(?![\w-])', re.IGNORECASE)
        pats.append((max(len(f) for f in forms), g['id'], rx))
    pats.sort(key=lambda t: -t[0])
    return pats


PATTERNS = term_patterns()


def glossary_href(page, gid):
    return rel(page['out'], 'glossaire.html') + '#' + gid


def link_terms(body, page):
    """Lie la première occurrence de chaque terme du glossaire dans chaque section h2."""
    if not PATTERNS:
        return body, {}
    toks = TAG_RE.findall(body)
    out = []
    stack = []          # (tag, skip)
    skip_depth = 0
    section = 0
    seen = defaultdict(set)   # section -> ids
    used = {}                 # id -> first section
    # pré-repérage des termes marqués à la main par section
    sec = 0
    for tok in toks:
        if tok.startswith('<h2'):
            sec += 1
        if tok.startswith('<a ') and 'class="term"' in tok:
            t = tag_attr(tok, 'data-term')
            if t:
                seen[sec].add(t)
    section = 0
    for tok in toks:
        if tok.startswith('<!--'):
            out.append(tok)
            continue
        if tok.startswith('<'):
            name = tag_name(tok)
            if tok.startswith('</'):
                while stack:
                    t, sk = stack.pop()
                    if sk:
                        skip_depth -= 1
                    if t == name:
                        break
                out.append(tok)
                continue
            if name == 'h2':
                section += 1
            if name == 'a' and 'class="term"' in tok:
                gid = tag_attr(tok, 'data-term')
                g = GLOSS_BY_ID.get(gid)
                if not g:
                    err(f'{page["out"]} : terme de glossaire inconnu « {gid} »')
                else:
                    used.setdefault(gid, section)
                    tok = f'<a class="term" href="{glossary_href(page, gid)}" data-term="{esc(gid)}" data-def="{esc(g["court"])}">'
            self_closing = tok.endswith('/>') or name in VOID
            cls = (tag_attr(tok, 'class') or '').split()
            skip = name in NO_GLOSS_TAGS or bool(set(cls) & NO_GLOSS_CLASS) or tag_has_attr(tok, 'data-noterm') or (tag_attr(tok, 'lang') or '') == 'mg'
            if not self_closing:
                stack.append((name, skip))
                if skip:
                    skip_depth += 1
            out.append(tok)
            continue
        # texte
        if skip_depth or not tok.strip():
            out.append(tok)
            continue
        pieces = [(tok, True)]
        for _, gid, rx in PATTERNS:
            if gid in seen[section]:
                continue
            for idx, (txt, linkable) in enumerate(pieces):
                if not linkable:
                    continue
                m = rx.search(txt)
                if not m:
                    continue
                g = GLOSS_BY_ID[gid]
                a = f'<a class="term" href="{glossary_href(page, gid)}" data-term="{esc(gid)}" data-def="{esc(g["court"])}">{m.group(0)}</a>'
                pieces[idx:idx + 1] = [(txt[:m.start()], True), (a, False), (txt[m.end():], True)]
                seen[section].add(gid)
                used.setdefault(gid, section)
                break
        out.append(''.join(p for p, _ in pieces))
    return ''.join(out), used


# ------------------------------------------------------------------ sections, références, validations
def collect_h2(body, page):
    h2s = []
    for m in re.finditer(r'<h2([^>]*)>(.*?)</h2>', body, re.S):
        attrs, inner = m.group(1), m.group(2)
        hid = tag_attr('<h2' + attrs + '>', 'id')
        if not hid:
            err(f'{page["out"]} : h2 sans id « {strip_tags(inner)[:50]} »')
            hid = slugify(strip_tags(inner))
        h2s.append((hid, strip_tags(inner)))
    return h2s


def render_refs_section(used):
    if not used:
        return ''
    items = sorted(used.values(), key=lambda r: strip_accents(strip_tags(r['apa7'])).lower())
    out = ['<section class="refs" id="references" aria-labelledby="refs-h"><h2 id="refs-h">Références</h2>',
           '<p class="small">Références citées dans cette page. Toute la bibliographie est réunie sur la <a href="__REFS__">page Bibliographie</a>.</p>',
           '<ol class="reflist">']
    for r in items:
        out.append(render_ref_li(r))
    out.append('</ol></section>')
    return '\n'.join(out)


TAG_CLASS = {'Presse': 'press', 'Institution': 'inst', 'ONG': 'ong', 'Prépublication': 'pre', 'Méta-analyse': 'meta', 'Juridique': 'inst'}


def render_ref_li(r, extra=''):
    url = r.get('url', '')
    link = f' <a href="{esc(url)}" target="_blank" rel="noopener">{esc(url)}</a>' if url else ''
    tag = f' <span class="tag {TAG_CLASS.get(r["etiquette"], "inst")}">{esc(r["etiquette"])}</span>' if r.get('etiquette') else ''
    return f'<li id="ref-{esc(r["key"])}">{r["apa7"]}{link}{tag}{extra}</li>'


def word_count(html_fragment):
    return len(strip_tags(html_fragment).split())


def validate_body(page, body):
    if re.search(r'<details\b', body):
        err(f'{page["out"]} : accordéon <details> interdit')
    if re.search(r'lire plus|voir plus|en savoir plus', body, re.I):
        err(f'{page["out"]} : mention « lire plus / voir plus / en savoir plus » interdite')
    for name in S.get('forbidden_names', []):
        if name.lower() in body.lower():
            err(f'{page["out"]} : nom proscrit « {name} »')
    if re.search(r'<[^>]+\sstyle="', body) and page['type'] != 'hub':
        err(f'{page["out"]} : attribut style inline interdit dans un corps de page')
    if re.search(r'<script\b', body) and 'application/json' not in body:
        err(f'{page["out"]} : script inline interdit dans un corps de page')
    if page['type'] == 'module':
        if 'class="box retenir"' not in body and 'class="retenir' not in body:
            err(f'{page["out"]} : encadré « Ce que je retiens » (.retenir) absent')
        if '<!-- quiz -->' not in body and 'class="quiz"' not in body:
            err(f'{page["out"]} : quiz absent')
        deep = sum(word_count(m) for m in re.findall(r'<aside class="deep"[^>]*>(.*?)</aside>', body, re.S))
        total = word_count(body)
        if total and deep / total > 0.40:
            err(f'{page["out"]} : encadrés Approfondir = {deep / total:.0%} des mots (> 40 %)')
    for img in re.findall(r'<img\b[^>]*>', body):
        src = tag_attr(img, 'src') or ''
        if not (ROOT / posixpath.normpath(posixpath.join(posixpath.dirname(page['out']), src))).exists():
            err(f'{page["out"]} : image introuvable « {src} »')
        if tag_attr(img, 'alt') is None:
            err(f'{page["out"]} : image sans texte de remplacement « {src} »')
    for m in re.finditer(r'href="([^"#]+)(#[^"]*)?"', body):
        href = m.group(1)
        if href.startswith(('http://', 'https://', 'mailto:', 'tel:')):
            continue
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page['out']), href))
        connue = any(target == p['out'] for p in ALL_PAGES)
        if not connue and (target.endswith('.html') or not (ROOT / target).exists()):
            err(f'{page["out"]} : lien interne cassé « {href} »')


# ------------------------------------------------------------------ coquille
# Les liens de la barre fixe : les mêmes et à la même place sur toutes les pages.
BARRE = [('comprendre/index.html', 'Comprendre'), ('harcelement-scolaire/index.html', 'Harcèlement'),
         ('aide/index.html', "Trouver de l'aide"), ('glossaire.html', 'Glossaire')]
# Le menu des pages qui ne sont pas dans un cours.
MENU = [('index.html', 'Accueil')] + BARRE + [('references.html', 'Bibliographie'), (METHODE, 'Méthode et limites'),
                                              (ETHIQUE, 'Éthique et confidentialité')]


def site_links(page, liens):
    """La page ouverte porte aria-current="page" ; le cours où l'on est, aria-current="true"."""
    out = []
    for target, label in liens:
        cur = ''
        if target == page['out']:
            cur = ' aria-current="page"'
        elif page['session'] and target == f'{page["session"]["slug"]}/index.html':
            cur = ' aria-current="true"'
        out.append(f'<li><a class="plain" href="{rel(page["out"], target)}"{cur}>{esc(label)}</a></li>')
    return ''.join(out)


def tete_menu(titre, dit):
    """La tête du tiroir : titre, « i », « Fermer » (naviguer.css du socle)."""
    return (f'<div class="fenetre-tete"><h2 id="railTitle">{titre}</h2>'
            '<button type="button" class="lx-touche lx-touche--petite fenetre-info" aria-expanded="false" aria-controls="railDit"><span>Qu’est-ce que c’est ?</span></button>'
            '<button type="button" class="lx-touche lx-touche--petite fenetre-fermer" id="railClose">Fermer</button></div>'
            f'<p class="fenetre-dit" id="railDit" hidden>{dit}</p>')


def render_rail(page):
    sess = page['session']
    if not sess:
        tete = tete_menu('Menu', 'Ce menu mène aux cours, au glossaire et aux autres pages du site.')
        return f'<nav class="rail" id="rail" aria-label="Menu du site">{tete}<ul class="rail-site">{site_links(page, MENU)}</ul></nav>'
    out = [f'<nav class="rail" id="rail" aria-label="Sommaire du cours">',
           tete_menu('Sommaire', 'Choisissez un passage de la page ou un autre module du cours.'),
           f'<ul class="rail-site rail-site--cours" aria-label="Pages principales">{site_links(page, BARRE)}</ul>',
           f'<div class="rail-head"><a href="{rel(page["out"], sess["slug"] + "/index.html")}">{esc(sess["title"])}<small>{esc(sess["date_label"])}</small></a></div>',
           ]
    if page.get('_h2s'):
        out.append('<div class="rail-toc" id="toc"><p class="toc-h">Dans cette page</p><ol>')
        for hid, txt in page['_h2s']:
            out.append(f'<li><a href="#{esc(hid)}">{esc(txt)}</a></li>')
        out.append('</ol></div>')
    out.append('<ol class="rail-steps">')
    for st in sess['steps']:
        out.append(f'<li class="rail-step"><div class="step-title"><span class="step-key lx-medaillon">{esc(st["key"])}</span><span>{esc(st["title"])}</span></div><ol>')
        for slug in st['modules']:
            m = next(p for p in sess['_seq'] if p['slug'] == slug)
            cur = ' cur' if m['slug'] == page['slug'] else ''
            aria = ' aria-current="page"' if cur else ''
            out.append(f'<li><a class="mod{cur}" href="{rel(page["out"], m["out"])}" data-page="{esc(m["out"])}"{aria}><span class="n">{m["num"]}</span><span>{esc(m["short"])}</span></a></li>')
        out.append('</ol></li>')
    out.append('</ol>')
    n = len(sess['_modules'])
    pos = f'Module {page["num"]} sur {n}' if page['type'] == 'module' else esc(page['title'])
    out.append(f'<div class="rail-foot"><div id="ptxt" aria-live="polite">{pos}</div><div class="pbar lx-piste"><i class="lx-plein" id="pfill"></i></div><div id="pdone">0 module consulté</div>')
    links = [(rel(page['out'], f'{sess["slug"]}/index.html'), 'Sommaire'), (rel(page['out'], 'index.html'), 'Tous les cours'), (rel(page['out'], 'glossaire.html'), 'Glossaire'),
             (rel(page['out'], 'references.html'), 'Bibliographie'), (rel(page['out'], METHODE), 'Méthode et limites'), (rel(page['out'], ETHIQUE), 'Éthique')]
    out.append('<div class="rail-links">' + ''.join(f'<a href="{h}">{t}</a>' for h, t in links) + '</div></div></nav>')
    return '\n'.join(out)


def render_retour(page):
    """Le retour de la barre mène à la page au-dessus : le sommaire du cours, sinon l'accueil."""
    if page['type'] == 'hub':
        return ''
    sess = page['session']
    cible = f'{sess["slug"]}/index.html' if sess and page['type'] != 'session-index' else 'index.html'
    return (f'  <a class="lx-touche lx-touche--sombre barre-retour" href="{rel(page["out"], cible)}">'
            '<span>Retour</span></a>\n')


# Au-delà, l'introduction dépasse 4 lignes sur un téléphone : elle passe alors après « Ce que je retiens ».
INTRO_COURTE = 155
# Au-delà, les 2 premiers points ne tiennent pas sur un téléphone à 19 px : l'encadré passe à 17 px.
POINTS_LONGS = 700


def serrer_points(content):
    box = re.search(r'<div class="box retenir[^"]*">(.*?)</div>', content, re.S)
    points = re.findall(r'<li[^>]*>(.*?)</li>', box.group(1), re.S)[:2] if box else []
    if sum(len(strip_tags(p)) for p in points) <= POINTS_LONGS:
        return content
    return content.replace('<div class="box retenir', '<div class="box retenir retenir--long', 1)


def intro_au_telephone(content):
    """L'introduction longue est écrite aux deux places ; la feuille de styles n'en montre qu'une, si bien que
    l'ordre lu et l'ordre du clavier restent celui de l'écran."""
    intro = re.search(r'<p class="lead">(.*?)</p>', content, re.S)
    debut = content.find('<div class="box retenir')
    if not intro or debut < intro.end():
        return content
    # « Sécurité d'abord » avant l'encadré : il reste en tête, serré au téléphone, et l'introduction passe après,
    # quelle que soit sa longueur. La phrase qui prévient du sujet reste avant.
    entre = content[intro.end():debut]
    securite = 'class="box safety' in entre
    if not securite and (entre.strip() != '</header>' or len(strip_tags(intro.group(1))) <= INTRO_COURTE):
        return content
    fin = content.index('</div>', debut) + len('</div>')
    assert '<div' not in content[debut + 4:fin], 'encadré « Ce que je retiens » avec un bloc imbriqué'
    return (content[:intro.start()] + f'<p class="lead lead--haut">{intro.group(1)}</p>'
            + content[intro.end():fin].replace('class="box safety', 'class="box safety safety--tete')
            + f'<p class="lead lead--bas">{intro.group(1)}</p>' + content[fin:])


def page_label(p):
    if p['type'] == 'module':
        return f'Module {p["num"]}'
    if p['type'] == 'session-index':
        return 'Sommaire'
    return 'Page'


def render_pager(page):
    prev, nxt = page.get('_prev'), page.get('_next')
    if not (prev or nxt):
        return ''
    out = ['<nav class="pager" aria-label="Navigation entre les pages">']
    if prev:
        out.append(f'<a class="prev lx-carte lx-carte--touche" href="{rel(page["out"], prev["out"])}" rel="prev"><small>← Précédent · {esc(page_label(prev))}</small><span class="pt">{esc(prev["title"])}</span></a>')
    if nxt:
        out.append(f'<a class="next lx-carte lx-carte--touche" href="{rel(page["out"], nxt["out"])}" rel="next"><small>Suivant · {esc(page_label(nxt))} →</small><span class="pt">{esc(nxt["title"])}</span></a>')
    out.append('</nav>')
    return '\n'.join(out)


def bottom_link(page, target, kind):
    ico = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>' if kind == 'prev' else '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'
    label = 'Précédent' if kind == 'prev' else 'Suivant'
    if not target:
        return f'<a class="lx-touche lx-touche--petite" href="#" aria-disabled="true" tabindex="-1">{ico}{label}</a>'
    return f'<a class="lx-touche lx-touche--petite" href="{rel(page["out"], target["out"])}" rel="{kind}">{ico}{label}</a>'


def shared_links(page):
    """L'accueil, les cours et les pages partagées, dans l'ordre où on les cherche."""
    cours = [(f'{s["slug"]}/index.html', s['short_title']) for s in site['sessions']]
    return [('index.html', 'Accueil')] + cours + [('glossaire.html', 'Glossaire'), ('references.html', 'Bibliographie'),
                                                  (METHODE, 'Méthode et limites'), (ETHIQUE, 'Éthique et confidentialité')]


def nav_items(page, variante='petite'):
    out = []
    for target, label in shared_links(page):
        cur = ' aria-current="page"' if target == page['out'] else ''
        out.append(f'<li><a class="lx-touche lx-touche--{variante}" href="{rel(page["out"], target)}"{cur}>{esc(label)}</a></li>')
    return ''.join(out)


def footer_links(page):
    return nav_items(page, 'sombre')


def render_pagenav(page):
    """Barre de pages, pour un corps qui la demande (marqueur pagenav)."""
    return f'<nav class="pagenav" aria-label="Pages du site"><ul class="links">{nav_items(page)}</ul></nav>'


def habiller(html):
    """Donne aux blocs du corps les classes en relief du socle (vendor/socle/luxe.css)."""
    def classes(m):
        balise, avant, cl = m.group(1), m.group(2), m.group(3).split()
        plus = []
        if 'box' in cl:
            plus = ['lx-creux'] + (['lx-creux--garde'] if {'warn', 'safety'} & set(cl) else [])
        elif 'deep' in cl and balise == 'aside':
            plus = ['lx-creux']
        elif 'card' in cl or 'age' in cl or cl == ['k']:
            plus = ['lx-carte']
        elif 'door' in cl:
            plus = ['lx-carte', 'lx-carte--touche']
        elif 'agebar' in cl:
            plus = ['lx-plateau']
        elif balise == 'a' and cl in (['a1'], ['a2'], ['a3'], ['a4']):
            plus = ['lx-onglet']
        return f'<{balise}{avant}class="{" ".join(cl + plus)}"' if plus else m.group(0)
    html = re.sub(r'<(aside|div|a|section|nav)\b([^>]*?\s)class="([^"]*)"', classes, html)
    # les images d'une suite d'étapes sont posées dans une niche
    return re.sub(r'<ol class="steps steps-img">.*?</ol>', lambda m: m.group(0).replace('<img ', '<img class="lx-niche lx-niche--petite" '), html, flags=re.S)


def title_tag(page):
    parts = [page['title']]
    if page['session'] and page['type'] != 'session-index':
        parts.append(page['session']['short_title'])
    if page['type'] != 'hub':
        parts.append(S['title'])
    return ' · '.join(parts)


def fix_heading_order(html_fragment):
    """Aucun saut de niveau de titre (h2 -> h4) : un titre trop profond est remonté au niveau suivant du précédent."""
    state = {'prev': 1}

    def sub(m):
        level = int(m.group(1))
        if level > state['prev'] + 1:
            level = state['prev'] + 1
        state['prev'] = level
        return f'<h{level}{m.group(2)}>{m.group(3)}</h{level}>'
    return re.sub(r'<h([1-6])\b([^>]*)>(.*?)</h\1>', sub, html_fragment, flags=re.S)


def wrap(page, content, refs_used, gloss_used):
    content = serrer_points(habiller(fix_heading_order(content)))
    if page['type'] == 'page':
        content = intro_au_telephone(content)
    elif page['type'] == 'module':
        content = content.replace('class="box safety lx-creux', 'class="box safety safety--tete lx-creux', 1)
    root = root_prefix(page['out'])
    body_class = f'luxe page-{page["type"]}' + ('' if page['session'] else ' no-rail') + (' has-margin' if page['type'] in ('module', 'page') else '')
    head = fill(read(SHELL / 'head.html'), {
        'slug': page['slug'], 'session': page['session']['slug'] if page['session'] else '', 'type': page['type'],
        'title_tag': esc(title_tag(page)), 'description': esc(page['description']), 'author_short': esc(S['author_short']),
        'canonical': S['base_url'] + '/' + ('' if page['out'] == 'index.html' else page['out']), 'site_title': esc(S['title']),
        'theme_light': S['theme_color_light'], 'theme_dark': S['theme_color_dark'], 'root': root, 'build_id': BUILD_ID, 'body_class': body_class,
    })
    header = fill(read(SHELL / 'header.html'), {'root': root, 'site_title': esc(S['title']), 'site_short': esc(S['short_title']), 'brand_sub': esc(page['session']['short_title'] if page['session'] else 'Outils pédagogiques'),
                                             'menu_label': 'Plan du cours' if page['session'] else 'Menu du site', 'menu_texte': 'Plan' if page['session'] else 'Menu', 'barre_links': site_links(page, BARRE),
                                             'retour': render_retour(page), 'accueil_cur': ' aria-current="page"' if page['type'] == 'hub' else ''})
    refs_json = json.dumps({k: {'apa': r['apa7'], 'url': r.get('url', ''), 'short': short_cite(r)} for k, r in refs_used.items()}, ensure_ascii=False)
    def gloss_source(g):
        src = dict(g.get('source') or {})
        r = REFS_BY_KEY.get(src.get('refId'))
        if r:
            src['citation'] = short_cite(r)
            src['refId'] = r['key']
        return src

    gloss_json = json.dumps({gid: {'terme': GLOSS_BY_ID[gid]['terme'], 'categorie': GLOSS_BY_ID[gid].get('categorie', ''), 'court': GLOSS_BY_ID[gid]['court'], 'long': GLOSS_BY_ID[gid].get('long', ''),
                                   'source': gloss_source(GLOSS_BY_ID[gid]), 'liens': GLOSS_BY_ID[gid].get('liens', []), 'voirAussi': GLOSS_BY_ID[gid].get('voirAussi', [])}
                             for gid in gloss_used if gid in GLOSS_BY_ID}, ensure_ascii=False)
    footer = fill(read(SHELL / 'footer.html'), {
        'author': esc(S['author']), 'license_url': S['license']['url'], 'license_name': S['license']['name'], 'footer_links': footer_links(page),
        'repo_url': S['repo_url'], 'build_id': BUILD_ID, 'root': root,
        'bottom_prev': bottom_link(page, page.get('_prev'), 'prev'), 'bottom_next': bottom_link(page, page.get('_next'), 'next'),
        'ev_json': (json.dumps(NIVEAUX, ensure_ascii=False) if 'class="ev ev-' in content else '{}').replace('</', '<\/'),
        'methode_url': root + METHODE,
        'refs_json': refs_json.replace('</', '<\\/'), 'gloss_json': gloss_json.replace('</', '<\\/'),
    })
    main = ['<main id="main" class="main">', f'<article class="page{" has-margin" if page["type"] in ("module", "page") else ""}{" page--wide" if page["type"] in ("glossaire", "references", "session-index", "hub") else ""}">', content, '</article>', render_pager(page), '</main>']
    return head + header + render_rail(page) + '\n'.join(main) + footer


# ------------------------------------------------------------------ pages générées : glossaire, bibliographie
def render_glossary_page(page, term_usage):
    root = root_prefix(page['out'])
    intro = read(page['body']) if page['body'].exists() else ''
    entries = sorted(GLOSS, key=lambda g: strip_accents(g['terme']).lower())
    letters = OrderedDict()
    for g in entries:
        first = strip_accents(g['terme'])[0].upper()
        letters.setdefault(first, []).append(g)
    all_letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
    out = [f'<header class="mhead"><p class="kicker">{esc(S["title"])}</p><h1>Glossaire</h1><p class="lead">{esc(page["description"])}</p></header>',
           intro,
           '<nav class="gl-nav lx-plateau" aria-label="Lettres">' + ''.join(f'<a class="lx-onglet" href="#lettre-{L}">{L}</a>' if L in letters else f'<span class="off" aria-hidden="true">{L}</span>' for L in all_letters) + '</nav>']
    if not GLOSS:
        out.append('<p class="muted">Le glossaire est en cours de constitution.</p>')
    for L, items in letters.items():
        out.append(f'<h2 class="gl-letter" id="lettre-{L}">{L}</h2>')
        for g in items:
            src = g.get('source') or {}
            src_html = ''
            if src.get('refId') and src['refId'] in REFS_BY_KEY:
                r = REFS_BY_KEY[src['refId']]
                src_html = f'<p class="src small">Source : <a class="cite" href="{root}references.html#ref-{esc(r["key"])}" data-ref="{esc(r["key"])}">{esc(short_cite(r))}</a></p>'
            elif src.get('texte'):
                src_html = f'<p class="src small">Source : {src["texte"]}</p>'
            links = ''.join(f'<a href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])}</a>' for l in g.get('liens', []))
            also = ''
            if g.get('voirAussi'):
                also = '<p class="also">Voir aussi : ' + ', '.join(f'<a href="#{esc(v)}">{esc(GLOSS_BY_ID[v]["terme"])}</a>' for v in g['voirAussi'] if v in GLOSS_BY_ID) + '</p>'
            used = ''
            if term_usage.get(g['id']):
                refs = sorted(term_usage[g['id']], key=lambda t: t[0])
                used = '<p class="used">Utilisé dans : ' + ' · '.join(f'<a href="{rel(page["out"], o)}#{hid}">{esc(lbl)}</a>' for o, lbl, hid in refs) + '</p>'
            cat = f'<span class="cat">{esc(g["categorie"])}</span>' if g.get('categorie') else ''
            variants = f'<p class="small muted">Aussi : {esc(", ".join(g["variantes"]))}</p>' if g.get('variantes') else ''
            out.append(f'<article class="gl-entry" id="{esc(g["id"])}">{cat}<h3>{esc(g["terme"])}</h3><p class="short">{esc(g["court"])}</p>{g.get("long", "")}{variants}{src_html}<div class="ext">{links}</div>{also}{used}</article>')
    refs_used = OrderedDict()
    for g in GLOSS:
        src = g.get('source') or {}
        if src.get('refId') in REFS_BY_KEY:
            refs_used[src['refId']] = REFS_BY_KEY[src['refId']]
    return '\n'.join(out), refs_used


def render_references_page(page, ref_usage):
    intro = read(page['body']) if page['body'].exists() else ''
    types = OrderedDict()
    for r in REFS:
        types.setdefault(r.get('type', 'autre'), 0)
        types[r.get('type', 'autre')] += 1
    chips = '<ul class="chips" data-ref-filter><li><button type="button" class="chip lx-touche lx-touche--petite" data-type="" aria-pressed="true">Toutes (' + str(len(REFS)) + ')</button></li>' + ''.join(
        f'<li><button type="button" class="chip lx-touche lx-touche--petite" data-type="{esc(t)}" aria-pressed="false">{esc(t)} ({n})</button></li>' for t, n in sorted(types.items())) + '</ul>'
    out = [f'<header class="mhead"><p class="kicker">{esc(S["title"])}</p><h1>Bibliographie</h1><p class="lead">{esc(page["description"])}</p></header>',
           intro, f'<p class="small">{len(REFS)} références.</p>', chips,
           '<div class="search" id="refsearch"><input class="lx-champ" type="search" id="refq" placeholder="Filtrer par auteur, année, titre…" aria-label="Filtrer la bibliographie" autocomplete="off"></div>',
           '<ol class="reflist" id="reflist">']
    for r in sorted(REFS, key=lambda r: strip_accents(strip_tags(r['apa7'])).lower()):
        cited = ''
        if ref_usage.get(r['key']):
            cited = '<span class="cited">Cité dans : ' + ' · '.join(f'<a href="{rel(page["out"], o)}#ref-{esc(r["key"])}">{esc(lbl)}</a>' for o, lbl in sorted(ref_usage[r['key']])) + '</span>'
        ver = ''   # la date de vérification est une information de fabrication : le lecteur ouvre le lien lui-même
        li = render_ref_li(r, cited + ver)
        li = li.replace('<li ', f'<li data-type="{esc(r.get("type", "autre"))}" data-search="{esc(strip_accents(strip_tags(r["apa7"])).lower())}" ', 1)
        out.append(li)
    out.append('</ol>')
    return '\n'.join(out)


def render_session_toc(sess, page, visited_attr=True):
    out = ['<ol class="toc-steps">']
    for st in sess['steps']:
        out.append(f'<li class="toc-step lx-carte" id="etape-{st["key"].lower()}"><div class="st"><span class="step-key lx-medaillon">{esc(st["key"])}</span><h3>{esc(st["title"])}</h3></div><ol>')
        for slug in st['modules']:
            m = next(p for p in sess['_seq'] if p['slug'] == slug)
            out.append(f'<li><a href="{rel(page["out"], m["out"])}" data-page="{esc(m["out"])}"><span class="n">{m["num"]}</span><span class="tt">{esc(m["title"])}<span class="td">{esc(m["description"])}</span></span></a></li>')
        out.append('</ol></li>')
    out.append('</ol>')
    return '\n'.join(out)


def render_vignette(nom):
    """Détail d'une scène peinte sur la carte d'un cours, décoratif. Sans image, la carte se dessine sans."""
    if nom and (ROOT / 'assets' / 'img' / f'{nom}.webp').exists():
        return (f'<span class="vignette" aria-hidden="true">'
                f'<img src="assets/img/{nom}.webp" width="640" height="360" alt="" decoding="async"></span>')
    return ''


def render_course_cards(page):
    out = ['<div class="courses">']
    for sess in site['sessions']:
        out.append(f'<a class="session-card plain lx-carte lx-carte--touche" href="{rel(page["out"], sess["slug"] + "/index.html")}">{render_vignette(sess.get("vignette"))}'
                   f'<h2 id="cours-{esc(sess["slug"])}">{esc(sess["title"])}</h2><p>{esc(sess["card"])}</p>'
                   f'<span class="meta"><span>{nombre(len(sess["_modules"]), "module")}</span><span class="go"><span class="go-mot">Ouvrir </span><span aria-hidden="true">→</span></span></span></a>')
    out.append('</div>')
    return '\n'.join(out)


# ------------------------------------------------------------------ anciennes adresses
def render_redirections(rendered):
    """Une petite page à chaque ancienne adresse : hors du sitemap et de la recherche."""
    pages = {}
    par_out = {p['out']: p for p in ALL_PAGES}
    tpl = read(SHELL / 'redirection.html')
    for ancienne, regle in site.get('redirections', {}).items():
        cibles = [(None, regle['vers'])] + list(regle.get('ancres', {}).items())
        for ancre, cible in cibles:
            if cible not in par_out:
                err(f'redirection {ancienne} : page inconnue « {cible} »')
            elif ancre and f'id="{ancre}"' not in rendered.get(cible, ''):
                err(f'redirection {ancienne} : ancre « {ancre} » absente de {cible}')
        if ancienne in par_out:
            err(f'redirection {ancienne} : une page existe déjà à cette adresse')
        if any(c not in par_out for _, c in cibles):
            continue
        vers = regle['vers']
        autres = list(dict.fromkeys(c for _, c in cibles[1:] if c != vers))
        pages[ancienne] = fill(tpl, {
            'url': rel(ancienne, vers), 'titre': esc(par_out[vers]['title']), 'canonical': S['base_url'] + '/' + vers,
            'ancres': esc(json.dumps({a: rel(ancienne, c) for a, c in cibles[1:]})),
            'autres': ''.join(f'<a class="lx-touche lx-touche--petite" href="{rel(ancienne, c)}">{esc(par_out[c]["title"])}</a>' for c in autres),
            'site_title': esc(S['title']), 'root': root_prefix(ancienne), 'build_id': BUILD_ID})
    return pages


# ------------------------------------------------------------------ index de recherche
BLOCK_TAGS = {'p', 'li', 'td', 'th', 'dt', 'dd', 'h2', 'h3', 'h4', 'figcaption', 'blockquote'}


def index_page(page, content, index):
    toks = TAG_RE.findall(content)
    stack = []
    cur_sec = ('', page['title'])
    buf = None
    depth_skip = 0
    for tok in toks:
        if tok.startswith('<!--'):
            continue
        if tok.startswith('<'):
            name = tag_name(tok)
            if tok.startswith('</'):
                if stack and stack[-1][0] == name and stack[-1][1]:
                    txt = re.sub(r'\s+', ' ', htmlmod.unescape(buf or '')).strip()
                    if len(txt) > 20:
                        index.append({'p': page['out'], 't': page['title'], 'c': page['session']['short_title'] if page.get('session') else '', 's': cur_sec[0], 'sh': cur_sec[1], 'x': txt[:600]})
                    buf = None
                if stack and stack[-1][0] == name:
                    if stack[-1][2]:
                        depth_skip -= 1
                    stack.pop()
                continue
            if name == 'h2':
                cur_sec = (tag_attr(tok, 'id') or '', '')
            skip = name in ('script', 'style', 'svg', 'nav', 'button') or 'class="refs"' in tok or 'class="quiz"' in tok
            self_closing = tok.endswith('/>') or name in VOID
            if not self_closing:
                is_block = name in BLOCK_TAGS and buf is None and not depth_skip
                stack.append((name, is_block, skip))
                if skip:
                    depth_skip += 1
                if is_block:
                    buf = ''
            continue
        if buf is not None and not depth_skip:
            buf += tok
            if cur_sec[1] == '' and stack and stack[-1][0] == 'h2':
                cur_sec = (cur_sec[0], htmlmod.unescape(tok).strip())


def group_index(flat):
    """Regroupe l'index plat par page puis par section (p, t, s, sh ne sont plus répétés à chaque bloc)."""
    pages = []
    for it in flat:
        if not pages or pages[-1]['p'] != it['p']:
            pages.append({'p': it['p'], 't': it['t'], 'c': it['c'], 'secs': []})
        secs = pages[-1]['secs']
        if not secs or secs[-1]['s'] != it['s'] or secs[-1]['sh'] != it['sh']:
            secs.append({'s': it['s'], 'sh': it['sh'], 'x': []})
        secs[-1]['x'].append(it['x'])
    return pages


# ------------------------------------------------------------------ construction
ALL_PAGES = build_page_list()


def main():
    print(f'Build {BUILD_ID}' + (' (lenient)' if LENIENT else '') + (' (check)' if CHECK else ''))
    term_usage = defaultdict(set)
    ref_usage = defaultdict(set)
    search_index = []
    rendered = {}
    generated_outs = []

    # 1) corps des pages de session et hub
    for page in ALL_PAGES:
        if page['type'] in ('glossaire', 'references'):
            continue
        if not page['body'].exists():
            err(f'{page["out"]} : corps introuvable ({page["body"].relative_to(ROOT)})')
            body = f'<header class="mhead"><h1>{esc(page["title"])}</h1><p class="lead">{esc(page["description"])}</p></header><p class="muted">Page en cours de rédaction.</p>'
        else:
            body = read(page['body'])
        body = expand_markers(body, page)
        if page['type'] == 'hub':
            body = body.replace('<!-- courses -->', render_course_cards(page))
        if page['type'] == 'session-index':
            body = body.replace('<!-- session-toc -->', render_session_toc(page['session'], page))
        validate_body(page, body)
        body, refs_used = expand_citations(body, page)
        body, gloss_used = link_terms(body, page)
        h2s = collect_h2(body, page)
        page['_h2s'] = h2s
        if refs_used:
            body += '\n' + render_refs_section(refs_used).replace('__REFS__', rel(page['out'], 'references.html'))
        label = page['short'] if page['type'] == 'module' else page['title']
        for gid, sec in gloss_used.items():
            hid = h2s[sec - 1][0] if 0 < sec <= len(h2s) else ''
            term_usage[gid].add((page['out'], label, hid))
        for k in refs_used:
            ref_usage[k].add((page['out'], label))
        index_page(page, body, search_index)
        rendered[page['out']] = wrap(page, body, refs_used, gloss_used)
        generated_outs.append(page['out'])

    # 2) glossaire et bibliographie
    for page in ALL_PAGES:
        if page['type'] == 'glossaire':
            body, refs_used = render_glossary_page(page, term_usage)
            page['_h2s'] = []
            rendered[page['out']] = wrap(page, body, refs_used, {})
        elif page['type'] == 'references':
            body = render_references_page(page, ref_usage)
            page['_h2s'] = []
            rendered[page['out']] = wrap(page, body, OrderedDict(), {})
        else:
            continue
        index_page(page, body, search_index)
        generated_outs.append(page['out'])

    # 3) validations globales
    for g in GLOSS:
        if not (g.get('source') or {}).get('refId') and not (g.get('source') or {}).get('texte'):
            err(f'glossaire : « {g["terme"]} » sans source')
        if not g.get('liens'):
            err(f'glossaire : « {g["terme"]} » sans lien externe')
        if len(g.get('court', '')) > 220:
            err(f'glossaire : définition courte trop longue pour « {g["terme"]} » ({len(g["court"])} caractères)')
    for r in REFS:
        if not r.get('url'):
            err(f'références : « {r["key"]} » sans URL')
    renvois = render_redirections(rendered)

    if errors:
        print('\nERREURS :')
        for e in errors:
            print('  ✗', e)
        print(f'\n{len(errors)} erreur(s). Build interrompu (utilisez --lenient pour forcer pendant la rédaction).')
        sys.exit(1)

    # 4) écriture
    changed = 0
    for out, html in {**rendered, **renvois}.items():
        changed += write_if_changed(ROOT / out, insecables(html))
    css = '\n\n'.join(read(SRC / 'css' / n) for n in CSS_ORDER if (SRC / 'css' / n).exists())
    # la version est lisible depuis la page : de quoi détecter une feuille périmée servie par un cache
    entete_css = f'/* généré par scripts/build.py {BUILD_ID} : modifier src/css/ */\n:root {{ --build: "{BUILD_ID}"; }}\n'
    css += '\n@media screen {\n' + ''.join(f'  figure.fig .fig-box > svg.fw{w} {{ min-width: {w}px; }}\n' for w in sorted(LARGEURS_FIGURES)) + '}\n'
    changed += write_if_changed(ROOT / 'assets' / 'css' / 'styles.css', entete_css + css)
    changed += write_if_changed(ROOT / 'assets' / 'css' / 'page-simple.css', read(SRC / 'css' / 'page-simple.css'))
    for js in (SRC / 'js').glob('*.js'):
        changed += write_if_changed(ROOT / 'assets' / 'js' / js.name, read(js))
    changed += write_if_changed(DATA / 'search-index.json', json.dumps(group_index(search_index), ensure_ascii=False, separators=(',', ':')))
    urls = ''.join(f'<url><loc>{S["base_url"]}/{"" if o == "index.html" else o}</loc><lastmod>{TODAY}</lastmod></url>' for o in generated_outs)
    changed += write_if_changed(ROOT / 'sitemap.xml', f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n')
    changed += write_if_changed(ROOT / 'robots.txt', f'User-agent: *\nAllow: /\nSitemap: {S["base_url"]}/sitemap.xml\n')
    changed += write_if_changed(ROOT / '.nojekyll', '')
    # pages spéciales
    off = read(SHELL / 'offline.html')
    liens = ''.join(f'<li><a href="{S["base_path"]}{t}">{esc(n)}</a></li>' for t, n in BARRE)
    off = off.replace('{{barre_links}}', liens).replace('{{site_short}}', esc(S['short_title']))
    changed += write_if_changed(ROOT / 'hors-ligne.html', insecables(fill(off, {'build_id': BUILD_ID, 'title': 'Hors ligne', 'site_title': esc(S['title']), 'heading': 'Vous êtes hors ligne', 'text': 'Cette page n\'a pas encore été enregistrée sur votre appareil. Les pages déjà consultées restent disponibles ; reconnectez-vous pour ouvrir celle-ci, ou rendez tout le site disponible hors ligne depuis les réglages.', 'base_path': S['base_path'], 'author': esc(S['author'])})))
    changed += write_if_changed(ROOT / '404.html', insecables(fill(off, {'build_id': BUILD_ID, 'title': 'Page introuvable', 'site_title': esc(S['title']), 'heading': 'Page introuvable', 'text': 'L\'adresse demandée n\'existe pas ou a changé. Utilisez les liens ci-dessous ou la recherche du site.', 'base_path': S['base_path'], 'author': esc(S['author'])})))
    # service worker
    # Les pages demandent la feuille et les modules avec « ?v=BUILD_ID » : on pré-cache exactement
    # ces URL, sinon une première visite hors ligne les chercherait sous une adresse absente du cache.
    precache = ['./', 'index.html', 'hors-ligne.html', f'assets/css/styles.css?v={BUILD_ID}', f'assets/css/page-simple.css?v={BUILD_ID}', 'manifest.webmanifest', 'data/search-index.json', 'assets/icons/favicon.svg'] + \
               [f'assets/js/{p.name}?v={BUILD_ID}' for p in sorted((SRC / 'js').glob('*.js'))] + \
               [f'vendor/socle/{n}?v={BUILD_ID}' for n in SOCLE_CSS + ['barre.js', 'naviguer.js']] + [f'vendor/socle/polices/{p.name}' for p in sorted((ROOT / 'vendor' / 'socle' / 'polices').glob('*.woff2'))]
    precache += [o for o in generated_outs if o.endswith('index.html') or o in ('glossaire.html', 'references.html')]
    precache = list(dict.fromkeys(precache))  # Cache.addAll() refuse les doublons : dédoublonner en gardant l'ordre
    all_pages = [o for o in generated_outs if o not in precache] + list(renvois)
    # les images des pages suivent quand on rend tout le site disponible hors ligne
    all_pages += [f'assets/img/{p.name}' for p in sorted((ROOT / 'assets' / 'img').glob('*.webp'))]
    sw = read(SRC / 'sw.template.js').replace('__BUILD_ID__', BUILD_ID).replace('__PRECACHE__', json.dumps(precache)).replace('__ALL_PAGES__', json.dumps(all_pages))
    changed += write_if_changed(ROOT / 'sw.js', sw)
    total_kb = sum((ROOT / o).stat().st_size for o in all_pages if (ROOT / o).exists()) // 1024
    if warnings:
        print('\nAvertissements :')
        for w in warnings:
            print('  !', w)
    print(f'\n{len(rendered)} pages, {len(renvois)} renvois, {len(search_index)} blocs indexés, {len(GLOSS)} termes, {len(REFS)} références ; pré-chargement complet ≈ {total_kb} Ko ; {changed} fichier(s) modifié(s).')


if __name__ == '__main__':
    main()
