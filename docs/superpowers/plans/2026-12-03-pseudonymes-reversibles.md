# Pseudonymes réversibles — plan d'implémentation

> **Pour l'agent :** exécuter tâche par tâche (superpowers:executing-plans), cases `- [ ]` à cocher.
> Spec : `docs/superpowers/specs/2026-12-03-pseudonymes-reversibles-design.md`.

**But :** numéroter les pseudonymes (`[PERSONNE_1]`) dans les écrans Texte, Fichier et PDF, et remettre les
vrais noms dans une réponse d'IA collée, à partir d'une table en mémoire unique (dernier document).

**Architecture :** `anonymator/pseudonyms.py` (sans Qt) porte la table et l'étiqueteur `PseudonymTagger`.
`apply_masking` et les écrivains de fichiers reçoivent un `tagger` optionnel (absent = comportement
historique). `MainWindow` possède la table, la donne aux écrans, la vide (remise à zéro, nouveau document,
fermeture) et héberge le nouvel écran `ReplyScreen`.

**Stack :** Python 3.11+, PySide6 6.11.2, PyMuPDF, pytest / pytest-qt (`QT_QPA_PLATFORM=offscreen`).

Commande de test : `python -m pytest -q <fichiers>` (suite complète : `python -m pytest -q`).

---

### Tâche 1 : table des pseudonymes et étiqueteur — FAIT (commit `37c14af`)

**Fichiers :** créé `anonymator/pseudonyms.py`, `tests/test_pseudonyms.py` ; modifié
`anonymator/anonymize.py` (`TypeTagger`, paramètre `tagger`), `anonymator/referential.py` (`codes()`).

- [x] Tests (20) : numérotation, variantes, homonymes, fusion, `restore`, formes courtes, `find_tags`.
- [x] Implémentation, suite complète verte (897 tests).

API retenue (utilisée par les tâches suivantes) :
`PseudonymTable(ref)` · `.clear()` · `.is_empty()` · `.source` · `.bind(entities)` · `.entry_for(e)` ·
`.entries()` · `.tag(e)` · `.short_tag(e)` · `.merge(src, dst)` · `.keep_apart(entry)` · `.restore(text)` →
`RestoreResult(text, replaced, tolerated, unknown)` · `.find_tags(text)`.
`Entry(type, number, canonical, variants, ambiguous, candidates)`. `PseudonymTagger(table).tag(e)`.

### Tâche 2 : préférence et session de revue Texte — FAIT

**Fichiers :** `anonymator/ui/preferences.py`, `anonymator/core/review_session.py`,
tests `tests/test_preferences*.py` (existant ou nouveau `tests/test_pseudonyms_prefs.py`),
`tests/test_review_session*.py`.

- [x] Test : `Preferences().pseudonyms is True` ; aller-retour `save`/`load` conserve `False`.
- [x] Ajouter `pseudonyms: bool = True` à `Preferences` et à `load`.
- [x] Test : `ReviewSession.masked_text(ref, tagger)` et `report(ref, tagger)` écrivent `[PERSONNE_1]` ;
  sans tagger, inchangés.
- [x] Ajouter le paramètre `tagger=None` aux deux méthodes (rapport : `tagger.tag(e)` si fourni).
- [x] `pytest -q tests/test_review_session*.py tests/test_pseudonyms*.py` vert, commit.

### Tâche 3 : `MainWindow` possède la table, page « Réponse de l'IA » — FAIT

**Fichiers :** créer `anonymator/ui/reply_screen.py`, `tests/test_reply_screen.py` ; modifier
`anonymator/ui/main_window.py`, `anonymator/ui/components/nav_band.py`, `tests/test_nav_band.py`.

- [x] `NavBand(..., on_reply=None)` : libellé `table_label` + bouton `reply_btn` « Réponse de l'IA »,
  cachés tant que `set_table_info(None)` ; `set_table_info("7 pseudonymes · Texte")` les montre.
- [x] `ReplyScreen(table, on_home, on_back)` : zone de collage `input`, bouton `btn_restore`, sortie
  `output` (lecture seule, noms surlignés), `summary` (« 6 remplacées · 1 reconnue · 1 inconnue :
  [PERSONNE_5] »), avertissement données personnelles, `Copier`, `Exporter .txt`, `Vider`. `refresh()`
  met à jour la source ; `clear()` vide les zones.
- [x] Tests pytest-qt : coller une réponse, cliquer, lire `output` et `summary` ; table vide → bouton
  désactivé avec « Aucune table en cours ».
- [x] `MainWindow` : `self.pseudonyms = PseudonymTable(self.ref)` avant `_build_screens` ; la passer aux
  écrans Texte, Fichier, PDF ; `self.reply_screen` dans la pile ; `show_reply()` ; `table_changed()`
  rafraîchit les bandeaux et la page.
- [x] `reset_screen` : `self.pseudonyms.clear()` + `reply_screen.clear()` après confirmation ; message de
  confirmation complété « La table des N pseudonymes sera aussi effacée » si non vide.
- [x] `closeEvent` : si table non vide, `QMessageBox` « Quitter et effacer / Rester » ; `ignore()` sur
  Rester. Méthode `_confirm_quit()` isolée pour être remplacée en test.
- [x] Tests : remise à zéro vide la table ; fermeture avec table → confirmation demandée ; sans table →
  aucune question. Commit.

### Tâche 4 : écran Texte — FAIT

**Fichiers :** `anonymator/ui/text_screen.py`, `tests/test_text_screen.py`.

- [x] `TextScreen(..., table=None, on_reply=None, on_table_changed=None, on_prefs_changed=None)`.
- [x] Interrupteur « Pseudonymes numérotés » (`self.pseudo_toggle`) dans la barre d'actions, lié à
  `prefs.pseudonyms`, appelle `on_prefs_changed`.
- [x] `_on_analyzed` : si interrupteur actif, `table.clear()` quand `table.source != "Texte"`, puis
  `table.bind(sorted(ents))`, `table.source = "Texte"`, `on_table_changed()`. Si `table.find_tags(text)`
  trouve des balises : bandeau d'avertissement `self.tag_warning`.
- [x] `apply()` : `masked_text(ref, PseudonymTagger(table))` si actif.
- [x] Liste des entités groupée par entrée quand actif : balise, forme canonique, « aussi … · N
  occurrences », bascule qui (dé)coche toutes les entités de l'entrée ; entrée ambiguë : cadre orange,
  « À vérifier : … ? », combo « Même personne que… » (`merge`) et « Garder à part » (`keep_apart`).
- [x] Carte « Catégories » renommée « Pseudonymes » (nombre d'entrées) quand actif.
- [x] `MainWindow._review_text` met `table.source = None` avant d'analyser (nouveau document).
- [x] Tests : analyse simulée (appeler `_on_analyzed` avec des entités) → `[PERSONNE_1]` dans la sortie ;
  interrupteur coupé → `[PERSONNE]` ; seconde analyse garde les numéros ; fusion via le combo. Commit.

### Tâche 5 : écran Fichier (txt, csv, xlsx, docx, pptx) — FAIT

**Fichiers :** `anonymator/files/anonymize_file.py`, `xlsx_io.py`, `ooxml/run_remap.py`, `ooxml/docx_io.py`,
`ooxml/pptx_io.py`, sessions `core/*review_session.py`, `ui/file_screen.py`, `ui/file_anonymize_worker.py`
et leurs tests.

- [x] Plutôt que propager un paramètre dans chaque écrivain : `Referential.with_tagger(tagger)` rend une
  copie, et tous les écrivains passent par `ref.tag_entity(e)` (ex-`ref.tag_for(e.type)`).
- [x] Chargement d'un fichier : la table est vidée. Les numéros sont donnés à l'écriture, dans l'ordre du
  document (`apply_masking` et `run_remap` calculent les étiquettes de gauche à droite) ; `source` = nom du
  fichier. La liste latérale de la revue reste par type/valeur (pas de vue par pseudonyme dans ce lot).
- [x] Commentaires, en-têtes, métadonnées vus à l'export seulement : `tag()` les ajoute à la table.
- [x] Tests : docx (balise dans le premier run, mise en forme gardée), xlsx, csv, txt avec numéros
  cohérents entre cellules ; sans tagger, sorties identiques. Commit.

### Tâche 6 : PDF — FAIT

**Fichiers :** `anonymator/files/pdf/redact.py`, `pdf_io.py`, `core/spatial_review_session.py`,
`ui/pdf_screen.py`, tests PDF.

- [x] `redact_page(page, rects, labels=None)` : avec libellé, `add_redact_annot(box, text=label,
  fontname="helv", fontsize=fs, fill=(0.93, 0.95, 0.97), text_color=(0, 0, 0),
  align=fitz.TEXT_ALIGN_CENTER)` ; ajustement par `fitz.get_text_length` : taille de ligne → jusqu'à 6 pt
  → `table.short_tag(e)` → zone grise sans texte (comptée au rapport).
- [x] Entité sur plusieurs rectangles : balise dans le premier seulement. Rectangles manuels : noirs.
- [x] Chargement d'un PDF : `table.clear()`, `source` = nom ; `bind` à la fin du scan.
- [x] Tests : `page.get_text()` après caviardage contient `[PERSONNE_1]` et plus le nom ; zone étroite →
  `P1` ; zone minuscule → rien ; nom absent des octets du fichier. Commit.

Ajout en cours de route : les rectangles d'une même ligne (un par mot) sont réunis avant d'écrire la
balise (`_join_line_rects`), sinon « [PERSONNE_1] » ne tenait jamais dans « Claire ».

### Tâche 7 : documentation et version

- [ ] `docs/ETAT-PROJET.md` : fonction ajoutée, « pseudonymisation » expliquée, retrait de « non
  réversible » sans nuance.
- [ ] `docs/RELEASE.md` : notes de la version suivante.
- [ ] Signaler à Guillaume la mise à jour de la doc Notion et de la landing (hors dépôt).
