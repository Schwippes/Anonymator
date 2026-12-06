# Anonymator — État du projet & comment continuer

> Point de reprise unique. Lis ce fichier en premier quand tu rouvres le projet (y compris depuis un autre PC).
> Dernière mise à jour : **2026-12-03**. Les anciens fichiers `handoff-*.md` sont rangés dans
> [`docs/archives/`](archives/) : ce qu'ils contenaient d'encore utile est repris ici.

---

## En bref

Application locale d'**anonymisation** de texte, de fichiers bureautiques et comptables, de PDF et d'images.
Depuis la `v0.11.0`, elle sait aussi **pseudonymiser** (`[PERSONNE_1]`…) et
remettre les vrais noms dans une réponse d'IA collée, à partir d'une table **en mémoire seulement**. Interrupteur
coupé, le masquage reste non réversible comme avant. Windows, plus un build macOS Apple Silicon jamais encore exécuté (voir plus bas).
Diffusée en **deux éditions verrouillées** au fonctionnement identique : **Cum'Anonyme** (CUMA, vert) et
**CAP'nonyme** (CAP Consulting, bleu). Licence **AGPL-3.0** (imposée par PyMuPDF), dépôt public, monétisation par
la **prestation** (installation, règles métier, formation), jamais par la vente de licences.

Développement piloté par specs puis plans (`docs/superpowers/`), en TDD, exécution par sous-agents avec revue
(skill `superpowers:subagent-driven-development`).

| Repère | Valeur au 2026-12-03 |
|---|---|
| Version courante | **`0.13.0`** du 2026-12-06 : nom du fichier produit masqué, moins de faux positifs, nom seul, BIC, villes (`anonymator/__init__.py` = source de vérité, dupliquée dans `pyproject.toml`) |
| Tags posés | `v0.2.0` → `v0.10.0`, sans trou (`v0.5.2` n'a jamais existé : son contenu est parti en `v0.6.0`) |
| Diffusé sur pCloud | **`v0.8.1`** — la `v0.9.1` est buildée mais **pas encore déposée** ; la `v0.10.0` n'est **pas buildée** (voir « À faire en premier ») |
| `main` depuis `v0.13.0` | rien |
| Tests | `1131 passed, 1 failed, 15 deselected` sur le PC de build (2026-12-04, `v0.12.0` ; l'échec, un test qui voyait le vrai cache GLiNER du poste, est corrigé dans le commit de release). Les 15 désélectionnés sont les tests `integration`. Voir l'encadré ci-dessous |

> ⚠️ **Nombre de tests.** Ce fichier a longtemps affiché des comptes faux ou figés (637, 815, 826…). Le compte
> dépend de la branche et des paquets installés. **Ne pas se fier aux nombres absolus** des plans ou de ce
> fichier : relever son point de départ par un `pytest -q` et raisonner en écarts. La seule règle qui tienne :
> le compte ne baisse jamais. Les 7 désélectionnés sont les tests `integration` (6 OCR, 1 GLiNER).

---

## Fonctionnalités livrées (toutes sur `main`)

| Chantier | Version |
|---|---|
| Moteur de détection & anonymisation texte (Plan 1) | — |
| E/S fichiers txt/csv/xlsx + rapport d'audit côté moteur (Plan 2) | — |
| Application PySide6 (Plan 3) | — |
| Packaging PyInstaller + 1er téléchargement du modèle (Plan 4) | — |
| GLiNER « zéro friction » : non bloquant, mode dégradé, téléchargement guidé | — |
| Support PDF natifs : caviardage réel + extraction texte | `v0.2.0` |
| Anonymisation Office `.docx` / `.pptx` + purge des métadonnées | `v0.3.0` |
| Marques verrouillées CAP / CUMA (build paramétré par marque) | `v0.4.0` |
| Colonnes + revue XLSX (plan par colonne, forçage manuel, revue feuille par feuille) | `v0.5.0` / `v0.5.1` |
| Fiabilité du masquage : audit des fuites par format, purge métadonnées Excel | `v0.6.0` / `v0.7.0` |
| Invitation (facultative) à s'enregistrer | `v0.8.0` |
| **Mode Image** (OCR embarqué + tracé manuel) + quatre correctifs de détection | `v0.9.0` (jamais diffusée) → **`v0.9.1`** |
| Règles métier utilisateur, éclatement des Paramètres, refonte des écrans et du thème CAP | — |
| PDF : OCR des images posées dans les pages, refus du texte vectorisé et des PDF mixtes ; seconde analyse, Réglages, bouton « Remise à zéro » | **`v0.10.0`** (taguée, pas buildée) |
| Pseudonymes numérotés (Texte, Fichier, PDF) + page « Réponse de l'IA » | **`v0.11.0`** |
| Revues de sécurité de chaque écran (PR #11 à #22) + page « Nouveautés » dans À propos | **`v0.12.0`** |
| Nom du fichier produit masqué, faux positifs, nom de famille seul, BIC, villes `[VILLE_x]` (PR #27 à #29) | **`v0.13.0`** |
| Build macOS Apple Silicon (workflow CI) | code sur `main`, **jamais exécuté** |
| Landing page Cum'Anonyme (`html/index.html`) et doc utilisateur Notion | publiées |

Le détail par version et l'inventaire des composants embarqués sont dans `docs/RELEASE.md`.

---

## À faire en premier : builder et déposer la `v0.10.0`

La `v0.10.0` est taguée le 2026-12-03 **sans build** (choix de Guillaume). La builder depuis le tag `v0.10.0`
(procédure `docs/RELEASE.md`) puis la déposer sur pCloud ; elle remplace la `v0.9.1` ci-dessous, qui n'a jamais
été déposée. Historique :

La `v0.9.1` est taguée et buildée ; il reste à **déposer les deux archives sur le partage pCloud**. Tant que ce
n'est pas fait, les utilisateurs téléchargent la `v0.8.1`, qui porte **quatre défauts de détection** corrigés
depuis : IBAN et NIR à espaces insécables non masqués (cas courant en Word et PDF), motif IBAN avalant un mot
voisin, faux numéros de téléphone fabriqués dans un FEC, SIRET écrit par groupes non détecté. Trois d'entre eux
laissaient des données **en clair**. Les archives `v0.9.0`, qui caviardaient la ligne entière au lieu du mot,
ont été supprimées de `dist/` le 2026-09-30.

### Écarts assumés entre les archives `v0.9.1` et `main`

Décision du 2026-10-05, **pas de rebuild pour l'instant** : les archives contiennent `exemples/texte.txt` sous son
ancien nom plutôt que `texte_demo.txt`, et l'écran Image y affiche une valeur à clé fausse décochée **sans la
mention** « ⚠ clé non conforme ». Ni l'un ni l'autre ne change ce qui est caviardé. Ces deux points partiront
avec la version suivante — inutile de rouvrir le sujet.

### Liens publics

- **Téléchargement** (partage pCloud, pointé par les landing pages) :
  <https://e.pcloud.link/publink/show?code=kZGb777ZMvQqHnFYHu5GQNY9hwOaXuABmzA7>
- **Documentation utilisateur** (neutre par édition, à jour en `0.9.1`) :
  <https://capconsulting.notion.site/anonymator-documentation-utilisateur>
  — page source dans la base Notion *CAP Extensions - Documentation*.
- **Landing CAP'nonyme** : <https://cap-consulting.org/capnonyme/> (WordPress, hors dépôt).
- **Landing Cum'Anonyme** : `html/index.html` (autonome, CSS inline, logos base64).

> **Neutralité de marque dans la doc.** La doc utilisateur et le `README.md` sont communs aux deux éditions :
> ils ne nomment **jamais** Cum'Anonyme ni CAP'nonyme, parlent du « projet Anonymator » et désignent
> l'exécutable comme « le `.exe` à la racine du dossier dézippé, qui porte le nom de votre édition ».
> Garder cette règle à chaque mise à jour. Corollaire : les captures de `docs/img/` sont des **visuels CAP**
> (logo incrusté), inutilisables telles quelles dans un document commun.

---

## Reste à faire, par ordre de valeur

1. **Builder la `v0.10.0` depuis son tag et la déposer** sur pCloud à la place de la `v0.9.1` (ci-dessus) : elle
   corrige des sorties PDF en clair (texte des images, texte vectorisé, PDF mixtes). Détail dans `docs/RELEASE.md`.
2. **Validation manuelle des exes des deux marques** : dérouler le scénario GLiNER « zéro friction » (démarrage
   sans modèle → mode dégradé → téléchargement guidé) sur `dist/…/*.exe`, et vérifier le verrou de thème
   (sélecteur masqué).
3. **Lancer le test d'intégration GLiNER** sur un poste de dev :
   `.venv/Scripts/python -m pytest tests/test_ner_integration.py -m integration -v`.
   Le test est écrit ; il n'a **jamais tourné**. Il charge le vrai modèle `urchade/gliner_multi-v2.1`
   (~2,2 Go, téléchargé au premier run dans `~/.cache/huggingface`) alors que tous les autres tests passent
   par `FakeNer`. Le modèle n'a pas changé, mais `gliner`, `transformers` et `torch` ont été mis à jour
   depuis : la non-régression de la détection réelle n'est donc pas vérifiée. Marche à suivre :
   `docs/installation-gliner.md`.
4. **Exposer le rapport d'audit** : `report/audit.py` est prêt et alimenté (y compris la purge des métadonnées
   Office), aucun écran ne propose de l'exporter. Décider où (fin de traitement ? Paramètres ?) et prévenir que
   le rapport contient les **valeurs d'origine en clair**.
5. **Remettre la landing CAP'nonyme à jour** (WordPress) : elle affiche encore « Version 0.4.1 », six formats
   sans le mode Image, Windows seulement, et présente l'export du rapport d'audit comme disponible alors qu'il
   n'a pas d'écran (point 4).
6. **Lancer le PoC macOS** : Actions → `build-macos` → *Run workflow* (20–40 min, smoke test de 30 s inclus).
   Si une wheel manque, passer `python-version` de `3.14` à `3.12` dans le workflow. Décisions déjà prises,
   à ne pas rejouer : **arm64 uniquement** (plus de wheels torch x86_64), **pas de notarisation Apple**
   (procédure `xattr` livrée dans un `LISEZ-MOI.txt`). Détail : `docs/RELEASE.md` § « Build macOS ».
7. **Branches à supprimer** sur `origin` (le cloud ne peut pas supprimer de branche) :
   `claude/unruffled-mcnulty-0fa2b1` (correctif téléphone déjà dans `main`, `2dd7642`) et
   `feat/exemples-documents` (reprise dans `main` avec des SIREN remplacés : ceux d'origine étaient attribués
   à de vraies entreprises).
8. **Bug connu de la landing Cum'Anonyme** : le `<span class="mark">` du `<h1>` est en `white-space:nowrap` et
   **déborde horizontalement sous ~400 px** de large. Corriger sans casser le surlignage orange.

### Dettes techniques et docs en retard

- **`docs/DOCUMENTATION.md` est resté en `v0.5.1`** (pas de mode Image, pas des changements 0.6 → 0.9). La doc
  Notion est la référence utilisateur à jour.
- **La doc Notion dit l'URL désactivée par défaut** : faux depuis la `v0.9.0`, voir « Décisions verrouillées ».
  Même erreur dans la docstring de `Referential.forceable_codes()` (`anonymator/referential.py`).
- **Builds non reproductibles** : `requirements.txt` n'a que des `>=`. Deux builds d'un même tag peuvent embarquer
  des versions différentes de torch, PySide6, PyInstaller… Piste : un `requirements.lock`.
- **API `fitz` dépréciée** : PyMuPDF émet un `FutureWarning` à chaque import de `fitz`. Sans effet aujourd'hui,
  cassera à une montée de version : migrer vers `import pymupdf`.
- **Banc de mesure du rappel OCR** sur images réelles (tâche 1 du plan image, étapes 3-4-6) : non fait, ne bloque
  rien. Il attend 8 images : 2 captures d'écran, 2 scans, 2 photos au téléphone, 2 graphiques.

### Abandonné

- **Installeur Windows (ex-« Plan 5 » : `setup.exe`, raccourcis, signature de code)** — abandonné le
  2026-12-03 : pas de certificat de signature payé. Conséquence assumée : l'avertissement SmartScreen reste,
  et la doc utilisateur explique comment le passer. À rediscuter seulement si le besoin revient.

---

## Carte du code (sur `main`)

```
anonymator/
  model.py            Entity (dataclass span)
  validators.py       Luhn, IBAN mod97, NIR, BIC (pays ISO), code postal FR
  deterministic.py    détecteurs regex+checksum -> Entities
  secrets_detect.py   heuristique d'entropie (mots de passe/secrets)
  textnorm.py         normalisation de texte pour la détection
  merge.py            résolution des chevauchements (déterministe > confiance > longueur)
  ner.py              NerDetector (protocole), FakeNer (tests), NullNer (mode dégradé), GlinerDetector (réel, torch paresseux)
  dedup.py            détecte une fois par valeur unique
  referential.py      référentiel JSON (anonymator/config/entities.json)
                      active_codes() = détection auto ; forceable_codes() = forçage manuel (inclut les inactifs + MASK)
  user_rules.py       règles métier utilisateur (keep/mask par motif, mode simple/regex)
  pipeline.py         detect(text, ner, ref) : déterministe ∥ NER -> merge
                      detect_column(value, etype, ref, force=False) : cellule d'une colonne typée
  anonymize.py        apply_masking(text, entities, ref) -> texte [CATÉGORIE]
  output_naming.py    <nom>_ano_AAAAMMJJHHMMSS.<ext>
  brand.py            marque = surcouche thème + nom produit (CAP / CUMA / dev)
  brands/             cap.py, cuma.py : points d'entrée verrouillés (build paramétré)
  files/              encoding, csv_io, columns (plan TYPED/TEXT/SKIP par colonne), txt_io,
                      xlsx_io + xlsx_parts (scan_workbook / apply_workbook), anonymize_file (orchestrateur + dispatcher)
    textlayer.py      couche de texte positionné : WordBox / PageText / PageScan + mapping entité→rectangles
                      + propagation. Aucune dépendance de format : un PDF natif l'extrait, un OCR la reconstruit.
    coverage.py       registre des périmètres par format (ooxml + image), lu par PerimetreCard
    pdf/              pdf_io, extract, mapping, redact (caviardage réel PyMuPDF), render, propagate
                      (extract/mapping/propagate ré-exportent textlayer)
    image/            ocr (protocole OcrEngine + FakeOcr / NullOcr / RapidOcrEngine, modèles embarqués imposés,
                      réduction au-delà de 2000 px), layout (ordre de lecture depuis les boîtes OCR), image_io
                      (décodage, orientation EXIF appliquée AVANT purge, scan_image, anonymize_image_redact),
                      redact (écrasement des pixels), __init__ (COVERAGE_IMAGE)
    ooxml/            docx_io, pptx_io, scan, run_remap, text_unit, xml_parts, metadata (purge)
  report/audit.py     AuditReport (agrégation + export CSV/JSON) — brique moteur, PAS exposée dans l'UI
  core/               model_status (dispo/taille cache GLiNER), model_download (DL HuggingFace + progression),
                      chunking, risk,
                      review_session_base -> tabular_review_session -> file_review_session (CSV) / xlsx_review_session,
                      review_session (texte), ooxml_review_session,
                      spatial_review_session (PDF + image ; pdf_review_session ré-exporte)
  ui/                 PySide6 : main_window (démarrage non bloquant, thème piloté par marque),
                      home_screen, settings_screen, rules_screen, about_screen / about (mentions AGPL + contact),
                      registration (invitation à s'enregistrer), text_screen, file_screen (grille, pagination,
                      sélecteur de feuille, menu d'en-tête de colonne), pdf_screen, image_screen,
                      spatial_canvas (aperçu + overlays + zoom ; pdf_canvas ré-exporte),
                      workers QThread (text_analyze, file_scan/anonymize, xlsx_scan, ooxml_scan, pdf_scan,
                      image_scan, download), model_loader, preferences, colors, entity_meta, icons, theme, components/
tests/                un fichier de test par module (TDD), 122 fichiers
exemples/             jeu de démonstration à données fictives, un exemple par module (voir « Décisions »),
                      un fichier par point du mémo de contrôle, et trois documents réalistes (contrat .docx,
                      bulletin de paie .pdf, FEC .txt) ; README.md décrit chaque fichier ; copié à la racine
                      du dossier distribué par build.ps1 ; couvert par test_demo_dataset.py et
                      test_demo_documents.py
html/index.html       landing page Cum'Anonyme
scripts/              build.ps1 (Windows, zip par marque), build.sh + make_icns.sh (macOS), make_ico.py,
                      make_demo_image.py
.github/workflows/    build-macos.yml (runner macos-14 arm64)
docs/                 ETAT-PROJET.md (ce fichier), RELEASE.md, DOCUMENTATION.md (en retard, v0.5.1),
                      installation-gliner.md, img/ (captures 0.5.1, visuels CAP),
  superpowers/        specs/ et plans/ de chaque chantier
  archives/           anciens handoffs et notes de chantier, pour mémoire
```

---

## Décisions verrouillées (rappel)

- **v1 = anonymisation seule** ; pseudonymisation / relais Anthropic / vault = v2.
- Détection floue = **GLiNER** (pas Ollama) ; substitution **déterministe** (« le code dispose »).
- **Deux marques diffusées, thème verrouillé** : **Cum'Anonyme** (CUMA vert) et **CAP'nonyme** (CAP bleu).
  L'exe force son thème et **masque le sélecteur** (verrou UI seulement ; les 2 thèmes restent dans le binaire).
  Un mode **dev** non verrouillé garde le sélecteur (non diffusé). Titres Space Grotesk, texte Inter.
- Couleurs **fonctionnelles** par type d'entité = jeu **fixe** (indépendant du thème).
- **Types actifs par défaut** (source : `anonymator/config/entities.json`) : tout est actif **sauf le BIC**
  (bruyant sur un FEC ; activable dans les Paramètres). Le **code postal** est actif depuis la `v0.7.0`
  (quasi-identifiant), l'**URL** depuis la `v0.9.0` (y compris la forme « www.… » et la cible des liens).
  `MASK` est un pseudo-type réservé au forçage manuel.
- **ORG masqué par défaut** (banques incluses).
- **Règles métier utilisateur** : moteur **symétrique** `keep` (allow-list) / `mask` (force-list → `[REGLE-INTERNE]`),
  par **motif** (simple avec jokers, ou regex expert), éditables **sans toucher au code** et **partageables**.
- **Tableaux : on raisonne par colonne**, pas par cellule. Plan `TYPED` / `TEXT` / `SKIP` calculé par `columns.py`,
  avec garde-fous plein-cadre, garde « identifiant » et cardinalité à deux critères. Une colonne `SKIP` est
  tout de même lue par les règles déterministes (seul le NER en est écarté), et les intitulés de colonne
  passent à la détection. L'hypothèse « première ligne = en-têtes » est **tranchée par l'utilisateur**
  (`csv.Sniffer` est instable), par feuille en XLSX.
- **Un forçage manuel de colonne prime sur le référentiel** : `detect_column(..., force=True)` court-circuite
  `is_active`, le menu propose **tous** les types (inactifs signalés) plus le pseudo-type neutre `MASK` → `[MASQUÉ]`,
  jamais produit par la détection auto. Les règles « conserver » restent prioritaires.
- **GLiNER non bloquant** : l'app démarre toujours ; sans le modèle → **mode dégradé** (règles déterministes seules +
  bannière). Téléchargement guidé (barre % réelle) depuis l'accueil ou Paramètres ; reprise sans redémarrage.
- **GLiNER tronque > ~384 tokens** : découper le texte **avant** le NER (piège rencontré sur PDF).
- **Exe windowed** : `sys.stdout`/`sys.stderr` sont `None` → garde-fou dans `anonymator/__main__.py`.
- **PDF** : PDF **natifs uniquement** (refusés dès qu'**une** page est scannée ou en texte vectorisé ;
  contournement : exporter en `.png` et passer par le mode Image). Le texte des **images posées dans les
  pages** est lu par l'OCR de l'écran Image (`files/pdf/image_ocr.py`) et passe en revue comme le reste ; le
  caviardage n'efface que la zone visée dans le bitmap. Sans moteur OCR, les images sont retirées du PDF
  caviardé (comptées au rapport d'audit). Une image sans texte (photo) reste : zone manuelle. **2 modes** (rédaction juridique = destruction réelle via PyMuPDF + extraction texte), **revue visuelle
  obligatoire** avant destruction ; propagation tout-document des valeurs confirmées + ordre de lecture.
  PyMuPDF isolé dans `anonymator/files/pdf/`.
- **Office .docx/.pptx** : remap mutualisé, **revue par liste d'entités** (pas de rendu visuel), couverture cœur +
  périphérique, **purge systématique des métadonnées** d'identité tracée dans l'audit.
- **Images** : OCR **RapidOCR** (PP-OCRv6 ONNX), modèles **embarqués** dans l'exe (~32 Mo) et
  **imposés explicitement** — laissés par défaut ils seraient résolus via un hébergeur externe,
  ce qui casserait la promesse « aucun appel réseau ». Licence Apache-2.0 **code et poids**,
  sans clause non commerciale ; contrairement à GLiNER ils sont *redistribués*, d'où
  `third-party-licenses/Apache-2.0.txt`. `onnxruntime` était déjà embarqué via `gliner`.
  **Promesse : l'application propose, l'utilisateur valide** — jamais « tout a été vu ». Revue
  obligatoire (`run_redact` rend `None` sans session) et **tracé manuel** de zones, qui rend la
  fonction utile même quand l'OCR échoue. Caviardage **mot à mot** par **écrasement des pixels**, purge EXIF
  (GPS compris). Limite assumée et annoncée : une mise en page en colonnes est lue entrelacée.
- **Jeu de démonstration : un exemple par module.** `texte_demo.txt` (Texte), `clients_demo.csv`
  et `.xlsx` (Fichier), `compte_rendu_reunion_demo.pdf` et `note_dossier_capture_demo.pdf` (PDF, le second avec une capture collée, généré par `scripts/make_demo_pdf_images.py`), `capture_mail_demo.png` (Image,
  régénérable par `scripts/make_demo_image.py`). **L'IBAN et les deux NIR de `texte_demo.txt`
  ont volontairement des clés de contrôle fausses** (décision du 2026-10-05) : ils démontrent le
  comportement « clé non conforme » — pointillé, mention, case décochée — qui est le plus
  déroutant de l'outil et que mieux vaut rencontrer sur un exemple que sur son propre fichier.
  **Ne pas les « corriger ».**
- **Valeurs à clé de contrôle fausse : même traitement sur les quatre écrans** — surlignage en
  pointillé, mention explicite, case décochée. La session (`SpatialReviewSession`) en porte la
  logique ; chaque écran doit afficher la mention. ⚠️ Le libellé de la liste est **décoré**, la
  valeur brute vit dans `Qt.UserRole` : lire `item.text(0)` casse le décochage.
- **Sessions de revue** : une hiérarchie unique (`ReviewSessionBase` → `TabularReviewSession` → CSV/XLSX,
  plus `OoxmlReviewSession` et `SpatialReviewSession`), `_index()` **rejouable** (aucun compte différentiel),
  et `apply_and_save(out_path)` commun — l'écran n'a pas à connaître le format.
- **Licence** : **AGPL-3.0** (imposé par PyMuPDF) → repo public + `LICENSE` AGPL ; **pas** de licence commerciale
  Artifex. Versionnage : **tag `vX.Y.Z` par release**, pas par commit ; `__version__` unique lu par l'UI.
  **On ne diffuse que des builds faits depuis un tag** (correspondance source/binaire, AGPL art. 6).
  GLiNER `urchade/gliner_multi-v2.1` = Apache-2.0 (usage commercial OK).
- **macOS** : arm64 uniquement, macOS 11+, pas de notarisation tant que la diffusion reste restreinte.
- **Pas d'installeur Windows ni de signature de code** (décision du 2026-12-03, voir « Abandonné »).

---

## Environnement & pièges (IMPORTANT sur un nouveau PC)

- **Plusieurs PC et sessions parallèles** : le projet est travaillé depuis plusieurs machines, et parfois par
  plusieurs sessions Claude en même temps. Avant de partir : `git fetch && git log --oneline origin/main -3`.
  Avant de conclure que « tout est poussé » :
  `git for-each-ref --format='%(refname:short)|%(upstream:short)' refs/heads` (montre les branches **sans distant** ;
  un correctif a dormi ainsi sur une branche locale jamais poussée en septembre).
- **Python** : sur la machine d'origine, `python`/`python3` sont des stubs Windows Store → toujours
  `.venv/Scripts/python`. Recréer le venv si besoin :
  `py -3.14 -m venv .venv` puis `.venv/Scripts/python -m pip install -r requirements.txt -c constraints.txt`.
- **Version de Python** : venv en **3.14** depuis le 2026-07-29. Les versions sont figées dans `constraints.txt`
  (PySide6 6.12 fait planter les tests au hasard) : vérifier la disponibilité des wheels `cp3XX`
  (torch, PySide6, PyMuPDF, gliner) avant de sauter de version, puis mettre ce fichier à jour.
- **OpenCV, à vérifier juste après chaque `pip install -r`** : `rapidocr` tire `opencv-python` (variante complète,
  plugins Qt, conflit avec PySide6 sous PyInstaller). Les deux variantes écrivent le même dossier `cv2` et ne
  cohabitent pas. Seul `opencv-python-headless` doit rester :
  `pip uninstall -y opencv_python` puis `pip install --force-reinstall --no-deps opencv-python-headless`.
- **Le `.venv/` n'est pas dans git**. À recréer sur chaque machine.
- **pCloud** : le dossier de travail est synchronisé par pCloud. Exclure `.venv/` de la synchro (fait côté client
  sur la machine d'origine). Le `.git` synchronisé peut changer en cours de session, voire **disparaître**
  (constaté le 2026-07-29) : remède = `git clone` du remote ailleurs, puis recopier son `.git/` dans le dossier
  de travail. Après un build complet le dossier contient ~3,9 Go non versionnés (`.venv`, `dist`, `build`) ;
  `build/` est un cache supprimable.
- **Fins de ligne** : certains blobs ont été poussés en CRLF depuis une autre machine → des fichiers apparaissent
  modifiés alors que `git diff` est vide. Ne pas les committer ; nettoyer un jour d'un coup avec
  `git add --renormalize .`.
- **Lancer les tests** : `.venv/Scripts/python -m pytest -q`. Plateforme offscreen gérée par `tests/conftest.py`.
  Tests d'intégration (vrais modèles) : `-m integration`.
- **Lancer l'appli** : `.venv/Scripts/python -m anonymator` (mode dev, sélecteur de thème actif).
- **Builder les exes** : `scripts/build.ps1 cap|cuma|dev|all` (~4 min par marque). L'archive est nommée d'après
  `__version__` et **le script supprime l'archive existante** avant de la recréer : **bumper la version avant de
  builder une marque**, sinon on écrase des binaires déjà diffusés. **Ne pas rediriger la sortie avec `2>&1`** :
  sous PowerShell 5.1, les `INFO` de PyInstaller sur stderr deviennent des erreurs et le build avorte.
- **Commits sous PowerShell** : passer par `git commit -F <fichier>` ; les guillemets dans un `-m` cassent
  le passage d'argument.
- **Petits pièges de code** : `Referential()` n'existe pas, utiliser `Referential.load_default()` ;
  `set_overlays(entity_rects, manual_rects, unconfirmed_rects)` attend les manuelles **avant** les non confirmées
  (inverser n'erre pas, ça affiche le mauvais style) ; `isVisible()` d'un widget enfant est faux tant que la
  fenêtre parente n'est pas affichée (appeler `.show()` dans les tests d'overlay) ; `sed` avec `#` comme
  délimiteur sur un motif contenant `#` corrompt le fichier en silence.

## Git / remote

- Remote : `https://github.com/gudr-perso/Anonymator.git`, branche `main`.
- **Pousser** : il faut le compte **`gudr-perso`** (le compte `gudr-cuma` reçoit un `403`). Si besoin :
  `git remote set-url origin https://gudr-perso@github.com/gudr-perso/Anonymator.git`
- Convention : une branche `feat/...` (ou `fix/...`) par chantier, fusion dans `main` après revue, puis push.
- **Release** : bumper `__version__` (+ `pyproject.toml`, garde-fou `tests/test_version.py`), section de version
  dans `docs/RELEASE.md`, commit `chore(release): vX.Y.Z`, tag `vX.Y.Z`, puis build **depuis le tag**
  (cf. `docs/RELEASE.md`).

## Pour reprendre vite (checklist nouveau PC)

1. `git clone` (ou ouvrir le dossier déjà synchronisé, puis `git pull`) et lire ce fichier.
2. Recréer le venv et installer : `.venv/Scripts/python -m pip install -r requirements.txt -c constraints.txt` (exclusion pCloud
   avant), puis **corriger OpenCV** (voir plus haut).
3. `.venv/Scripts/python -m pytest -q` → noter le compte obtenu, tout doit être vert.
4. Lancer `.venv/Scripts/python -m anonymator` pour l'UI, ou un `dist/…/*.exe` si un build est disponible.
