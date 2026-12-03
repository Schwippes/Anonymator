# Design — Pseudonymes numérotés et remise des vrais noms

**Date :** 2026-12-03
**Statut :** validé (brainstorming avec Guillaume), à relire avant le plan d'implémentation
**Version de départ :** `0.10.0`
**Maquette :** canvas « Pseudonymes réversibles – maquette » (4 planches : écran Texte, réponse de l'IA,
effacement, PDF)

## Objectif

Demande client. Aujourd'hui toutes les personnes deviennent `[PERSONNE]` et toutes les sociétés `[ORG]` :
dans un document à plusieurs parties, on ne sait plus qui est qui. On veut :

1. des **pseudonymes distincts et cohérents** (`[PERSONNE_1]`, `[PERSONNE_2]`, `[ORG_1]`…) ;
2. pouvoir **coller la réponse d'une IA** écrite avec ces balises et obtenir le texte avec les **vrais noms**.

La correspondance vit dans une **table temporaire**, en mémoire seulement, effacée à la remise à zéro, au
chargement d'un nouveau document et à la fermeture de l'application.

Hors périmètre : modifier un document dans l'appli, « chat » intégré, remise des vrais noms *dans un fichier*
(Word, PDF…). Ce sont des suites possibles ; ce lot ne retraduit que du texte collé.

## Décisions verrouillées

| Sujet | Décision |
|---|---|
| Écrans concernés | **Texte, Fichier (txt, csv, xlsx, docx, pptx) et PDF**. L'écran **Image** garde les zones noires. |
| Format | `[<ÉTIQUETTE>_<n>]` : l'étiquette actuelle du référentiel sans crochets, `_`, un numéro. `[PERSONNE]` → `[PERSONNE_1]`, `[ORG]` → `[ORG_2]`, `[TEL]` → `[TEL_1]`. Tous les types sont numérotés. |
| Numérotation | Par type, à partir de 1, **dans l'ordre de première apparition** dans le document. |
| Portée de la table | **Une seule table pour toute l'application : celle du dernier document traité.** Un seul endroit pour coller la réponse de l'IA. |
| Effacement | Remise à zéro (quel que soit l'écran), nouveau document chargé ou analysé (quel que soit l'écran), fermeture. Relancer « Analyser » sur le même texte dans l'écran Texte **garde** la table. |
| Stockage | Mémoire vive uniquement. Jamais dans les préférences, un fichier, un journal. |
| Variantes | Rapprochement automatique quand il est sûr ; sinon nouveau numéro marqué « à vérifier » et fusion manuelle. |
| Interrupteur | « Pseudonymes numérotés », dans la barre d'actions des trois écrans. Désactivé = comportement actuel (`[PERSONNE]` pour tous). Activé par défaut. |
| Fermeture | Confirmation si la table n'est pas vide. |

## Vocabulaire

- **Entrée** : une ligne de la table. Un type, un numéro, une **forme canonique** (le vrai nom remis dans la
  réponse) et des **variantes** (les autres graphies rattachées).
- **Balise** : `[PERSONNE_1]`. **Forme courte** : `P1` (PDF seulement, voir plus bas).

## Architecture

### 1. `anonymator/pseudonyms.py` — la table (sans Qt)

```python
class PseudonymTable:
    def clear(self) -> None
    def is_empty(self) -> bool
    source: str | None                       # « Texte », « contrat.docx », « cr.pdf » : affiché sur la page Réponse
    def bind(self, entities: Iterable[Entity]) -> None
        # entités dans l'ordre du document ; crée ou rattache les entrées
    def tag(self, e: Entity) -> str           # « [PERSONNE_1] »
    def short_tag(self, e: Entity) -> str     # « P1 »
    def entries(self) -> list[Entry]          # pour l'UI
    def merge(self, src: Entry, dst: Entry) -> None   # « Même personne que… »
    def keep_apart(self, entry: Entry) -> None        # retire le drapeau « à vérifier »
    def restore(self, text: str) -> RestoreResult
```

`Entry` : `type`, `number`, `canonical`, `variants: set[str]`, `ambiguous: bool`, `candidates`.
`RestoreResult` : `text`, `replaced: int`, `tolerated: list[str]` (formes déformées reconnues),
`unknown: list[str]` (balises sans entrée).

Les numéros déjà donnés **ne changent jamais** tant que la table vit : une entrée nouvelle prend le numéro
suivant de son type, une fusion libère un numéro sans renuméroter les autres (un trou est acceptable).

### 2. Rapprochement des variantes (`bind`)

Clé de comparaison : casse ignorée, accents retirés, espaces normalisées, ponctuation de bord retirée.

`bind` travaille en deux passes : d'abord les formes longues (plus de mots en premier) pour créer les
entrées, ensuite les formes courtes pour les rattacher ; le **numéro** suit malgré tout l'ordre de première
apparition de n'importe quelle variante dans le document.

| Cas | Règle |
|---|---|
| Même clé (`CLAIRE MARTIN`, `Claire  Martin`) | même entrée |
| `PERSON`, un seul mot, égal au premier ou au dernier mot d'**une seule** entrée de plusieurs mots (`Martin`, `Claire`) | rattaché |
| Idem mais **plusieurs** entrées candidates (Claire Martin, Julie Martin) | nouvelle entrée `ambiguous=True`, `candidates` renseignés |
| `PERSON`, initiale + nom (`C. Martin`) compatible avec une seule entrée | rattaché |
| `ORG`, préfixe de mots d'une seule entrée (`Agri Services` ⊂ `Agri Services Sud`), ou mêmes mots hors forme juridique (SAS, SARL, SA, EURL, SCI, GAEC, CUMA) | rattaché |
| Autres types (e-mail, téléphone, IBAN…) | même clé normalisée seulement (chiffres seuls pour téléphone, IBAN, SIREN/SIRET, NIR) |

La forme canonique est la variante la plus longue. La civilité (M., Mme) n'est pas dans l'entité aujourd'hui :
elle reste en clair devant la balise (« Mme [PERSONNE_3] »). C'est assumé.

### 3. Masquage : un « étiqueteur » passé partout où `ref.tag_for(e.type)` est appelé

```python
class Tagger(Protocol):
    def tag(self, e: Entity) -> str

class TypeTagger:        # comportement actuel : ref.tag_for(e.type)
class PseudonymTagger:   # table.tag(e)
```

`apply_masking(text, entities, ref, tagger=None)` : `tagger` absent = `TypeTagger(ref)`, donc aucun appelant
existant ne change de comportement. Même paramètre ajouté à `run_remap.apply`, `xlsx_io`, `anonymize_file`,
`pdf_io`, `pdf/redact` (annotations, signets), et aux `report()` des sessions de revue : la colonne
« remplacement » du rapport d'audit montre le pseudonyme.

Entités rencontrées seulement à l'export (commentaires et en-têtes docx, annotations et signets PDF) : elles
passent par `table.bind` au moment de l'export et prennent les numéros suivants.

### 4. Cycle de vie — `MainWindow`

- `MainWindow` possède **la** `PseudonymTable` et la donne aux écrans Texte, Fichier, PDF.
- Un écran qui **charge** un fichier ou **lance une analyse sur un autre document** appelle
  `table.clear()` puis `table.bind(...)` avec les entités détectées, et pose `table.source`.
- Écran Texte : « Analyser » garde la table si sa `source` est déjà l'écran Texte ; le texte envoyé depuis
  l'écran Fichier (« revoir en texte ») est un nouveau document.
- `reset_screen` (Remise à zéro, PR #8) appelle `table.clear()` quel que soit l'écran. Le message de
  confirmation ajoute « La table des N pseudonymes sera aussi effacée » quand elle n'est pas vide.
- `closeEvent` : si la table n'est pas vide, boîte « Quitter et effacer / Rester ». Puis `table.clear()`.
- Une entité décochée n'a pas de balise dans la sortie ; son entrée reste dans la table (pas de
  renumérotation).

### 5. Interface

**Écrans Texte, Fichier, PDF** (planche 1)
- Bandeau de navigation : « Table en cours : N pseudonymes · <source> » et bouton **« Réponse de l'IA »**
  (orange, visible si la table n'est pas vide).
- Barre d'actions : interrupteur **« Pseudonymes numérotés »**. Sa valeur est une préférence (persistée,
  c'est un réglage et non une donnée).
- Liste des entités : devient « Table des pseudonymes » quand l'interrupteur est actif. Une ligne par
  entrée : balise, forme canonique, « aussi « Claire » · 2 occurrences », bascule masquer/garder. Une entrée
  ambiguë est encadrée en pointillé orange avec « À vérifier : Claire Martin ou Julie Martin ? »,
  une liste « Même personne que… » et « Garder à part ».
- Résultat : les balises sont colorées par type (couleurs de `ui/colors.py`).
- Carte statistique « Pseudonymes » à la place de « Catégories ».

**Page « Réponse de l'IA »** (planche 2), nouvel écran `ReplyScreen` dans la pile :
- rappel de la source de la table, lien « Revenir au document » ;
- zone de collage, bouton **« Remettre les vrais noms »**, zone résultat (noms surlignés par type) ;
- bilan : balises remplacées, formes déformées reconnues, balises inconnues laissées telles quelles et
  listées ;
- avertissement : le texte contient de nouveau des données personnelles ; « Copier » le met dans le
  presse-papiers ;
- Copier, Exporter .txt, Vider la réponse. La page est vidée avec la table.

**Planche 3** : messages de Remise à zéro et de fermeture. **Planche 4** : rendu PDF.

### 6. Remise des vrais noms (`restore`)

Motif, insensible à la casse, construit sur les étiquettes du référentiel :
`\[?\s*(PERSONNE|ORG|ADRESSE|TEL|…)[\s_-]*(\d+)\s*\]?`. Formes reconnues : `[PERSONNE_2]`,
`[Personne_2]`, `[PERSONNE 2]`, `[PERSONNE-2]`, `PERSONNE_2`. Une forme autre que la forme exacte compte dans
`tolerated`.

- Numéro sans entrée (`[PERSONNE_5]`) → laissé tel quel, `unknown`.
- Balise sans numéro (`[PERSONNE]`) → jamais devinée, `unknown`.
- Formes courtes (`P3`, `O2`) → reconnues **seulement** si la table en a réellement produit (PDF), et
  seulement en mot isolé, pour ne pas toucher une référence « P3 » du texte de l'IA.
- Remplacement par la forme canonique de l'entrée.

### 7. PDF : écrire la balise dans la zone caviardée

`redact_page` reçoit `(rect, label | None)`. Avec un libellé :
`page.add_redact_annot(box, text=label, fontname="helv", fontsize=fs, fill=(0.93, 0.95, 0.97),
text_color=(0, 0, 0), align=fitz.TEXT_ALIGN_CENTER)`. Le texte d'origine est détruit comme aujourd'hui par
`apply_redactions` ; la balise est posée par-dessus.

Ajustement, mesuré avec `fitz.get_text_length` :
1. balise entière à la taille de la ligne ;
2. sinon police réduite jusqu'à 6 pt ;
3. sinon forme courte (`P12`, `O2`, `T1`…) ;
4. sinon zone grise sans texte, comptée au rapport d'audit.

Une entité coupée sur deux lignes : la balise dans le premier rectangle, les suivants gris sans texte.
Rectangles tracés à la main : noirs, sans balise (pas d'entité).

## Risques et cas limites

- **Pseudonymisation, pas anonymisation.** Tant que la table existe, le texte envoyé reste une donnée
  personnelle au sens du RGPD. La table est locale et éphémère ; la doc utilisateur (Notion), la landing et
  `ETAT-PROJET.md` (« non réversible ») doivent le dire, avec l'interrupteur pour revenir au mode actuel.
- Les numéros révèlent la **structure** (combien de personnes, qui parle à qui). C'est le but recherché.
- Le texte d'origine contient déjà une balise du motif (texte déjà pseudonymisé repassé dans l'appli) :
  bandeau d'avertissement à l'analyse, et `restore` signale l'ambiguïté.
- Rapport d'audit : il contient déjà valeurs et remplacements ; avec les pseudonymes il **est** la table de
  correspondance. Il n'a pas d'écran d'export aujourd'hui ; quand il en aura un, l'avertir.
- L'IA réécrit la balise de façon imprévue (« la personne n°2 ») : non reconnue, visible dans le résultat.

## Tests

- `tests/test_pseudonyms.py` : numérotation par ordre d'apparition ; variantes (casse, accents, nom seul
  unique, initiale, préfixe d'organisation, forme juridique) ; homonymes → ambigu ; fusion et « garder à
  part » ; stabilité des numéros après une seconde analyse ; `restore` (exact, toléré, inconnu, sans numéro,
  formes courtes activées ou non) ; `clear`.
- `apply_masking` avec et sans `tagger` (non-régression : sans tagger, sortie identique à aujourd'hui).
- Fichiers : docx (balise dans le premier run, mise en forme préservée), xlsx, csv, txt ; commentaires et
  en-têtes numérotés à l'export.
- PDF : après caviardage, `page.get_text()` contient la balise et pas le nom ; zone étroite → forme courte ;
  zone trop petite → aucun texte ; texte d'origine introuvable dans le fichier.
- UI (pytest-qt) : Remise à zéro vide la table ; charger un fichier vide la table ; « Analyser » relancé
  dans Texte la garde ; confirmation de fermeture ; page Réponse de bout en bout sur le texte de démo.

## Découpage proposé

1. `pseudonyms.py` + `Tagger` + `apply_masking` + tests (aucun changement visible).
2. Écran Texte + page « Réponse de l'IA » + cycle de vie dans `MainWindow`.
3. Écran Fichier (txt, csv, xlsx, docx, pptx).
4. PDF (balise dans la zone caviardée).
5. Documentation (Notion, `ETAT-PROJET.md`, notes de version).
