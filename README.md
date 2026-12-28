# Psychologie de l'enfant et de l'adolescent

Comprendre les enfants et les adolescents, et savoir quoi faire quand quelque chose ne va pas.
Site statique, en français, destiné d'abord aux parents, aux bénévoles d'association et aux personnes qui
encadrent des jeunes, à Madagascar.

Auteur : **Dr. FENOHASINA Toto Jean Felicien**, psychiatre, analyste de donnée, développeur d'application web.

Trois cours courts, avec glossaire sourcé, bibliographie APA 7 et fonctionnement hors ligne (publiés le
5 septembre 2026) :

| Cours | Dossier | Étapes et modules |
|---|---|---|
| Comprendre l'enfant et l'adolescent | `comprendre/` | 3 étapes, 6 modules |
| Comprendre et agir face au harcèlement scolaire | `harcelement-scolaire/` | 4 étapes, 12 modules |
| Trouver de l'aide | `aide/` | 1 étape, 2 modules ; méthode et limites, éthique |

## Principes

- **Ranger par besoin.** L'accueil montre les trois cours, puis quatre entrées par besoin. Chaque cours est
  court ; un nouveau cours s'ajoute sans déplacer les autres.
- **Un nom, sans numéro.** Une page est nommée par son sujet (`comprendre/grandir.html`). Le numéro et l'étape
  sont calculés par le build. Dans un texte, un lien reprend le nom du module, sans numéro.
- **Deux niveaux de lecture dans la même page.** Le texte principal se suffit à lui-même. Les encadrés
  « Approfondir » donnent la source, la méthode et le chiffre exact. Aucun accordéon, aucun « lire plus » :
  tout est visible, et un réglage global permet de masquer les encadrés pour tout le site.
- **Chaque affirmation scientifique porte sa source**, au format APA 7, avec DOI ou URL, et un
  niveau de preuve explicite (preuve établie, consensus, hypothèse, opinion d'expert, preuve faible, lacune).
- **Chaque terme technique est défini.** Les termes sont liés automatiquement à leur entrée de glossaire :
  survol pour la définition courte, ouverture pour la définition complète et sa source, puis retour exact
  à la position de lecture.
- **Ce qu'on ne sait pas est dit.** Les lacunes de la recherche malgache sont énoncées comme telles.
- **Sobriété technique.** Aucun framework, aucune dépendance npm, aucun traceur. Le site fonctionne sur un
  téléphone bas de gamme et reste consultable hors ligne après une première visite.

## Structure

```
index.html                     accueil (généré)
comprendre/                    cours « Comprendre l'enfant et l'adolescent » : sommaire et modules (générés)
harcelement-scolaire/          cours sur le harcèlement : sommaire et modules (générés), renvois des anciennes adresses
aide/                          cours « Trouver de l'aide » : sommaire, modules, méthode et limites, éthique (générés)
glossaire.html  references.html   pages partagées (générées)
assets/css  assets/js  assets/icons
vendor/socle                   copie vérifiée du socle visuel commun (polices, jetons, pièces en relief), jamais modifiée à la main
assets/img                     images peintes (scènes à la gouache, pièces 3D, vignettes), textes dans data/images.json
data/                          glossaire, références, figures, schémas, quiz, interactifs, index de recherche
src/site.json                  manifeste : cours (clé « sessions »), étapes, pages, redirections
src/shell/                     coquille commune (head, en-tête, navigation, pied)
src/body/                      corps des pages, en HTML
src/css/  src/js/  src/figures/  sources du design system, des modules ES et des figures
src/research/                  sources vérifiées, liens contrôlés à la main, rapports de relecture
scripts/                       build.py et les outils d'assemblage
manifest.webmanifest  sw.js    application web installable, hors ligne
```

### Ajouter ou déplacer un cours

1. Dans `src/site.json`, ajouter une entrée à `sessions` : `slug` (nom du dossier), `title`, `short_title`,
   `card` (la phrase de la carte d'accueil), `vignette` (nom d'une image 640 × 360 de `assets/img`, facultatif), `steps`
   (les étapes et leurs modules, dans l'ordre) et `pages`.
2. Écrire les corps dans `src/body/<slug>/`, et un quiz `data/quiz/<page>.json` par module. Un nom de module
   est unique sur tout le site.
3. Une page qui change d'adresse s'inscrit dans `redirections` : ancienne adresse, nouvelle, et les ancres
   parties dans une autre page. Le build fabrique la page de renvoi.

Les fichiers générés portent un en-tête « ne pas éditer » : la source de vérité est `src/` et `data/`.

## Construire le site

```bash
python scripts/build.py            # assemble tout ; échoue sur toute erreur de validation
python scripts/build.py --lenient  # signale sans arrêter, pendant la rédaction
python scripts/build.py --check    # n'écrit rien, liste ce qui changerait
python scripts/serve.py            # http://localhost:8765/Psychologie_de_l_enfant_et_de_l_adolescent/
```

Le build refuse de produire une page si un terme de glossaire ou une clé de référence est inconnu, si un
lien interne est cassé (un lien vers une ancienne adresse compte comme cassé), si un `h2` n'a pas d'identifiant, si un accordéon apparaît, si les encadrés
« Approfondir » dépassent 40 % des mots d'un module, ou si un module n'a ni « Ce que je retiens », ni quiz,
ni section de références, ou si une redirection vise une page ou une ancre absente.

## Outils

| Script | Rôle |
|---|---|
| `build.py` | assemble les pages, résout citations et termes, génère l'index de recherche, le sitemap et le service worker |
| `figures.py` | produit les graphiques de données depuis `data/figures.json` |
| `schemas.py` | produit les schémas conceptuels depuis `data/schemas.json` |
| `build_references.py` | construit `data/references.json` depuis les sources vérifiées et les corrections manuelles |
| `check_links.py` | vérifie les DOI auprès de Crossref et les URL par requête HTTP |
| `serve.py` | sert le dépôt sous le sous-chemin de GitHub Pages, avec gzip et vrais 404 |
| `extract_malgache.py` | page de relecture des 54 passages en malgache, avec leur contexte français |
| `glossary_check.py` | Playwright Python et Chromium : ouverture au premier toucher sur réseau ralenti, retour, clavier, texte agrandi et mode hors ligne |
| `pwa_offline_test.py`, `viewport_check.py` | Chrome headless indépendant : service worker hors ligne ; aucun défilement horizontal de 280 à 768 px et à 200 % de zoom texte |

Les outils qui ont servi une fois à fabriquer le contenu (extraction des recherches, préparation des
entrées d'agents, intégration de leurs sorties, contrôle de migration de l'ancien outil) ont été retirés
du dépôt et de son historique après publication, avec leurs fichiers de travail : ce qui reste ici suffit
à reconstruire le site à l'identique.

## Choix techniques

**Pas de framework.** Le contenu est documentaire et sans état complexe : React aurait alourdi le
chargement sur les téléphones bas de gamme sans rien apporter. Le site est du HTML, du CSS et quelques
modules JavaScript chargés seulement quand la page en a besoin. Tout le contenu reste lisible sans
JavaScript.

**GitHub Pages.** Hébergement gratuit, flux identique aux autres dépôts de l'auteur, aucune configuration.
Cloudflare Pages offrirait un point de présence à Antananarivo et une bande passante illimitée : la bascule
resterait possible sans changer une ligne de code.

## Habillage

Les touches, cartes, creux et champs en relief, les polices et les couleurs viennent du socle commun aux sites de
fenohasina.fr. La feuille du site ne garde que ce qui lui est propre (`src/css/`). Pour reprendre une version
plus récente du socle : `python3 ../fenohasina-socle/outils/copie.py .`, puis vérifier avec
`python3 ../fenohasina-socle/outils/verifie.py .`, et relancer le build.

## Licence

Contenu et code sous licence [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.fr) :
partage et adaptation libres pour un usage non commercial, avec attribution et sous la même licence.
Polices Jost et Atkinson Hyperlegible Next sous SIL Open Font License 1.1 (`vendor/socle/polices/`).

Cet outil est pédagogique. Il ne remplace pas une consultation.
