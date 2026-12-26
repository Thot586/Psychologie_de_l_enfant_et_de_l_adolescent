/* figview.js : voir une figure en plein écran, la grossir et s'y déplacer.

   Le dessin est un SVG ou une mise en page HTML : l'un et l'autre s'agrandissent sans flou.
   On clone la figure sans la déplacer : la page garde la sienne pendant l'affichage.
   Fermeture : le bouton, Échap, ou le bouton retour d'Android. L'ouverture pose une entrée
   d'historique, comme le panneau du glossaire, pour que le geste habituel referme la vue. */

const PALIERS = [1, 1.5, 2, 3, 4, 6];
const MIN = PALIERS[0];
const MAX = PALIERS[PALIERS.length - 1];
let vue = null;
let etat = null;

function construire() {
  const d = document.createElement('div');
  d.className = 'figview';
  d.hidden = true;
  d.setAttribute('role', 'dialog');
  d.setAttribute('aria-modal', 'true');
  d.setAttribute('aria-label', 'Figure en plein écran');
  d.innerHTML = `<div class="fv-bar">
      <p class="fv-title" id="fv-title"></p>
      <button type="button" class="fv-moins lx-touche lx-touche--petite" aria-label="Réduire">−</button>
      <span class="fv-niveau" aria-live="polite"></span>
      <button type="button" class="fv-plus lx-touche lx-touche--petite" aria-label="Grossir">+</button>
      <button type="button" class="fv-close lx-touche lx-touche--petite" aria-label="Fermer le plein écran">✕</button>
    </div>
    <div class="fv-stage" tabindex="0"><p class="fv-astuce" hidden>Tournez votre téléphone : cette figure est plus large que haute.</p></div>
    <p class="fv-note"></p>`;
  d.setAttribute('aria-labelledby', 'fv-title');
  document.body.appendChild(d);
  d.querySelector('.fv-close').addEventListener('click', fermer);
  d.querySelector('.fv-plus').addEventListener('click', () => zoom(1));
  d.querySelector('.fv-moins').addEventListener('click', () => zoom(-1));
  d.addEventListener('click', (e) => { if (e.target === d) fermer(); });
  return d;
}

function peindre() {
  const ajuste = etat.z <= MIN + 0.001;
  vue.style.setProperty('--fv-z', etat.z);
  vue.classList.toggle('fv-fit', ajuste);   // au repos la figure entière est visible, hauteur comprise
  vue.querySelector('.fv-niveau').textContent = ajuste && !vue.classList.contains('fv-html') ? 'entière' : `${Math.round(etat.z * 100)} %`;
  vue.querySelector('.fv-moins').disabled = ajuste;
  vue.querySelector('.fv-plus').disabled = etat.z >= MAX - 0.001;
  vue.querySelector('.fv-stage').style.cursor = ajuste ? 'zoom-in' : 'grab';
}

function poser(z, ancre) {
  z = Math.min(MAX, Math.max(MIN, z));
  if (Math.abs(z - etat.z) < 0.001) return;
  const scene = vue.querySelector('.fv-stage');
  // on garde sous les yeux le point visé : sa position relative dans le contenu ne bouge pas
  const r = scene.getBoundingClientRect();
  const cx = ancre ? ancre.x - r.left : r.width / 2;
  const cy = ancre ? ancre.y - r.top : r.height / 2;
  const px = (scene.scrollLeft + cx) / Math.max(1, scene.scrollWidth);
  const py = (scene.scrollTop + cy) / Math.max(1, scene.scrollHeight);
  etat.z = z;
  peindre();
  requestAnimationFrame(() => {
    scene.scrollLeft = px * scene.scrollWidth - cx;
    scene.scrollTop = py * scene.scrollHeight - cy;
  });
}

// les boutons avancent d'un palier ; le pincement, lui, est continu
function zoom(sens, ancre) {
  const suivant = sens > 0 ? PALIERS.find((p) => p > etat.z + 0.001) : [...PALIERS].reverse().find((p) => p < etat.z - 0.001);
  poser(suivant === undefined ? (sens > 0 ? MAX : MIN) : suivant, ancre);
}

function clavier(e) {
  if (!vue || vue.hidden) return;
  if (e.key === 'Escape') { e.preventDefault(); fermer(); }
  else if (e.key === '+' || e.key === '=') { e.preventDefault(); zoom(1); }
  else if (e.key === '-') { e.preventDefault(); zoom(-1); }
  else if (e.key === 'Tab') {
    const cibles = Array.from(vue.querySelectorAll('button:not([disabled]), .fv-stage'));
    const i = cibles.indexOf(document.activeElement);
    const suiv = e.shiftKey ? (i <= 0 ? cibles.length - 1 : i - 1) : (i === cibles.length - 1 ? 0 : i + 1);
    e.preventDefault();
    cibles[suiv].focus();
  }
}

/* Une figure large tient mal dans un écran tenu à la verticale. Là où le navigateur
   l'autorise (Android, en plein écran système), on demande la rotation ; ailleurs (iOS
   ne l'expose pas) on se contente de le dire, la vue suivant de toute façon l'appareil. */
function paysage(svg) {
  const vb = (svg.getAttribute('viewBox') || '').split(/[\s,]+/).map(Number);
  const large = vb.length === 4 && vb[2] > vb[3] * 1.25;
  if (!large || innerWidth > innerHeight || innerWidth > 900) return false;
  const el = vue;
  const plein = el.requestFullscreen || el.webkitRequestFullscreen;
  if (plein && screen.orientation && screen.orientation.lock) {
    plein.call(el).then(() => screen.orientation.lock('landscape')).then(() => { etat.tourne = true; }).catch(() => { indice(); });
  } else {
    indice();
  }
  return true;
}
function indice() { if (vue) { const a = vue.querySelector('.fv-astuce'); a.hidden = false; setTimeout(() => { a.hidden = true; }, 5000); } }

/* ce que la figure montre : sa mise en page HTML, ou le dessin seul */
const contenu = (figure) => figure.querySelector('.fig-box > .fh-w') || figure.querySelector('.fig-box > .fg-w, .fig-box > svg, .fig-box > img');

function ouvrir(figure) {
  let svg = contenu(figure);
  if (!svg) return;
  if (!vue) vue = construire();
  etat = { z: 1, depuis: document.activeElement, tourne: false };

  const n = figure.dataset.figN;
  const titre = (figure.querySelector('.fig-t') || {}).textContent || '';
  vue.querySelector('.fv-title').innerHTML = (n ? `<b>Figure ${n}.</b> ` : '') + (titre ? titre.replace(/[<>&]/g, '') : '');
  const note = figure.querySelector('.fig-note');
  const zoneNote = vue.querySelector('.fv-note');
  zoneNote.textContent = note ? note.textContent.trim() : '';
  zoneNote.hidden = !zoneNote.textContent;

  const scene = vue.querySelector('.fv-stage');
  scene.scrollTo(0, 0);
  const astuce = scene.querySelector('.fv-astuce');
  scene.innerHTML = '';
  scene.appendChild(astuce);
  vue.hidden = false;
  // deux dessins (large, téléphone) : on prend celui qui convient à la place disponible
  const deux = svg.classList.contains('fg-w');
  if (deux) svg = svg.querySelector(scene.clientWidth >= 640 ? '.fg-l' : '.fg-e');
  const html = svg.classList.contains('fh-w');
  const copie = svg.cloneNode(true);
  copie.removeAttribute('id');
  copie.querySelectorAll('[id]').forEach((x) => x.removeAttribute('id'));
  const image = svg.tagName === 'IMG';      // une scène peinte garde son texte de remplacement
  if (!html && !image) {
    copie.removeAttribute('aria-labelledby');
    copie.setAttribute('role', 'img');
    copie.setAttribute('aria-label', (titre || 'Figure') + '. ' + zoneNote.textContent);
  }
  scene.appendChild(copie);
  vue.classList.toggle('fv-html', html);

  document.body.classList.add('fv-open');
  // si la figure entière rendait le texte plus petit que 16 px, on ouvre à la taille lisible
  const lisible = Number((/\bfw(\d+)/.exec(copie.getAttribute('class') || '') || [])[1]) || 0;
  if (lisible > scene.clientWidth) etat.z = Math.min(MAX, lisible / scene.clientWidth);
  // un dessin haut (frise à la verticale) : entier, ses lettres passeraient sous 16 px ; on l'ouvre en largeur
  const vb = !html && copie.classList.contains('fg') ? copie.getAttribute('viewBox').split(' ').map(Number) : null;
  if (vb && Math.min(scene.clientWidth / vb[2], scene.clientHeight / vb[3]) < 1) etat.z = Math.min(MAX, Math.max(MIN + 0.002, vb[2] / scene.clientWidth));
  peindre();
  scene.focus();
  if (!html && !deux && !image) paysage(svg);
  addEventListener('keydown', clavier);
  // le bouton retour d'Android referme la vue au lieu de quitter la page
  history.pushState({ figview: true }, '');
  addEventListener('popstate', surRetour);
}

function surRetour() { if (vue && !vue.hidden) fermer(true); }

function fermer(depuisHistorique) {
  if (!vue || vue.hidden) return;
  vue.hidden = true;
  const sv = vue.querySelector('.fv-stage > :not(.fv-astuce)');
  if (sv) sv.remove();
  document.body.classList.remove('fv-open');
  removeEventListener('keydown', clavier);
  removeEventListener('popstate', surRetour);
  if (etat && etat.tourne) { try { screen.orientation.unlock(); } catch { /* non supporté */ } }
  if (document.fullscreenElement) { try { document.exitFullscreen(); } catch { /* ignore */ } }
  vue.querySelector('.fv-astuce').hidden = true;
  if (!depuisHistorique && history.state && history.state.figview) history.back();
  if (etat && etat.depuis && etat.depuis.focus) etat.depuis.focus();
  etat = null;
}

/* une figure qui défile dans son cadre se parcourt aussi au clavier */
function cadres() {
  document.querySelectorAll('figure.fig .fig-box').forEach((b) => {
    if (b.scrollWidth > b.clientWidth + 1) {
      b.tabIndex = 0;
      b.setAttribute('role', 'group');
      const t = b.closest('figure').querySelector('.fig-t');
      b.setAttribute('aria-label', t ? t.textContent : 'Figure');
    } else { b.removeAttribute('tabindex'); b.removeAttribute('role'); b.removeAttribute('aria-label'); }
  });
}
cadres();
addEventListener('resize', cadres, { passive: true });
document.addEventListener('pea:reflow', cadres);

document.addEventListener('click', (e) => {
  const bouton = e.target.closest('.fig-zoom');
  // un dessin s'ouvre d'un clic n'importe où ; un tableau ou des cartes se lisent, le bouton suffit
  const boite = bouton ? null : e.target.closest('figure.fig .fig-box:not(:has(> .fh-w))');
  if (!bouton && !boite) return;
  // un lien ou un bouton dans la figure garde son rôle
  if (!bouton && e.target.closest('a, button')) return;
  e.preventDefault();
  ouvrir((bouton || boite).closest('figure.fig'));
});

// molette avec Ctrl, comme partout ailleurs
document.addEventListener('wheel', (e) => {
  if (!vue || vue.hidden || !e.ctrlKey) return;
  e.preventDefault();
  zoom(e.deltaY < 0 ? 1 : -1, { x: e.clientX, y: e.clientY });
}, { passive: false });

// double tap ou double clic : un cran de plus, et retour au départ au sommet
document.addEventListener('dblclick', (e) => {
  if (!vue || vue.hidden || !e.target.closest('.fv-stage')) return;
  e.preventDefault();
  if (etat.z >= MAX - 0.001) poser(MIN); else zoom(1, { x: e.clientX, y: e.clientY });
});

/* pincement à deux doigts : le geste attendu sur une image, en continu */
let pince = null;
const ecart = (t1, t2) => Math.hypot(t1.clientX - t2.clientX, t1.clientY - t2.clientY);
document.addEventListener('touchstart', (e) => {
  if (!vue || vue.hidden || e.touches.length !== 2 || !e.target.closest('.fv-stage')) return;
  pince = { d: ecart(e.touches[0], e.touches[1]), z: etat.z };
}, { passive: true });
document.addEventListener('touchmove', (e) => {
  if (!pince || e.touches.length !== 2) return;
  e.preventDefault();
  const d = ecart(e.touches[0], e.touches[1]);
  poser(pince.z * (d / Math.max(1, pince.d)), {
    x: (e.touches[0].clientX + e.touches[1].clientX) / 2,
    y: (e.touches[0].clientY + e.touches[1].clientY) / 2,
  });
}, { passive: false });
document.addEventListener('touchend', () => { if (pince) pince = null; }, { passive: true });
