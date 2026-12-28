/* Définition courte au survol ou au focus, définition complète au clic ou au toucher. */
const $ = (s, c = document) => c.querySelector(s);
const $$ = (s, c = document) => Array.from(c.querySelectorAll(s));
// Le premier clic peut arriver pendant que le navigateur reçoit encore la fin de la page.
// L’élément suivant garantit que le bloc JSON a été reçu en entier.
const donneesPretes = () => $('#gloss-data')?.nextElementSibling;
if (!donneesPretes() && document.readyState === 'loading') {
  await new Promise((resolve) => {
    const pret = () => {
      lectureHTML.disconnect();
      document.removeEventListener('DOMContentLoaded', pret);
      resolve();
    };
    const lectureHTML = new MutationObserver(() => { if (donneesPretes()) pret(); });
    lectureHTML.observe(document.documentElement, { childList: true, subtree: true });
    document.addEventListener('DOMContentLoaded', pret, { once: true });
  });
}
const island = $('#gloss-data');
const DATA = island ? JSON.parse(island.textContent || '{}') : {};
const sheet = $('#sheet');
const contenu = $('.sheet-content');
const termes = $$('a.term');
const coarse = matchMedia('(pointer: coarse)').matches;
const HISTOIRE = 'peaGlossaire';
const REPRISE = 'peaGlossaireRetour';
let tip = null;
let tipFor = null;
let sheetOpener = null;
let retourEnCours = false;
let destination = null;
let debordement = '';
let muet = false;                       // le curseur revient au mot sans rouvrir sa bulle

/* ---------- infobulle ---------- */
function hideTip() { if (tip) { tip.remove(); tip = null; } if (tipFor) { tipFor.classList.remove('is-open'); tipFor.removeAttribute('aria-describedby'); tipFor = null; } }
function showTip(el) {
  hideTip();
  const def = el.dataset.def;
  if (!def) return;
  tip = document.createElement('div');
  tip.className = 'tip lx-carte'; tip.id = 'tip'; tip.setAttribute('role', 'tooltip');
  const t = document.createElement('span'); t.className = 'tt'; t.textContent = (DATA[el.dataset.term] && DATA[el.dataset.term].terme) || el.textContent;
  const d = document.createElement('span'); d.textContent = def;
  tip.append(t, d);
  document.body.appendChild(tip);
  el.setAttribute('aria-describedby', 'tip');
  el.classList.add('is-open');
  tipFor = el;
  tip.addEventListener('mouseleave', (e) => {
    if (e.relatedTarget !== el && !el.matches(':focus-visible')) hideTip();
  });
  const r = el.getBoundingClientRect();
  const w = tip.offsetWidth; const h = tip.offsetHeight;
  let left = r.left + window.scrollX;
  const maxLeft = window.scrollX + document.documentElement.clientWidth - w - 8;
  if (left > maxLeft) left = Math.max(8, maxLeft);
  const above = r.bottom + h + 12 > window.innerHeight && r.top - h - 8 > 60;
  tip.style.left = left + 'px';
  tip.style.top = (above ? r.top + window.scrollY - h - 6 : r.bottom + window.scrollY + 6) + 'px';
}

/* ---------- panneau ---------- */
function renderEntry(id) {
  const g = DATA[id];
  const body = $('#sheetBody');
  const foot = $('#sheetFoot');
  body.innerHTML = '';
  foot.innerHTML = '';
  const h = document.createElement('h2'); h.id = 'sheetTitle'; h.tabIndex = -1; h.textContent = g.terme;
  body.appendChild(h);
  if (g.categorie) { const c = document.createElement('p'); c.className = 'small muted'; c.textContent = g.categorie; body.appendChild(c); }
  const s = document.createElement('p'); s.className = 'short'; s.style.fontWeight = '600'; s.textContent = g.court; body.appendChild(s);
  if (g.long) { const l = document.createElement('div'); l.innerHTML = g.long; body.appendChild(l); }
  if (g.source && (g.source.citation || g.source.texte)) {
    const src = document.createElement('p'); src.className = 'src';
    src.textContent = 'Source : ' + (g.source.citation || g.source.texte);
    if (g.source.refId) { const a = document.createElement('a'); a.href = rootPath() + 'references.html#ref-' + g.source.refId; a.textContent = ' (voir la référence)'; src.appendChild(a); }
    body.appendChild(src);
  }
  const associes = (g.voirAussi || []).filter((v) => DATA[v]);
  if (associes.length) {
    const p = document.createElement('p'); p.className = 'small'; p.textContent = 'Voir aussi : ';
    associes.forEach((v, i) => {
      const b = document.createElement('a'); b.href = rootPath() + 'glossaire.html#' + v; b.textContent = DATA[v].terme;
      b.addEventListener('click', (e) => {
        if (!clicSimple(e)) return;
        e.preventDefault();
        renderEntry(v);
        rejoindreTitre();
      });
      if (i) p.appendChild(document.createTextNode(', '));
      p.appendChild(b);
    });
    body.appendChild(p);
  }
  (g.liens || []).forEach((l) => { const a = document.createElement('a'); a.href = l.url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = l.label; foot.appendChild(a); });
  const full = document.createElement('a'); full.href = rootPath() + 'glossaire.html#' + id; full.textContent = 'Ouvrir la page glossaire';
  foot.appendChild(full);
}
function rootPath() { const q = $('#q'); return (q && q.dataset.root) || ''; }
const clicSimple = (e) => !e.defaultPrevented && e.button === 0 && !e.ctrlKey && !e.metaKey && !e.shiftKey && !e.altKey;
function rejoindreTitre() {
  contenu.scrollTop = 0;
  $('#sheetTitle').focus({ preventScroll: true });
}
function openSheet(el) {
  hideTip();
  sheetOpener = el;
  renderEntry(el.dataset.term);
  muet = true;
  el.focus({ preventScroll: true });
  sheet.showModal();
  muet = false;
  debordement = document.body.style.overflow;
  document.body.style.overflow = 'hidden';
  rejoindreTitre();
}
export function ouvrirTerme(el) {
  if (!sheet?.showModal || !contenu || !DATA[el.dataset.term]) return false;
  if (sheet.open) return true;
  // Une entrée à la même adresse permet au bouton Retour de fermer la définition.
  try { history.pushState({ ...history.state, [HISTOIRE]: termes.indexOf(el) }, ''); }
  catch { /* le dialogue reste utilisable quand l’historique est indisponible */ }
  openSheet(el);
  return true;
}
function finirFermeture() {
  if (!sheet.open) return;
  const opener = sheetOpener;
  const vers = destination;
  const place = { index: termes.indexOf(opener), haut: opener.getBoundingClientRect().top };
  sheetOpener = null;
  destination = null;
  retourEnCours = false;
  document.body.style.overflow = debordement;
  muet = true;
  sheet.close();
  opener.focus({ preventScroll: true });
  muet = false;
  if (vers) {
    try { history.replaceState({ ...history.state, [REPRISE]: place }, ''); }
    catch { /* le navigateur conserve sa reprise habituelle */ }
    location.assign(vers);
    return;
  }
  opener.classList.add('flash');
  setTimeout(() => opener.classList.remove('flash'), 1300);
}
function closeSheet(vers = null) {
  if (!sheet.open || retourEnCours) return;
  destination = vers;
  if (!Number.isInteger(history.state?.[HISTOIRE])) {
    finirFermeture();
    return;
  }
  retourEnCours = true;
  history.back();
}

if (sheet?.showModal) {
  $('#sheetx').addEventListener('click', () => closeSheet());
  sheet.addEventListener('cancel', (e) => { e.preventDefault(); closeSheet(); });
  sheet.addEventListener('keydown', (e) => {
    if (e.key !== 'Tab') return;
    const cibles = $$('button:enabled, a[href], [tabindex="0"]', sheet).filter((el) => el.getClientRects().length);
    const premiere = cibles[0];
    const derniere = cibles.at(-1);
    const focus = document.activeElement;
    if (e.shiftKey && (focus === premiere || focus === $('#sheetTitle'))) {
      e.preventDefault();
      derniere?.focus();
    } else if (!e.shiftKey && focus === derniere) {
      e.preventDefault();
      premiere?.focus();
    }
  });
  sheet.addEventListener('click', (e) => {
    if (!clicSimple(e)) return;
    if (e.target === sheet) {
      const r = sheet.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeSheet();
      return;
    }
    const a = e.target.closest('a[href]');
    if (!a || a.target || a.hasAttribute('download')) return;
    e.preventDefault();
    closeSheet(a.href);
  });
  window.addEventListener('popstate', () => {
    const el = termes[history.state?.[HISTOIRE]];
    if (el && !sheet.open) openSheet(el);
    else if (!el && sheet.open) finirFermeture();
  });
}

function reprendreApresGlossaire() {
  const etat = history.state;
  const place = etat?.[REPRISE];
  if (!place) return;
  const el = termes[place.index];
  delete etat[REPRISE];
  history.replaceState(etat, '');
  if (!el || (document.activeElement !== document.body && document.activeElement !== el)) return;
  const retrouver = () => {
    window.scrollBy({ top: el.getBoundingClientRect().top - place.haut, behavior: 'instant' });
    muet = true;
    el.focus({ preventScroll: true });
    muet = false;
  };
  retrouver();
  if (document.fonts.status !== 'loading') return;
  const attente = new AbortController();
  const interrompre = () => attente.abort();
  for (const geste of ['pointerdown', 'wheel', 'touchstart', 'keydown', 'focusin']) {
    document.addEventListener(geste, interrompre, { capture: true, passive: true, signal: attente.signal });
  }
  document.fonts.ready.then(() => {
    if (attente.signal.aborted) return;
    attente.abort();
    retrouver();
  });
}
window.addEventListener('pageshow', (e) => { if (e.persisted) reprendreApresGlossaire(); });
if (performance.getEntriesByType('navigation')[0]?.type === 'back_forward') reprendreApresGlossaire();

/* ---------- événements sur les termes ---------- */
document.addEventListener('mouseover', (e) => { if (coarse) return; const el = e.target.closest('a.term'); if (el && el !== tipFor) showTip(el); });
document.addEventListener('mouseout', (e) => { if (coarse) return; const el = e.target.closest('a.term'); if (el && !(e.relatedTarget && (e.relatedTarget.closest('#tip') || e.relatedTarget === el))) setTimeout(() => { if (tip && !tip.matches(':hover') && tipFor === el && !el.matches(':hover, :focus-visible')) hideTip(); }, 120); });
document.addEventListener('focusin', (e) => { const el = e.target.closest('a.term'); if (el) { if (!muet && (!coarse || el.matches(':focus-visible'))) showTip(el); } else hideTip(); });
document.addEventListener('click', (e) => {
  if (!e.target.closest('a.term, #tip')) hideTip();
});
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') hideTip(); });
window.addEventListener('resize', hideTip);


// Un rechargement sur l’entrée d’historique de la feuille retrouve la même définition.
const motOuvert = termes[history.state?.[HISTOIRE]];
if (motOuvert && sheet?.showModal && contenu) openSheet(motOuvert);
else if (document.activeElement?.matches('a.term:focus-visible')) showTip(document.activeElement);
