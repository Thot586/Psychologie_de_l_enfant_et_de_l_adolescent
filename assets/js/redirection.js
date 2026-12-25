/* redirection.js : ancienne adresse. Garde l'ancre, et suit les sections parties sur une autre page. */
(function () {
  var lien = document.getElementById('redir');
  if (!lien) return;
  var ancres = {};
  try { ancres = JSON.parse(lien.getAttribute('data-ancres') || '{}'); } catch (e) { /* sans ancres */ }
  var id = location.hash.slice(1);
  var cible = Object.prototype.hasOwnProperty.call(ancres, id) ? ancres[id] : lien.getAttribute('href');
  location.replace(cible + location.search + location.hash);
}());
