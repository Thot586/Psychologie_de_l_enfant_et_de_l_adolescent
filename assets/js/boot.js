// Thème, taille de texte et niveau de lecture avant le premier affichage ; chargé de façon synchrone dans <head>.
(function(){try{var d=document.documentElement,L=function(k){var v=localStorage.getItem(k);return v===null?'':(''+v).replace(/^"|"$/g,'');},t=L('theme');if(t==='light'||t==='dark'){d.dataset.theme=t;d.style.colorScheme=t;}var f=L('fs');if(f==='s'||f==='l'||f==='xl')d.dataset.fs=f;if(L('reading')==='essentiel')d.dataset.reading='essentiel';}catch(e){}})();
// Feuille de styles périmée : le HTML est toujours servi par le réseau, ce contrôle est donc
// le seul qui fonctionne quand un ancien service worker sert d'anciennes ressources. Le script
// s'exécute après le <link>, donc la feuille est déjà appliquée.
(function(){try{var d=document.documentElement,a=d.getAttribute('data-build')||'';if(!a)return;var c=(getComputedStyle(d).getPropertyValue('--build')||'').trim().replace(/^"|"$/g,'');if(!c||c===a)return;if(sessionStorage.getItem('pea:css')===a)return;sessionStorage.setItem('pea:css',a);var f=function(){location.reload();},p=[];if(window.caches)p.push(caches.keys().then(function(k){return Promise.all(k.filter(function(x){return x.indexOf('pea-')===0;}).map(function(x){return caches.delete(x);}));}));if(navigator.serviceWorker&&navigator.serviceWorker.getRegistrations)p.push(navigator.serviceWorker.getRegistrations().then(function(r){return Promise.all(r.map(function(x){return x.unregister();}));}));Promise.all(p).then(f,f);}catch(e){}})();

// Les liens sont utilisables dès l’arrivée du HTML, avant le chargement du reste du site.
(() => {
  const script = new URL(document.currentScript.src);
  const url = new URL('glossary.js', script);
  url.search = script.search;
  let demande;

  document.addEventListener('click', (e) => {
    const mot = e.target.closest?.('a.term[href]');
    if (!mot || e.defaultPrevented || e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey ||
        mot.target || !window.HTMLDialogElement?.prototype.showModal) return;
    e.preventDefault();
    const enCours = demande = {};
    import(url.href).then((glossaire) => {
      if (demande !== enCours) return;
      if (!glossaire.ouvrirTerme(mot)) location.assign(mot.href);
    }, () => {
      if (demande === enCours) location.assign(mot.href);
    });
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') demande = null; });
})();
