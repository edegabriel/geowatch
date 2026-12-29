# 🌍 GeoWatch — Bot de veille sur les relations internationales & actualités mondiales

**GeoWatch** est un bot Python de veille géopolitique et d'actualités mondiales **100 % déterministe (sans LLM)** : il agrège des flux RSS internationaux et l'API gratuite **GDELT 2.0**, détecte automatiquement les pays, régions et institutions internationales mentionnés, classe les sujets par règles/mots-clés, regroupe les articles parlant d'un même événement (*clustering* multi-sources) et produit :
1. **Un digest quotidien** structuré (*À la Une mondiale* + *Tour du monde par grande région*) en **JSON** (site Web), **Markdown** et **HTML**.
2. **Des alertes critiques** en quasi temps réel lorsqu'un événement majeur est détecté et/ou corroboré par plusieurs médias internationaux.

> Pour l'architecture détaillée, l'historique complet des étapes du projet et les spécifications techniques, consultez [DOCUMENTATION.md](DOCUMENTATION.md).

---

## Architecture du projet

```
.
├── .github/workflows/
│   └── geowatch.yml            # Automatisation GitHub Actions + GitHub Pages
├── config.yaml                 # Sources RSS mondiales, requêtes GDELT, seuils & horaires
├── docs/                       # Interface Web éditoriale découplée (HTML / CSS / JS) pour GitHub Pages & serveur local
│   ├── index.html              # Structure HTML sémantique (masthead, filtres, Une, fil régional, colophon)
│   ├── style.css               # Design éditorial (thème clair blanc / thème sombre bleu, cartes contrastées)
│   ├── favicon.svg             # Monogramme / icône locale (compatible CSP `'self'`)
│   ├── data.json               # Données générées par le bot
│   └── js/
│       ├── app.js              # Chargement JSON, filtres dynamiques, tri, raccourci `/`, copie de lien, refresh live
│       ├── components.js       # Rendu éditorial des cartes, onglets régionaux, bulles pays, dépêches & colophon
│       ├── format.js           # Pluralisation française, nettoyage des noms de médias/pays et dates naturelles
│       ├── regions.js          # Table canonique Pays → Région pour filtrer dynamiquement les pays par région
│       ├── sanitize.js         # Échappement HTML et validation d'URLs http(s)
│       ├── flags.js            # Drapeaux SVG par langue d'origine (tooltip adapté si traduit)
│       ├── share.js            # Partage sécurisé par lien mailto: et icône de copie de lien
│       ├── theme-init.js       # Pré-initialisation du thème (anti-FOUC)
│       └── theme.js            # Menu déroulant Système / Clair / Sombre
├── geowatch/
│   ├── cli.py                  # Interface ligne de commande (`digest`, `web`, `check`, `watch`, `search`, `stats`)
│   ├── config.py               # Chargement YAML + .env
│   ├── timeutils.py            # Utilitaires fuseaux horaires & dates
│   ├── http_utils.py           # Sessions HTTP & lecture streamée plafonnée (5 MiB)
│   ├── models.py               # Modèles Article, NewsCluster, DigestReport
│   ├── geo.py                  # Détection des pays du monde (FR/EN/IT), régions et organisations (ONU, OTAN, UE, BRICS...)
│   ├── classifier.py           # Classification thématique et scoring d'importance par règles/mots-clés
│   ├── clustering.py           # Déduplication & regroupement multi-sources
│   ├── translator.py           # Traduction FR par lots & cascade 4 fournisseurs, détection FR/EN/IT & drapeaux d'origine
│   ├── storage.py              # Base SQLite locale (historique, déduplication, cache de traduction, anti-doublon d'alertes)
│   ├── renderers.py            # Génération JSON, Markdown, HTML autonome et alertes console
│   ├── templates/
│   │   └── digest_standalone.html # Template HTML autonome pour archives locales
│   ├── web.py                  # Serveur Web local (`docs/` + `/data.json`, `/api/digest.json`, `/api/refresh`)
│   ├── engine.py               # Orchestrateur + boucle daemon
│   ├── sources/
│   │   ├── rss.py              # Collecteur RSS 2.0 / Atom / RDF (parallèle)
│   │   └── gdelt.py            # Collecteur GDELT Project 2.0 Doc API (sans clé API)
│   └── notifiers/
│       └── local_file.py       # Rapports locaux dans ./output/
└── tests/                      # Suite de tests unitaires et d'intégration (`unittest`)
```

---

## Installation

Prérequis : Python **3.11+**.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> Le bot fonctionne immédiatement en local et écrit ses rapports dans `output/latest.md`, `output/latest.html`, `output/digests/YYYY-MM-DD.*` et `output/alerts/YYYY-MM-DD.log`.

---

## Utilisation

### 1. Générer le digest quotidien immédiatement
```bash
python3 -m geowatch digest
```
Options utiles :
- `--no-collect` : régénère le digest depuis la base SQLite déjà collectée.
- `--json-out docs/data.json` : met à jour les données JSON du site Web statique (idéal pour GitHub Pages).

### 2. Ouvrir l'interface Web interactive en local
```bash
python3 -m geowatch web
```
Puis ouvrez **http://127.0.0.1:8088** dans votre navigateur (onglets régionaux avec bulles de pays dynamiques par région, filtres par thématique/alertes, tri par importance ou date, recherche instantanée via `/`, copie de lien et bouton *Actualiser la veille*).

Options : `--port 8090` (ou `web.port` dans `config.yaml`), `--host 0.0.0.0`, `--no-collect`.

### 3. Vérifier les alertes critiques maintenant
```bash
python3 -m geowatch check
```
Ou en mode test sans envoi externe :
```bash
python3 -m geowatch check --dry-run
```

### 4. Lancer le bot en continu (digest à 08h00 + check toutes les 30 min)
```bash
python3 -m geowatch watch
```

### 5. Interroger l'historique local
```bash
python3 -m geowatch search --country Ukraine --hours 48
python3 -m geowatch search --topic "Diplomatie" --query "sommet"
python3 -m geowatch stats --hours 24
```

---

## Mettre sur GitHub & publier la page Web gratuitement (GitHub Pages)

Un workflow GitHub Actions est déjà prêt dans `.github/workflows/geowatch.yml`.

1. Initialisez le dépôt et poussez-le sur GitHub :
   ```bash
   git init
   git add .
   git commit -m "Initial commit: GeoWatch international news bot"
   git branch -M main
   git remote add origin https://github.com/<votre-compte>/<votre-repo>.git
   git push -u origin main
   ```
2. Sur GitHub, allez dans **Settings → Pages** :
   - **Source** : `Deploy from a branch`
   - **Branch** : `main` / `/docs`
3. Toutes les 6 heures (`01:15`, `07:15`, `13:15` et `19:15` UTC — ou manuellement via l'onglet **Actions → GeoWatch Digest & Pages → Run workflow**), GitHub mettra automatiquement à jour `docs/data.json` et votre page web sera accessible à l'adresse :
   `https://<votre-compte>.github.io/<votre-repo>/`

---

## Personnalisation (`config.yaml`)

- **Sources RSS (`rss_feeds`)** : ajoutez ou retirez des flux RSS/Atom/RDF et ajustez leur `weight`.
- **GDELT (`gdelt.queries`)** : modifiez les requêtes thématiques pour capter tous les pays en français/anglais.
- **Digest (`digest`)** : ajustez `top_stories_count` (défaut `30`), `max_per_region` (défaut `6`) et `min_cluster_score` (défaut `20.0`).
- **Traduction (`translation`)** : activez/désactivez la traduction automatique FR (`enabled`, défaut `true`) et ajustez `timeout_seconds` (défaut `8`).
- **Alertes critiques (`alerts`)** : ajustez `min_cluster_score` (défaut `70.0`), `min_sources_for_alert` (défaut `2`) et `critical_keywords`.
- **Filtres (`filters`)** : définissez `exclude_keywords` (sport, people...) ou `include_topics` pour cibler certains thèmes.

---

## Exécution automatisée via `cron` ou `systemd`

Exemple `cron` (si vous préférez `cron` au mode `watch`) :
```cron
# Vérification des alertes critiques toutes les 30 minutes
*/30 * * * * cd /home/enzo/Perso/bot_doc && /usr/bin/python3 -m geowatch check >/dev/null 2>&1
# Digest quotidien à 08h00
0 8 * * * cd /home/enzo/Perso/bot_doc && /usr/bin/python3 -m geowatch digest >/dev/null 2>&1
```

---

## Tests

```bash
python3 -m unittest discover -s tests -v
```
