# Documentation Complète du Projet — GeoWatch

> **Version :** `0.1.0` · **Branche :** `main` · **Dernière mise à jour :** 29 décembre 2026

Ce document récapitule l'intégralité du projet **GeoWatch** : sa vision, l'historique complet des étapes traversées et du travail effectué (y compris le grand refactoring Clean Code), son architecture technique détaillée, sa configuration, ses garanties de sécurité, son exploitation (locale & CI/CD) ainsi que sa suite de tests et ses pistes d'évolution.

---

## Table des matières

1. [Présentation générale & Chiffres clés](#1-présentation-générale--chiffres-clés)
2. [Historique des étapes & Travail effectué](#2-historique-des-étapes--travail-effectué)
3. [Architecture globale & Arborescence](#3-architecture-globale--arborescence)
4. [Modèle de données & Persistance SQLite](#4-modèle-de-données--persistance-sqlite)
5. [Pipeline de traitement détaillé](#5-pipeline-de-traitement-détaillé)
6. [Interface Web & Serveur HTTP local](#6-interface-web--serveur-http-local)
7. [Interface CLI & Mode Daemon](#7-interface-cli--mode-daemon)
8. [Configuration (`config.yaml` & `.env`)](#8-configuration-configyaml--env)
9. [Sécurité & Durcissement défensif](#9-sécurité--durcissement-défensif)
10. [CI/CD, Automatisation & Déploiement](#10-cicd-automatisation--déploiement)
11. [Tests & Perspectives d'évolution](#11-tests--perspectives-dévolution)

---

## 1. Présentation générale & Chiffres clés

**GeoWatch** est un bot Python de veille géopolitique et d'actualités internationales **100 % déterministe (sans LLM)**. Il agrège automatiquement des sources internationales (flux RSS/Atom/RDF et API GDELT 2.0), identifie les pays, régions et institutions impliqués, évalue la criticité des événements par règles et corroboration multi-sources, traduit les contenus étrangers en français et diffuse les résultats sous plusieurs formats :

- **Interface Web interactive** (hébergeable gratuitement sur GitHub Pages via `docs/`, ou servie en direct en local via `geowatch web`) ;
- **Digests quotidiens** archivés en Markdown (`output/digests/*.md`, `output/latest.md`) et HTML autonome (`output/digests/*.html`, `output/latest.html`) ;
- **Alertes critiques** journalisées localement (`output/alerts/*.log`) et affichées en CLI.

### Chiffres clés du dépôt

| Indicateur | Valeur |
| :--- | :--- |
| **Version Python requise** | `>= 3.11` |
| **Dépendances tierces** | 4 uniquement (`requests`, `PyYAML`, `RapidFuzz`, `Jinja2`) |
| **Front-end** | HTML5 / CSS3 / JavaScript natif en modules ES (zéro framework, zéro bundler) |
| **Volume total de code** | **8 976 lignes** : 4 650 Backend (`geowatch/`, 20 fichiers Python + 1 template HTML), 2 881 Front-end (`docs/`, 12 fichiers), 1 445 Tests (`tests/`, 7 fichiers) |
| **Couverture référentielle** | 154 pays, 6 grandes régions, 12 organisations internationales, 5 thématiques (184 mots-clés FR/EN/IT), 29 langues reconnues |
| **Sources configurées** | 17 flux RSS internationaux (FR / EN / IT) + 3 requêtes GDELT 2.0 |
| **Suite de tests** | 30 tests unitaires et d'intégration (`unittest`), 100 % passants (~1,3 s) + validation syntaxe & smoke test ES modules JS |

---

## 2. Historique des étapes & Travail effectué

Le projet s'est construit de manière itérative entre le **11 décembre 2026** et le **29 décembre 2026** à travers **13 grandes étapes** :

```mermaid
flowchart LR
    E1["1. Socle MVP (11 déc.)"] --> E2["2. Refonte CSS (14 déc.)"]
    E2 --> E3["3. Front découplé + Traduction FR (16 déc.)"]
    E3 --> E4["4. Nettoyage notifiers (16 déc.)"]
    E4 --> E5["5. Perf, JSON dédupliqué & Cache CI (16 déc.)"]
    E5 --> E6["6. Clustering multilingue (16 déc.)"]
    E6 --> E7["7. Modes Clair/Sombre (17 déc.)"]
    E7 --> E8["8. Partage mailto: & Sécurité (22 déc.)"]
    E8 --> E9["9. Menu thème Système/Clair/Sombre (22 déc.)"]
    E9 --> E10["10. Sources italiennes FR/EN/IT (22 déc.)"]
    E10 --> E11["11. Refactoring Clean Code & Doc (23 déc.)"]
    E11 --> E12["12. Traduction batch/cascade & 30 À la Une (27 déc.)"]
    E12 --> E13["13. Refonte éditoriale & filtres région→pays (29 déc.)"]
```

### Détail chronologique du travail accompli

| Étape | Date | Commits / Réf. | Travail effectué |
| :--- | :--- | :--- | :--- |
| **1. Initialisation & Socle complet** | 11 déc. 2026 | `0f749f5`, `39a8fcc` | Création du moteur complet (`geowatch/`) : collecteurs RSS/Atom/RDF et GDELT, détection géographique (154 pays, 12 orgs), classification thématique & scoring, clustering RapidFuzz, persistance SQLite, CLI (6 commandes), serveur Web local, workflow GitHub Actions et première page GitHub Pages (`docs/index.html`, `docs/.nojekyll`). Mise en place des 4 premières suites de tests. |
| **2. Séparation visuelle & CSS** | 14 déc. 2026 | `5ee7464` | Extraction de la feuille de style dans `docs/style.css` et simplification des rendus HTML dans `renderers.py` et `web.py`. |
| **3. Découplage Front-end & Traduction FR** | 16 déc. 2026 | `107285e` | Refactoring majeur : découplage de l'interface statique (`docs/index.html`, `js/app.js`, `js/components.js`, `js/flags.js`) et des données (`docs/data.json`). Ajout de `geowatch/translator.py` (traduction automatique FR Google Translate + fallback MyMemory, 29 langues & drapeaux SVG), migration SQLite (`title_fr`, `summary_fr`) et nouvelle suite `tests/test_translator_and_cards.py`. |
| **4. Recentrage & Clean Code notifiers** | 16 déc. 2026 | `ced0025` | Suppression des connecteurs externes inutilisés (`discord.py`, `telegram.py`, `email_smtp.py`, `.env.example` et configuration associée — `-355` lignes) afin de concentrer le produit sur la veille locale et l'interface Web / GitHub Pages. |
| **5. Performances, JSON dédupliqué & Infrastructure CI** | 16 déc. 2026 | `b9392b6` | Refonte du schéma `docs/data.json` en format compact dédupliqué (`clusters` + `top_story_ids` + `by_region_ids`) avec hydratation client dans `app.js`. Parallélisation des requêtes GDELT, ajout de la purge de rétention SQLite (`retention_days` / `prune_old_articles`) et ajout du cache GitHub Actions sur `data/geowatch.db` pour conserver historique et traductions d'un jour sur l'autre. |
| **6. Clustering multilingue & ajustements UX** | 16 déc. 2026 | `ed36904`, `cee642e`, `dd4a6cd` | Traduction des titres *en amont* du clustering (`translate_articles_titles`) permettant de fusionner des dépêches FR et EN couvrant le même événement, avec seuil cross-lingue adaptatif et tests dédiés. Expérimentation puis retrait d'une bulle de filtrage « Direct » (`cee642e` → `dd4a6cd`) pour garder l'interface épurée tout en conservant les améliorations de clustering. |
| **7. Thèmes Clair / Sombre & raffinement UI** | 17 déc. 2026 | `3068d01`, `f38761f` | Création de `docs/js/theme.js` et des variables CSS `[data-theme="dark"]` / `[data-theme="light"]`, puis harmonisation visuelle des contrastes, bordures et pastilles de recherche. |
| **8. Partage `mailto:`, pleine largeur & Durcissement Sécurité** | 22 déc. 2026 | `9d46f35`, `da92f7f` | Ajout de `docs/js/share.js` (partage par e-mail sécurisé plafonné à 1 800 car.), passage du dashboard en pleine largeur et extraction de `docs/js/theme-init.js` (zéro script inline). Durcissement sécurité de bout en bout : validation stricte d'URL `http(s)` backend & frontend, CSP stricte, en-têtes HTTP défensifs, anti-CSRF (`X-GeoWatch-Request`, `Origin`/`Referer`/`Sec-Fetch-Site`), verrou anti-concurrence (`429`), anti-traversée de chemin & blocage dotfiles, plafond 5 MiB sur les flux réseau, et création de `tests/test_security.py`. Retrait ensuite du bouton de partage global du digest (`da92f7f`) au profit du partage ciblé par carte/article. |
| **9. Menu déroulant de thème accessible** | 22 déc. 2026 | `ef03588` | Évolution du sélecteur de thème vers un menu déroulant **Système / Clair / Sombre** avec détection dynamique de `prefers-color-scheme`, persistance `localStorage`, rôles ARIA (`menu`, `menuitemradio`) et navigation clavier complète. |
| **10. Ouverture aux sources italiennes (FR/EN/IT)** | 22 déc. 2026 | `bfb5366` | Intégration de 2 médias italiens majeurs (*Il Sole 24 Ore - Mondo* et *La Repubblica - Esteri*), extension trilingue FR/EN/IT des dictionnaires géographiques (`geo.py`), thématiques (`classifier.py`), stopwords (`clustering.py`) et mots-clés critiques/exclusions (`config.yaml`), avec gestion fine des faux positifs (ex. `nato` vs `NATO`/`Nato`, `Mosca` sensible à la casse). |
| **11. Refactoring Clean Code global & Documentation** | 23 déc. 2026 | `ac2c9cb` | Audit complet et refactoring transversal backend, front-end et tests (détail ci-dessous) + rédaction de `DOCUMENTATION.md`. |
| **12. Fiabilisation traduction, drapeaux & contenu enrichi** | 27 déc. 2026 | `ac2c9cb` | Refonte complète de `geowatch/translator.py` (traduction par lots, cascade 4 fournisseurs gratuits, retry exponentiel, découpage UTF-8 MyMemory, heuristique FR/EN/IT et auto-guérison du cache SQLite), généralisation des drapeaux d'origine (sections régionales et cartes sans résumé), passage de `top_stories_count` de `10` à `30` et ajout de 5 nouveaux tests de traduction (30 tests au total). |
| **13. Refonte éditoriale & filtrage pays par région** | 29 déc. 2026 | `docs/` | Refonte complète de l'interface Web vers une identité de revue de presse internationale : bandeau-titre (*masthead*) + `favicon.svg`, ligne de synthèse remplaçant les 4 cartes KPI, typographie serif/sans/monospace, thèmes clair blanc & sombre bleu avec cartes contrastées sans dégradés, micro-textes naturels (`format.js`), copie rapide de lien, fil par région style dépêches (avec option anti-doublon de la Une), tri importance/récents + raccourci `/`, filtrage dynamique des bulles pays par région (`regions.js`) et pied de page colophon. |

### Détail du refactoring Clean Code (Étape 11)

- **Suppression du code mort** : retrait des reliquats `send_external` / `external_sent` / `--local-only` (`engine.py`, `cli.py`), `safe_html_escape` (`renderers.py`), `update_summary_translations` (`storage.py`), ainsi que des références front-end orphelines (`#shareDigestBtn` dans `app.js`, `buildDigestMailtoHref` dans `share.js`, `.btn-share` et `.badge-score` dans `style.css`).
- **Factorisation DRY & modules dédiés** :
  - Création de [geowatch/timeutils.py](geowatch/timeutils.py) (`resolve_timezone`, `format_local_time`, `format_date_slug`) éliminant 4 copies de la résolution `ZoneInfo`.
  - Création de [geowatch/http_utils.py](geowatch/http_utils.py) (`DEFAULT_USER_AGENT`, `create_http_session`, `read_limited_bytes`) mutualisé par `rss.py`, `gdelt.py` et `translator.py`.
  - Ajout de `DigestReport.iter_unique_clusters()` dans [geowatch/models.py](geowatch/models.py) et de `NewsCluster.sources` en O(n) via `dict.fromkeys`.
  - Ajout de `GeoWatchEngine.build_current_report()` et `translate_and_cache()` dans [geowatch/engine.py](geowatch/engine.py), réutilisés par `run_digest()` et `web.py`.
  - Suppression de la relecture disque inutile dans `LocalFileNotifier.save_digest()`.
- **Découpage SRP, typage & robustesse backend** :
  - Extraction du template HTML autonome dans [geowatch/templates/digest_standalone.html](geowatch/templates/digest_standalone.html) (chargé via `importlib.resources`, déclaré dans `pyproject.toml`).
  - Ajout des `TypedDict` `StorageStats`, `SourceLinkPayload`, `ClusterPayload`, `DigestPayload` (suppression des `# type: ignore` dans `cli.py`, `renderers.py` et les tests).
  - Découpage de `cli.main()` en handlers par commande (`_cmd_*`), de `cluster_articles()` (`_ArticleGroup` avec sets pré-calculés + helpers dédiés), de `classifier.enrich_article()` (constantes nommées + regex frontières de mot en cache `lru_cache` pour exclusions et mots-clés critiques), et sortie de `GeoWatchHandler` au niveau module avec `_send_json()` dans `web.py`.
  - Unification du registre des 29 langues et de leurs alias en une source de vérité unique (`_LANGUAGE_SPECS`) et renommage de `translate_articles_summaries` → `translate_articles` dans `translator.py`.
  - Optimisation SQLite dans `storage.py` : `PRAGMA journal_mode=WAL` exécuté une seule fois à l'initialisation, vérification batch des IDs existants + `executemany` dans `save_articles()` et `update_translations()`, connexion unique + `Counter` dans `get_stats()`.
  - Robustesse `config.py` : correction de l'indentation PEP 8 d'`AlertsConfig`, tolérance aux sections YAML vides (`None`) et validation stricte de `digest_time` (`parse_digest_time`).
  - Ajout de la configuration `[tool.ruff]` dans `pyproject.toml`.
- **Modularisation Front-end** :
  - Extraction de [docs/js/sanitize.js](docs/js/sanitize.js) (`escapeHtml`, `sanitizeUrl`) hors de `flags.js`.
  - Factorisation de `renderTitleHtml` / `renderShareLink` dans `components.js`, pré-indexation `_searchText` dans `hydrateData()` et découpage de `renderContent()` (`renderTopStories` / `renderRegions`) dans `app.js`.
  - Découpage de la gestion clavier dans `theme.js` (`handleButtonKeydown`, `handleMenuKeydown`) et retrait du fallback déprécié `addListener`.
  - Factorisation des règles CSS communes (`.share-link`/`.share-icon-link`, `.pill.active:hover`).
- **Tests factorisés & renforcés** : création de [tests/helpers.py](tests/helpers.py) (`temp_config`, `running_web_server`), capture et assertions sur `stdout` pour les commandes CLI `stats`/`search`, et ajout de tests dédiés pour les sections YAML vides, `parse_digest_time` et `timeutils`.

### Détail de la fiabilisation traduction & contenu (Étape 12 — `ac2c9cb`)

- **Moteur de traduction haute résilience** ([geowatch/translator.py](geowatch/translator.py)) :
  - Regroupement des traductions en **lots par langue** (max 12 éléments / 2 800 car.) envoyés en 1 requête POST via `clients5.google.com/translate_a/t`, avec repli lot sur `translate.googleapis.com` encadré par des marqueurs numériques stricts (`[[[900000]]]`), et sessions HTTP persistantes par thread (`threading.local()`, max 4 workers).
  - **Cascade de 4 fournisseurs gratuits** en repli individuel (Google `gtx` → Google `clients5` → Google mobile HTML → MyMemory avec découpage UTF-8 ≤ 450 o), User-Agent navigateur standard et retry exponentiel + jitter sur `429`/`5xx` (respectant `Retry-After`), plus repli automatique en `sl=auto`.
  - **Détection heuristique FR/EN/IT** (`detect_likely_language`) corrigeant les articles faussement étiquetés `fr` (ex. flux GDELT francophone) et **auto-guérison du cache SQLite** retraduisant automatiquement les échos non traduits ou messages d'erreur MyMemory.
  - Persistance en base (`storage.update_translations`) de la langue d'origine corrigée en plus de `title_fr` et `summary_fr`.
- **Contenu enrichi & drapeaux généralisés** :
  - Augmentation de `digest.top_stories_count` de `10` à **`30`** événements *À la Une* (`config.yaml` & `config.py`).
  - Affichage systématique du drapeau de langue d'origine dans les **sections régionales** (`docs/js/components.js`, `docs/style.css`, `renderers.py`, `digest_standalone.html`) ainsi que sur les **cartes sans résumé** (mention explicite `Langue d'origine` en Markdown et drapeau dans le titre HTML autonome).
- **Couverture de tests portée à 30 tests** : 5 nouveaux tests unitaires dans [tests/test_translator_and_cards.py](tests/test_translator_and_cards.py) (heuristique FR/EN/IT, auto-guérison du cache, cascade 4 fournisseurs + chunking MyMemory, rejet des erreurs MyMemory, batch `clients5` et drapeaux en régions/sans résumé).

### Détail de la refonte éditoriale front-end (Étape 13)

- **Identité presse & lisibilité** ([docs/index.html](docs/index.html), [docs/style.css](docs/style.css), [docs/favicon.svg](docs/favicon.svg)) :
  - Remplacement de l'en-tête dashboard et des 4 cartes KPI par un **bandeau-titre (*masthead*)** avec date en toutes lettres, monogramme SVG local (`favicon.svg`, compatible CSP `'self'`) et une ligne de synthèse compacte (avec raccourci cliquable vers les alertes).
  - Typographie éditoriale zéro-dépendance associant **serif** (titres & rubriques), **sans-serif** (résumés & contrôles) et **monospace** (horaires, dates, compteurs) dans une mise en page centrée (`max-width: 1220px`).
  - **Thème clair blanc** (cartes `#ffffff` détachées sur fond `#f3f5f8`) et **thème sombre bleu** (cartes `#131d33` contrastées sur fond `#0a1020`), sans dégradés, avec une couleur rouge dédiée aux alertes critiques (`--danger`) et un style `:visited` discret sur les articles déjà consultés.
  - Ajout d'un **pied de page éditorial (colophon)** rappelant le fonctionnement 100 % déterministe sans IA générative et listant automatiquement les rédactions citées dans l'édition.
- **Micro-textes naturels & actions discrètes** ([docs/js/format.js](docs/js/format.js), [docs/js/flags.js](docs/js/flags.js), [docs/js/share.js](docs/js/share.js)) :
  - Création de `format.js` : pluralisation française exacte (fin des `(s)`), nettoyage des suffixes de flux RSS (`Le Monde - International` → `Le Monde`, `France 24 - Monde` → `France 24`, etc.) et des libellés longs (`RD Congo`), et formatage humain des horaires (*« il y a 2 h »*, *« 14h11 »*, *« veille, 15h30 »*).
  - Retrait du score brut `(score XX)` dans les listes régionales au profit de l'heure et du nombre de rédactions.
  - Correction du tooltip des drapeaux dans `flags.js` pour ne mentionner la traduction que si le texte a réellement été traduit (`isClusterTranslated`).
  - Remplacement du bouton `Partager` par deux micro-icônes discrètes (révélées au survol) : **copier le lien** (retour visuel) et **envoyer par e-mail** (`mailto:`).
- **Navigation, filtres dynamiques & fil par région** ([docs/js/regions.js](docs/js/regions.js), [docs/js/components.js](docs/js/components.js), [docs/js/app.js](docs/js/app.js)) :
  - Création de `regions.js` (miroir de la table pays → région de `geowatch/geo.py`) : sélectionner une région dans les onglets filtre dynamiquement les bulles de pays affichées pour ne montrer que les pays de cette région (toutes les bulles visibles d'emblée, réinitialisation automatique du filtre pays lors d'un changement de région incompatible).
  - Grille **À la Une** uniforme (cartes de même taille, résumés harmonisés sur 3 lignes) et **Fil par région** en blocs de dépêches avec bascule *« Masquer les sujets de la Une »*.
  - Ajout du tri **Par importance / Plus récents**, du raccourci clavier `/` pour la recherche (`Échap` pour effacer) et d'un bouton contextuel *« Effacer les filtres »*.

En parallèle, la chaîne **GitHub Actions** a assuré la mise à jour quotidienne automatisée de la page publique du **12 au 26 décembre 2026** (15 exécutions commitées).

---

## 3. Architecture globale & Arborescence

### Pipeline de bout en bout

```mermaid
flowchart TD
    RSS["17 flux RSS / Atom / RDF"] --> COL["Collecte parallèle (sources/rss.py & gdelt.py + http_utils.py)"]
    GDELT["3 requêtes GDELT 2.0"] --> COL

    COL --> EXCL["Filtrage exclude_keywords (classifier.py)"]
    EXCL --> GEO["Détection géo : 154 pays, 12 orgs (geo.py)"]
    GEO --> SCORE["Classification FR/EN/IT & base_score (classifier.py)"]
    SCORE --> DB[("SQLite WAL : data/geowatch.db (storage.py)")]

    DB --> T1["Traduction titres FR + cache SQLite (translator.py)"]
    T1 --> CLUST["Déduplication & Clustering multilingue (clustering.py)"]
    CLUST --> CRIT{"Événement critique ?"}
    CRIT -- Oui --> LOG["Alertes locales : output/alerts/YYYY-MM-DD.log"]
    CLUST --> REP["Construction DigestReport (clustering.py)"]
    REP --> T2["Traduction résumés FR + cache SQLite (translator.py)"]

    T2 --> MD["Markdown : output/digests/*.md & latest.md"]
    T2 --> HTML["HTML autonome : templates/digest_standalone.html"]
    T2 --> JSON["JSON dédupliqué : docs/data.json ou API live"]
    JSON --> UI["Interface Web interactive (docs/)"]
```

### Arborescence du projet

```text
.
├── .github/workflows/
│   └── geowatch.yml                 # Cron GitHub Actions (toutes les 6h) + mise à jour docs/data.json
├── config.yaml                      # Configuration centrale (sources, seuils, mots-clés, horaires)
├── pyproject.toml                   # Packaging Python, package-data templates, config ruff & CLI
├── requirements.txt                 # Dépendances Python (requests, PyYAML, RapidFuzz, Jinja2)
├── README.md                        # Guide de démarrage rapide
├── DOCUMENTATION.md                 # Présente documentation complète
├── geowatch/                        # Package Python backend (4 650 lignes)
│   ├── __init__.py                  # Version du package (0.1.0)
│   ├── __main__.py                  # Exécution `python -m geowatch`
│   ├── cli.py                       # CLI découpée par handlers (`digest`, `web`, `check`, `watch`, `search`, `stats`)
│   ├── config.py                    # Chargement typé YAML + .env & validation digest_time
│   ├── timeutils.py                 # Utilitaires fuseaux horaires IANA & formatage dates
│   ├── http_utils.py                # Sessions HTTP, User-Agent & lecture streamée plafonnée 5 MiB
│   ├── models.py                    # Modèles Article, NewsCluster, DigestReport + URL utils
│   ├── geo.py                       # Détection pays, régions et organisations (FR/EN/IT)
│   ├── classifier.py                # Règles thématiques FR/EN/IT, exclusions et scoring de base
│   ├── clustering.py                # Déduplication, clustering RapidFuzz, corroboration, DigestReport
│   ├── translator.py                # Traduction FR par lots & cascade 4 fournisseurs, détection FR/EN/IT, auto-guérison cache & 29 langues
│   ├── storage.py                   # Stockage SQLite WAL, batch upsert, cache traduction, rétention, StorageStats
│   ├── renderers.py                 # Génération JSON typé dédupliqué, Markdown, HTML autonome, alertes
│   ├── engine.py                    # Orchestrateur GeoWatchEngine + boucle daemon
│   ├── web.py                       # Serveur Web multi-threadé (GeoWatchHandler), sécurité, API live
│   ├── templates/
│   │   └── digest_standalone.html   # Template Jinja2 HTML autonome (archives locales)
│   ├── sources/
│   │   ├── rss.py                   # Collecteur RSS 2.0 / Atom / RDF 1.0
│   │   └── gdelt.py                 # Collecteur GDELT Project 2.0 Doc API
│   └── notifiers/
│       └── local_file.py            # Écriture locale dans output/digests/ et output/alerts/
├── docs/                            # Interface Web statique / GitHub Pages (2 881 lignes)
│   ├── .nojekyll                    # Désactive Jekyll sur GitHub Pages
│   ├── index.html                   # Structure HTML sémantique (masthead, filtres, Une, fil régional, colophon) + CSP
│   ├── style.css                    # Design éditorial (thème clair blanc / sombre bleu, cartes contrastées, responsive)
│   ├── favicon.svg                  # Monogramme / favicon SVG local (compatible CSP `'self'`)
│   ├── data.json                    # Données JSON du dernier digest
│   └── js/
│       ├── theme-init.js            # Initialisation thème pré-rendu (anti-FOUC)
│       ├── theme.js                 # Menu déroulant Système / Clair / Sombre + clavier
│       ├── sanitize.js              # Utilitaires sécurité client (`escapeHtml`, `sanitizeUrl`)
│       ├── format.js                # Pluralisation FR, nettoyage des noms de médias/pays et dates naturelles
│       ├── regions.js               # Table canonique Pays → Région pour le filtrage dynamique des bulles pays
│       ├── flags.js                 # 29 drapeaux SVG vectoriels (tooltip conditionnel selon traduction effective)
│       ├── share.js                 # Liens `mailto:` sécurisés et icône de copie de lien
│       ├── components.js            # Composants HTML purs (cartes, dépêches régionales, onglets, bulles pays, colophon)
│       └── app.js                   # État, hydratation JSON, filtres dynamiques, tri, raccourci `/`, copie de lien & refresh live
├── data/                            # Base SQLite locale (ignoré par git)
├── output/                          # Digests Markdown/HTML & journaux d'alertes (ignoré par git)
└── tests/                           # 7 fichiers (`helpers.py` + 6 suites unittest, 30 tests, 1 445 lignes)
```

---

## 4. Modèle de données & Persistance SQLite

### Modèles métier ([geowatch/models.py](geowatch/models.py))

Toutes les structures sont définies en `@dataclass(slots=True)` :

- **`Article`** : représente une dépêche brute puis enrichie (`id`, `canonical_url`, `url`, `title`, `title_fr`, `summary`, `summary_fr`, `source_name`, `lang`, `source_weight`, `region_hint`, `countries`, `regions`, `organizations`, `topics`, `matched_keywords`, `base_score`, `published_at`, `fetched_at`).
  - `canonicalize_url()` supprime 11 paramètres de tracking (`utm_*`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`, `ref`, `xtor`), retire les fragments `#...`, met schéma/hôte en minuscules et trie les paramètres restants.
  - `compute_article_id()` génère un identifiant déterministe SHA-256 tronqué à 24 caractères hexadécimaux.
- **`NewsCluster`** : agrège les articles d'un même événement autour de son `lead_article` (meilleur `base_score`), fusionne les entités géographiques/thématiques par ordre de fréquence et expose `sources` (en O(n) via `dict.fromkeys`) et `primary_region`.
- **`DigestReport`** : encapsule le résultat complet d'un digest (`generated_at`, `lookback_hours`, `total_articles`, `total_clusters`, `top_stories`, `by_region`, `country_counts`, `topic_counts`, `all_clusters`) et expose `iter_unique_clusters()` pour itérer sans doublon sur l'ensemble des événements du rapport.

### Schéma SQLite ([geowatch/storage.py](geowatch/storage.py))

```mermaid
erDiagram
    articles {
        TEXT id PK
        TEXT canonical_url
        TEXT url
        TEXT title
        TEXT title_fr
        TEXT summary
        TEXT summary_fr
        TEXT source_name
        TEXT lang
        REAL source_weight
        TEXT region_hint
        TEXT countries_json
        TEXT regions_json
        TEXT organizations_json
        TEXT topics_json
        TEXT matched_keywords_json
        REAL base_score
        TEXT published_at "Indexé DESC"
        TEXT fetched_at
    }

    sent_alerts {
        TEXT alert_key PK
        TEXT title
        REAL score
        TEXT sent_at
    }

    digests {
        TEXT digest_date PK
        INTEGER total_articles
        INTEGER total_clusters
        TEXT generated_at
    }
```

Points clés de la couche de persistance :
- **Mode WAL** (`PRAGMA journal_mode=WAL`) configuré à l'initialisation pour la concurrence entre serveur Web et collectes.
- **Batch upsert non destructif** : détection en lot des IDs déjà présents (par tranches de 500) + `executemany` avec `ON CONFLICT(id) DO UPDATE`, conservant le meilleur `base_score` et préservant les traductions `title_fr` / `summary_fr` en cache. `update_translations()` persiste également toute détection ou correction de la langue d'origine (`lang`).
- **Migration automatique** : ajoute dynamiquement `title_fr` et `summary_fr` sur les anciennes bases SQLite via `PRAGMA table_info(articles)`.
- **Statistiques typées (`StorageStats`)** : une seule connexion SQLite et agrégation via `collections.Counter`.
- **Purge automatique** : `prune_old_articles(retention_days)` supprime les articles et alertes au-delà de la fenêtre de rétention (30 jours par défaut).

---

## 5. Pipeline de traitement détaillé

### 5.1 Collecte multi-sources

- **Utilitaires HTTP communs** ([geowatch/http_utils.py](geowatch/http_utils.py)) : `create_http_session()` et `read_limited_bytes()` (plafond **5 MiB** contrôlé sur `Content-Length` puis sur le flux réel).
- **RSS / Atom / RDF** ([geowatch/sources/rss.py](geowatch/sources/rss.py)) :
  - Téléchargement parallèle (`ThreadPoolExecutor`, jusqu'à `max_workers` threads).
  - Parseur XML agnostique aux namespaces supportant RSS 2.0, Atom et RDF 1.0 avec construction factorisée `_build_article()`.
  - Nettoyage HTML, décodage d'entités, troncature propre sur frontière de mot (280 car. titre, 450 car. résumé), parsing des dates RFC 2822 et ISO 8601 en UTC.
- **GDELT 2.0 Doc API** ([geowatch/sources/gdelt.py](geowatch/sources/gdelt.py)) :
  - Appels parallèles (max 4 workers) en mode `ArtList`, format JSON, tri `HybridRel`.
  - Normalisation automatique de la langue source via `normalize_lang_code()` et parsing du format `seendate`.
- **Résilience** : toute erreur réseau ou de parsing (`RequestException`, `ET.ParseError`, `JSONDecodeError`, `ValueError`) sur un flux est journalisée sans interrompre le reste de la collecte.

### 5.2 Détection géographique ([geowatch/geo.py](geowatch/geo.py))

- **154 pays** répartis en **6 régions** (`Europe`, `Amériques`, `Moyen-Orient & Afrique du Nord`, `Afrique subsaharienne`, `Asie-Pacifique`, `Institutions internationales`) et **12 organisations** (`ONU`, `Union européenne`, `OTAN`, `BRICS`, `G7 / G20`, `Union africaine`, `ASEAN`, `FMI / Banque mondiale`, `OPEP`, `CPI / CIJ`, `OMC`, `AIEA`).
- **Variantes FR / EN / IT** : noms de pays, gentilés, capitales et institutions emblématiques (*Élysée*, *White House*, *Pentagon*, *Kremlin*, *Palazzo Chigi*, *Quirinale*…).
- **Anti-faux-positifs** : regex précompilées triées par longueur décroissante avec frontières Unicode `(?<!\w)...(?!\w)`, et séparation stricte entre termes insensibles à la casse et **sigles/noms sensibles à la casse** (`US`, `UK`, `UE`, `EU`, `ONU`, `NATO`, `Nato`, `Mosca`, `RDC`, `UAE`…).
- **Priorisation** : les occurrences dans le titre ont un poids **×2** par rapport au résumé.

### 5.3 Classification thématique & Scoring ([geowatch/classifier.py](geowatch/classifier.py))

1. **Exclusions** (`is_excluded`) : écarte les articles contenant un terme de `filters.exclude_keywords` (avec regex frontières de mot mises en cache via `lru_cache`).
2. **5 thématiques précompilées (184 mots-clés FR/EN/IT)** :
   - *Conflits & Sécurité* (45) · *Diplomatie & Traités* (35) · *Politique & Élections* (41) · *Économie & Sanctions* (31) · *Crises humanitaires & Climat* (32).
3. **Calcul du `base_score` (0 à 100)** via des constantes nommées et des helpers dédiés (`_score_topics`, `_count_critical_hits`, `_compute_base_score`) :
   - Base source : `12.0 × source_weight`
   - Bonus thématique : `poids × 1.2` (titre) ou `poids × 0.65` (résumé), plafonné à `26.0` par thème et `38.0` au cumul.
   - Bonus mots-clés critiques (`config.yaml`, 44 termes, frontières de mot) : `+9.0` par mot-clé (plafond `22.0`).
   - Bonus géopolitique : `+8.0` si `>= 2` pays (`+4.0` si 1 pays), `+5.0` si organisation internationale.
   - Décroissance temporelle douce :
     `recency_factor = exp(-age_hours / 26.0)`
     `base_score = min(100.0, base * (0.55 + 0.45 * recency_factor))`

### 5.4 Traduction automatique & Cache ([geowatch/translator.py](geowatch/translator.py))

- **Source de vérité unique** : `_LANGUAGE_SPECS` définit en un seul endroit les 29 langues (code ISO-639-1, libellé français, drapeau emoji et alias).
- **Traduction en 2 passes** pour minimiser les appels HTTP :
  1. **Titres uniquement** avant le clustering (`translate_articles_titles`) afin de rapprocher les dépêches multilingues.
  2. **Résumés des articles principaux** uniquement après sélection des clusters retenus (`translate_report_summaries` / `engine.translate_and_cache`).
- **Traduction par lots (*batching*) & parallélisme maîtrisé** (`_partition_batches`, `_execute_batched_default_jobs`) :
  - Déduplication des textes identiques (`_collect_translation_jobs`) et court-circuit pour le français natif.
  - Regroupement par langue en lots bornés (**max 12 éléments**, **max 2 800 caractères**) envoyés en 1 requête POST via `clients5.google.com/translate_a/t` (`dict-chrome-ex`), avec repli lot sur `translate.googleapis.com/translate_a/single` (`gtx`) encadré par des marqueurs numériques symétriques stricts (`[[[900000]]]`).
  - Exécution parallèle plafonnée à `_MAX_TRANSLATE_WORKERS = 4` avec **sessions HTTP persistantes par thread** (`threading.local()`) et User-Agent navigateur standard pour éviter le throttling `HTTP 429`.
- **Cascade de 4 fournisseurs gratuits & retry** (`_try_provider_cascade`, `_request_with_retry`) en repli individuel :
  1. **Google Translate `gtx`** (`translate.googleapis.com/translate_a/single`, POST) ;
  2. **Google Translate `clients5`** (`clients5.google.com/translate_a/t`, POST) ;
  3. **Google Translate mobile HTML** (`translate.google.com/m`, GET + extraction `.result-container`) ;
  4. **MyMemory** (`api.mymemory.translated.net/get`) avec **découpage UTF-8 intelligent en segments ≤ 450 octets** (`_split_text_for_mymemory` sur frontières de phrases/mots), contrôle strict `responseStatus == 200` et rejet des messages d'erreur (`_MYMEMORY_ERROR_MARKERS`).
  - Retry avec **backoff exponentiel + jitter** sur `HTTP 429` et `5xx` (`500`, `502`, `503`, `504`, respectant l'en-tête `Retry-After`) et erreurs réseau.
  - Si la langue déclarée ne correspond pas au texte réel (ex. dépêche anglaise dans un flux italien), nouvelle tentative automatique avec `sl=auto`. Un échec n'est jamais mis en cache.
- **Heuristique linguistique FR/EN/IT & auto-guérison du cache SQLite** :
  - `detect_likely_language()` (sans dépendance : 87 marqueurs EN, 89 IT, 115 FR + élisions/contractions) corrige les articles faussement étiquetés `lang='fr'` (ex. flux GDELT francophone) afin qu'ils soient traduits et affichent leur véritable drapeau d'origine ;
  - `_is_valid_translation()` et `_needs_translation()` détectent et retraduisent automatiquement les échos non traduits (texte identique à l'original) ainsi que d'éventuels messages d'erreur MyMemory stockés en cache.

### 5.5 Clustering multi-sources & Alertes critiques ([geowatch/clustering.py](geowatch/clustering.py))

- **Normalisation** : décomposition Unicode NFKD (sans accents), minuscules, filtrage de 94 stopwords FR/EN/IT.
- **Mesure de similarité** : `rapidfuzz.fuzz.token_set_ratio` (fallback stdlib Jaccard + `SequenceMatcher`).
- **Structure `_ArticleGroup`** : pré-calcule les ensembles (`frozenset`) de pays, organisations et thématiques du lead pour accélérer les comparaisons.
- **Seuil adaptatif** (`_effective_similarity_threshold`, base `62`, plancher `46`, fenêtre temporelle `36h`) :
  - `-8` si pays commun (`-4` supplémentaires si `>= 2` pays ou organisation commune) ;
  - `-5` si organisation commune seule ;
  - `-4` pour les paires cross-lingues traduites partageant une entité géo/org et une thématique.
- **Bonus de corroboration multi-sources** (`_corroboration_bonus`) :
  - 2 sources : `+14` · 3 sources : `+23` · `>= 4` sources : `min(35, 23 + (n - 3) × 5)`.
  - `cluster_score = min(100.0, lead.base_score + corroboration_bonus)`.
- **Critère d'alerte critique** (`_is_cluster_critical`) : `(score >= 70.0 et source_count >= 2)` ou `score >= 85.0`.
- **Construction du digest** : filtre `score >= 20.0`, sélectionne 30 *À la Une*, répartit jusqu'à 6 événements par région (en limitant les doublons avec la Une tout en garantissant au moins 2 entrées par région) et calcule les classements `country_counts` (top 15) et `topic_counts` (top 10).

---

## 6. Interface Web & Serveur HTTP local

### Fonctionnement dual (Statique vs Live)

L'interface dans `docs/` est strictement découplée du backend Python :
- **GitHub Pages (statique)** : lit `docs/data.json` (`live_mode: false`), masque le bouton *Actualiser la veille*.
- **Serveur local (`geowatch web`)** : [geowatch/web.py](geowatch/web.py) sert `docs/` via `GeoWatchHandler` (classe au niveau module appuyée sur `_GeoWatchHTTPServer`), génère `/data.json` à la volée (`live_mode: true`) via `engine.build_current_report()` et expose `POST /api/refresh`.

### Endpoints HTTP ([geowatch/web.py](geowatch/web.py))

| Route | Méthode | Rôle | Codes HTTP |
| :--- | :--- | :--- | :--- |
| `/` et assets statiques | `GET` | Sert `index.html`, `style.css`, `favicon.svg`, `js/*.js` depuis `docs/` | `200`, `404` |
| `/data.json`, `/api/digest.json` | `GET` | Retourne le digest courant en JSON dédupliqué (`live_mode: true`) | `200` |
| `/health` | `GET` | Healthcheck (`{"status": "ok"}`) | `200` |
| `/api/refresh` | `POST` | Lance une collecte (`run_check(send_alerts=False)`) et met à jour les fichiers locaux | `200`, `403`, `429` |

### Séquence de rafraîchissement live

```mermaid
sequenceDiagram
    participant B as Navigateur (app.js)
    participant S as Serveur HTTP (web.py)
    participant E as GeoWatchEngine
    participant DB as SQLite (storage.py)

    B->>S: POST /api/refresh (X-GeoWatch-Request: 1)
    S->>S: Contrôle anti-CSRF + acquire(refresh_lock)
    S->>E: run_check(send_alerts=False)
    E->>DB: save_articles() + prune_old_articles()
    S->>E: build_current_report()
    S->>S: local_notifier.save_digest()
    S-->>B: 200 JSON {fetched_count, new_count, total_clusters}
    B->>S: GET /data.json?t=...
    S-->>B: 200 JSON dédupliqué
    B->>B: hydrateData() → renderMetadataAndControls() → renderContent()
```

### Organisation des modules front-end (`docs/js/`)

- **[docs/js/theme-init.js](docs/js/theme-init.js)** : exécuté dans `<head>` avant le premier rendu pour positionner `data-theme` et `data-theme-mode` sans flash visuel.
- **[docs/js/theme.js](docs/js/theme.js)** : menu dépliant *Système / Clair / Sombre*, persistance `localStorage`, écoute `prefers-color-scheme`, accessibilité ARIA et navigation clavier (`handleButtonKeydown`, `handleMenuKeydown`).
- **[docs/js/sanitize.js](docs/js/sanitize.js)** : fonctions dédiées `escapeHtml()` et `sanitizeUrl()` (validation stricte `http:`/`https:`).
- **[docs/js/format.js](docs/js/format.js)** : mise en forme éditoriale en français (`pluralize`, `cleanSourceName`, `cleanCountryName`, `formatEditionHeadingDate`, `formatArticleTime`, `formatShortClock`, `isClusterTranslated`, `getSecondarySources`).
- **[docs/js/regions.js](docs/js/regions.js)** : table canonique `REGION_COUNTRIES` alignée sur `geowatch/geo.py` (`getCountryRegion`, `buildCountryCountsForRegion`) permettant de n'afficher que les pays appartenant géographiquement à la région sélectionnée.
- **[docs/js/flags.js](docs/js/flags.js)** : 29 drapeaux vectoriels SVG rendus de manière homogène sur tous les OS, avec infobulle distinguant un article traduit d'un article resté en langue d'origine.
- **[docs/js/share.js](docs/js/share.js)** : construction sécurisée de liens `mailto:` par événement (`buildClusterMailtoHref`, recherche binaire UTF-16 plafonnée à 1 800 caractères sans couper de paire de substitution) et icône SVG de copie de lien (`COPY_LINK_ICON_SVG`).
- **[docs/js/components.js](docs/js/components.js)** : fonctions pures de rendu HTML (`renderStory`, `renderTopStoriesLayout`, `renderRegionBlock`, `renderTopicOptions`, `renderRegionTabs`, `renderCountryLinks`, `renderFooterSources`) avec cartes uniformes *À la Une*, fil de dépêches par région et liste des rédactions du colophon.
- **[docs/js/app.js](docs/js/app.js)** : chargement et hydratation de `data.json` avec pré-calcul de `_searchText`, filtrage multi-critères instantané (avec bulles de pays dynamiques par région), tri *Par importance / Plus récents*, masquage optionnel des sujets de la Une dans les régions, copie de lien, raccourci clavier `/` et actualisation live.

---

## 7. Interface CLI & Mode Daemon

Points d'entrée : `python3 -m geowatch [options] <commande>` ou `geowatch [options] <commande>`.
Architecture interne ([geowatch/cli.py](geowatch/cli.py)) : table de dispatch `_COMMANDS` vers 6 handlers dédiés (`_cmd_digest`, `_cmd_web`, `_cmd_check`, `_cmd_watch`, `_cmd_search`, `_cmd_stats`).

| Sous-commande | Options | Description |
| :--- | :--- | :--- |
| `digest` | `--no-collect`, `--json-out <path>`, `--html-out <path>` | Collecte les actualités (sauf `--no-collect`), génère `output/digests/YYYY-MM-DD.{md,html}` + `output/latest.{md,html}`, enregistre le digest en base et écrit les sorties additionnelles demandées. |
| `web` | `--host`, `--port`, `--no-collect` | Effectue une collecte initiale (sauf `--no-collect`) puis démarre l'interface Web locale (défaut `http://127.0.0.1:8088`). |
| `check` | `--dry-run` | Collecte, détecte les clusters critiques sur 24h, traduit leurs résumés, journalise dans `output/alerts/YYYY-MM-DD.log` (max 5 par cycle, sans doublon) et affiche les alertes. |
| `watch` | — | Daemon continu (arrêt propre sur `SIGINT`/`SIGTERM`) : `run_check()` toutes les 30 min et digest quotidien automatique à `08:00` heure locale. |
| `search` | `--country`, `--topic`, `--query`, `--hours` (168), `--limit` (20) | Interroge l'historique SQLite local (titres/résumés originaux et traduits FR). |
| `stats` | `--hours` (24) | Affiche les statistiques de veille typées (`StorageStats` : articles totaux/récents, alertes, digests, top pays et régions). |

---

## 8. Configuration (`config.yaml` & `.env`)

Chargée par [geowatch/config.py](geowatch/config.py) avec surcharge optionnelle via `.env` local (sans écraser l'environnement existant), variable `GEOWATCH_TIMEZONE`, tolérance aux sections YAML vides (`None`) et validation stricte de `digest_time` (`HH:MM`).

| Section | Paramètres principaux (défauts dans `config.yaml`) |
| :--- | :--- |
| `general` | `timezone` (`Europe/Paris`), `digest_time` (`08:00`), `check_interval_minutes` (`30`), `digest_lookback_hours` (`24`), `request_timeout_seconds` (`15`), `max_workers` (`8`), `retention_days` (`30`), `database_path` (`data/geowatch.db`), `output_dir` (`output`) |
| `web` | `host` (`127.0.0.1`), `port` (`8088`) |
| `translation` | `enabled` (`true`), `timeout_seconds` (`8`) |
| `alerts` | `enabled` (`true`), `min_cluster_score` (`70.0`), `min_sources_for_alert` (`2`), `single_source_override_score` (`85.0`), `max_alerts_per_check` (`5`), `critical_keywords` (44 termes FR/EN/IT) |
| `digest` | `top_stories_count` (`30`), `max_per_region` (`6`), `min_cluster_score` (`20.0`), `save_markdown` (`true`), `save_html` (`true`) |
| `clustering` | `similarity_threshold` (`62`), `time_window_hours` (`36`) |
| `gdelt` | `enabled` (`true`), `max_records_per_query` (`35`), `timespan` (`24h`), 3 requêtes (*Diplomacy & Summits* EN, *Major Crises & Elections* EN, *Francophone Monde* FR) |
| `rss_feeds` | 17 sources : France 24 (FR & EN), RFI, Le Monde, Courrier International, BBC World, Al Jazeera, Deutsche Welle, Il Sole 24 Ore (IT), La Repubblica (IT), ONU Info, UN News, NPR World, Africanews, MercoPress, Channel NewsAsia, ABC News Australia |
| `filters` | `include_topics` (`[]`), `exclude_keywords` (12 termes : horoscope, sport, people, cuisine…) |

---

## 9. Sécurité & Durcissement défensif

Les protections suivantes sont en place et couvertes par [tests/test_security.py](tests/test_security.py) :

- **Assainissement strict des URLs** : `sanitize_http_url()` (Python) et `sanitizeUrl()` ([docs/js/sanitize.js](docs/js/sanitize.js)) rejettent tout schéma autre que `http`/`https` (`javascript:`, `data:`, `vbscript:`, `file:`, URLs protocol-relative).
- **Protection XSS & CSP** : auto-échappement Jinja2 (`Environment(autoescape=True)`), `escapeHtml()` systématique dans le rendu JS, aucun script inline, et Content Security Policy stricte (`default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`).
- **En-têtes HTTP de sécurité** : `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` restrictive, `Cache-Control: no-store`, et en-tête `Server: GeoWatch` masquant la version Python.
- **Anti-traversée & fichiers cachés** : `_resolve_static_file()` résout les chemins canoniquement, vérifie `is_relative_to(STATIC_DIR)` et bloque tout segment commençant par `.` (`/.nojekyll`, `/.env`, `/../config.yaml`).
- **Anti-CSRF & concurrence sur `POST /api/refresh`** : impose `X-GeoWatch-Request: 1`, vérifie `Sec-Fetch-Site`, `Origin` et `Referer` contre `Host` (`403 Forbidden` sinon), et protège la collecte par un `threading.Lock` non bloquant (`429 Too Many Requests` si déjà en cours).
- **Plafonnement des réponses externes** : `read_limited_bytes()` impose une limite de **5 MiB** sur RSS et GDELT (vérification `Content-Length` + cumul réel d'octets lus).

---

## 10. CI/CD, Automatisation & Déploiement

### GitHub Actions & GitHub Pages ([.github/workflows/geowatch.yml](.github/workflows/geowatch.yml))

1. Déclenchement automatique **toutes les 6 heures** (`cron: "15 1,7,13,19 * * *"`, soit `01:15`, `07:15`, `13:15` et `19:15 UTC`) ou manuel (`workflow_dispatch`), protégé par un verrou `concurrency` (`geowatch-pages-update`, `cancel-in-progress: false`).
2. Environnement Ubuntu + Python `3.12` + `pip install -r requirements.txt`.
3. Restauration/sauvegarde du cache `actions/cache@v4` sur `data/geowatch.db` (préserve les articles récents et les traductions françaises).
4. Exécution de `python -m geowatch digest --json-out docs/data.json`.
5. Commit et push automatique sur `main` si `docs/data.json` a évolué, déclenchant la mise à jour de GitHub Pages (`/docs`).

### Exploitation locale

```bash
# Installation
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Lancer l'interface Web interactive
python3 -m geowatch web

# Générer un digest ponctuel + mettre à jour docs/data.json
python3 -m geowatch digest --json-out docs/data.json

# Lancer en mode continu (daemon)
python3 -m geowatch watch
```

---

## 11. Tests & Perspectives d'évolution

### Suite de tests (`python3 -m unittest discover -s tests -v`)

Les fixtures partagées (`temp_config`, `running_web_server`) sont centralisées dans [tests/helpers.py](tests/helpers.py).

| Suite | Nb tests | Couverture |
| :--- | :---: | :--- |
| [tests/test_geo_and_classifier.py](tests/test_geo_and_classifier.py) | 5 | Pays/organisations, anti-faux-positifs (`Mali`, `nato`), scoring critique, exclusions, sources italiennes. |
| [tests/test_sources_and_storage.py](tests/test_sources_and_storage.py) | 5 | Parsing RSS 2.0/Atom, GDELT, déduplication SQLite, recherche, anti-doublon alertes, purge de rétention, robustesse YAML vide & `parse_digest_time`, repli `timeutils` UTC. |
| [tests/test_engine_and_clustering.py](tests/test_engine_and_clustering.py) | 3 | Clustering multi-sources, fusion multilingue FR/EN, cycle complet `check` + `digest` + assertions CLI `search`/`stats`. |
| [tests/test_translator_and_cards.py](tests/test_translator_and_cards.py) | 10 | Normalisation langues/drapeaux, déduplication, migration SQLite legacy & cache, cohérence compteurs/clusters, détection FR/EN/IT & correction d'articles mal étiquetés, auto-guérison d'échos/erreurs en cache, cascade 4 fournisseurs + retry + chunking MyMemory (450 o), rejet des erreurs MyMemory, batch `clients5` et drapeaux en régions/sans résumé. |
| [tests/test_web.py](tests/test_web.py) | 1 | Endpoints `/health`, `/api/refresh`, `/`, assets statiques CSS/JS (`app.js`, `sanitize.js`, `theme.js`, `share.js`), `/data.json` et `/api/digest.json`. |
| [tests/test_security.py](tests/test_security.py) | 6 | Validation URL, filtrage schémas dangereux, anti-traversée, limites 5 MiB, CSP/en-têtes, anti-CSRF (`403`), concurrence (`429`). |
| **Total** | **30** | **30 / 30 OK** (~1,3 s, aucun appel réseau externe) |

### Perspectives d'évolution recommandées

- **Workflow CI sur push/PR** : ajouter un job GitHub Actions exécutant `python -m unittest discover -s tests -v` et `ruff check` à chaque modification.
- **Tests unitaires JavaScript natifs** : ajouter des tests `node --test` dédiés à `docs/js/sanitize.js`, `format.js`, `regions.js`, `share.js`, `flags.js`, `components.js` et `theme.js`.
- **Ouverture linguistique supplémentaire** : l'architecture modulaire (`geo.py`, `classifier.py`, `clustering.py`, `translator.py`) permet d'ajouter facilement d'autres langues européennes ou internationales (ex. espagnol, allemand).
