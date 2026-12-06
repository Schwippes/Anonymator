# Jeu de démonstration

Des fichiers à **données entièrement fictives**, destinés à essayer
l'application sans risquer de vraies données. Aucune personne, société, adresse,
coordonnée bancaire ni numéro de sécurité sociale réels n'y figure.

Le dossier sert à deux choses :

- une **démonstration** : six documents réalistes, décrits en détail plus bas ;
- les **contrôles** du mémo de recette : chaque point à tester renvoie à un
  fichier de ce dossier, listé dans le tableau « Fichiers des contrôles ».

Pour les six documents de démonstration, ce document décrit ce que contient
chaque fichier et ce qu'il permet de vérifier. Les décomptes correspondent au **mode dégradé** — modèle GLiNER
absent, règles déterministes seules — et comptent des **valeurs distinctes**,
pas des occurrences. Avec le modèle installé s'y ajoutent les noms de personnes,
les organisations et les adresses reconnus par le modèle.

---

## Conventions communes

Les trois fichiers les plus récents partagent un même univers fictif : une même
donnée se suit d'un fichier à l'autre.

| Rôle | Valeur |
|------|--------|
| Société | Ateliers Tanguy EURL, 14 rue des Charmilles, 44000 Nantes |
| SIREN / SIRET siège | `997465075` / `99746507500023` |
| Gérante | Delphine Salvatore |
| Salarié | Damien Lacroix, 8 impasse des Lilas, 44300 Nantes, né le 12/03/1984 |
| NIR du salarié | `1 84 03 44 109 025 32` |
| Compte de la société | `FR76 3000 4028 3700 0123 4567 873` (BIC `BNPAFRPPXXX`) |
| Compte du salarié | `FR76 1680 6050 1400 0918 2736 413` (BIC `AGRIFRPP883`) |
| Prestataire | Cabinet Marchand & Associés, SIRET `99751049000037`, Pierre Marchand |
| Client | Bureau Sablons SA, SIRET `99712187600012` |

Les SIREN ont été choisis **absents du répertoire Sirene** (vérifié le
4 décembre 2026 sur recherche-entreprises.api.gouv.fr). Les premières versions
du jeu portaient des numéros attribués à de vraies entreprises ; ils ont été
remplacés.

**Toutes les clés de contrôle sont valides** : Luhn pour les SIREN et SIRET,
clé de sécurité sociale pour les NIR, modulo 97 pour les IBAN. C'est
indispensable : les règles rejettent un SIREN ou un SIRET à clé fausse, et
marquent « non confirmé » un IBAN ou un NIR au format plausible mais à clé
invalide.

---

## `clients_demo.csv`

Fichier client tabulaire — **120 lignes + en-tête, 19 colonnes**, séparateur `;`,
UTF-8 avec BOM.

- Colonnes d'identité : `raison_sociale`, `contact_prenom`, `contact_nom`,
  `email`, `telephone`, `ville`, `code_postal`, `commercial`
- Nomenclatures répétitives : `categorie` (`STAT_PME`, `STAT_GRAND_COMPTE`…),
  `secteur`, `statut`
- Mesures numériques : `effectif`, `ca_2023`, `ca_2024`, `ca_2025`,
  `taux_marge_pct`
- Dates : `date_entree`, `derniere_commande`

**À vérifier**

- Le séparateur `;` et l'encodage sont détectés seuls, et restitués tels quels
  dans le fichier de sortie.
- Le plan de colonnes type les identités et **écarte** les mesures (`ca_2025`)
  et les nomenclatures (`statut`) : masquer un chiffre d'affaires rendrait le
  fichier inexploitable.
- Le forçage manuel d'une colonne, par clic sur son en-tête, masque les
  120 cellules — essayer sur `secteur`. L'opération inverse libère une colonne
  typée — essayer sur `email`.
- La ligne d'en-tête reste intacte après masquage.

## `clients_demo.xlsx`

Le même jeu converti en classeur : une feuille `Clients`, 121 lignes ×
19 colonnes.

**À vérifier**

- Revue feuille par feuille, mêmes décisions de colonnes que le CSV.
- Édition en place : styles, formats et formules survivent au masquage.
- `ca_2025` reste un **nombre** dans le fichier de sortie, pas le texte `[CA]`.

## `compte_rendu_reunion_demo.pdf`

Compte rendu de réunion — **1 page, ~2 800 caractères**, PDF natif (texte
sélectionnable, pas une image).

- Métadonnées d'identité : auteur « S. Delaunay - Novalis Industries SAS »,
  titre, sujet, mots-clés, créateur
- **11 valeurs confirmées** : 3 téléphones, 2 adresses, 2 codes postaux,
  2 mots de passe, 1 e-mail, 1 identifiant

**À vérifier**

- Le caviardage **détruit réellement** le texte : rouvrir le PDF de sortie,
  sélectionner la zone noircie, vérifier qu'il n'y a plus rien à copier.
- L'export en `.txt` donne le même contenu, masqué.
- Trois valeurs remontent en **« non confirmé »**, et c'est voulu : deux NIR —
  dont un coupé par un retour à la ligne — et un IBAN à clé fausse. Format
  plausible, clé invalide : l'application les signale sans les masquer d'office.

## `Contrat_prestation_Ateliers_Tanguy_EURL.docx`

Contrat de prestation de services — 6 articles, 25 paragraphes, 2 tableaux.
**Le nom du fichier porte lui-même la raison sociale.**

- **En-tête** : raison sociale, adresse, téléphone, e-mail de contact
- **Pied de page** : SIRET, RCS, n° de TVA, lien hypertexte, numéro de page
  automatique (champ `PAGE`)
- **3 liens hypertexte réels** — relations externes OOXML, pas du texte brut :
  un dans le pied de page, deux dans le corps
- Tableau de 5 interlocuteurs : nom, fonction, e-mail, téléphone direct
- IBAN et BIC des deux parties, identifiant et mot de passe provisoire, NIR et
  date de naissance d'un salarié
- **Métadonnées identifiantes** : auteur « Delphine Salvatore », dernier
  modificateur « Sandra Leclerc », titre, sujet, catégorie, mots-clés,
  commentaires

**À vérifier**

- Toutes les valeurs remontent **confirmées** : e-mails, téléphones,
  adresses, codes postaux, SIRET, SIREN, n° de TVA, IBAN, NIR, date de
  naissance, identifiant, mot de passe, et les métadonnées (type `META`).
- Le masquage atteint l'**en-tête et le pied de page**, pas seulement le corps.
- La mise en forme survit : gras, couleurs, tableaux, bordures, numéro de page.
- Les liens hypertexte restent cliquables. Les URL ne sont **pas** masquées par
  défaut, le type `URL` étant inactif ; l'activer dans les Paramètres doit faire
  apparaître les deux liens du corps.
- Les métadonnées d'identité sont purgées du fichier de sortie.

## `Bulletin_de_paie_2025-06_LACROIX_Damien.pdf`

Bulletin de paie de juin 2025 — **1 page, ~3 600 caractères**, PDF natif, mise
en page dense en tableaux.

- Bloc employeur : raison sociale, adresse, SIRET, code APE, n° URSSAF,
  convention collective, téléphone, e-mail
- Bloc salarié : identité, adresse, NIR, date et lieu de naissance, matricule,
  emploi, classification, date d'entrée
- Tableau de paie : 4 éléments de rémunération, 13 lignes de cotisations, bases,
  taux salariaux et patronaux
- Nets, cumuls, prélèvement à la source, coût employeur
- Bloc paiement : IBAN de l'employeur **et** du salarié, BIC, solde de congés,
  contact du service paie, URL du portail RH
- Bloc observations : acompte, rattachement d'un conjoint à la mutuelle avec sa
  date de naissance, visite médicale avec nom et adresse du médecin, entretien
  professionnel
- Métadonnées : auteur « Sandra Leclerc », titre, sujet, mots-clés

**À vérifier**

- Toutes les valeurs remontent **confirmées** : adresses, e-mails,
  téléphones, dates de naissance, IBAN, codes postaux, NIR, SIREN, SIRET.
  Aucune valeur « non confirmée ».
- Le NIR et les deux IBAN sont reconnus malgré leur découpage en groupes de
  chiffres séparés par des espaces.
- Le caviardage tient sur une mise en page en colonnes : montants et taux
  restent lisibles, seules les données personnelles disparaissent.
- Les chiffres sont cohérents et doivent le rester : brut 2 755,98 € → net payé
  2 046,50 €, coût employeur 3 735,45 €.

## `997465075FEC20251231.txt`

Fichier des écritures comptables (FEC) d'un exercice complet.

- **Nom normalisé** `<Siren>FEC<AAAAMMJJ de clôture>.txt`, conformément à
  l'article A. 47 A-1 du LPF — donc le **SIREN** (9 chiffres), pas le SIRET.
  Les SIRET, eux, figurent dans les libellés d'écriture.
- **372 lignes d'écriture + 1 ligne d'en-tête**, 18 colonnes séparées par des
  tabulations, UTF-8, fins de ligne CRLF
- Exercice 2025 complet, **126 écritures**, 6 journaux : ventes (108 lignes),
  achats (108), paie (72), banque (48), caisse (24), opérations diverses (12)
- **Débit et crédit s'équilibrent exactement** : 539 144,91 € de part et d'autre
- **39 comptes, dont des comptes nominatifs** :
  `421LACR LACROIX Damien - rémunérations dues`,
  `455SALV SALVATORE Delphine - compte courant d'associé`, `401PREV`,
  `411BERG`, `425SALV`… Les comptes auxiliaires (`CompAuxLib`) portent eux aussi
  des noms de personnes et de sociétés.
- **Libellés d'écriture porteurs de données personnelles** : IBAN de virement de
  salaire, NIR, téléphones, e-mails, adresses postales, SIRET, URL, date de
  naissance d'un stagiaire, numéro de permis de conduire
- Lettrage et dates de lettrage sur une partie des ventes, quelques lignes en
  devise

**À vérifier**

- Le fichier s'ouvre sans erreur malgré ses 78 Ko et ses 373 lignes.
- Les valeurs légitimes sont toutes masquées : **7 téléphones, 6 e-mails,
  4 adresses, 3 SIRET, 3 codes postaux, 2 IBAN, 1 NIR, 1 date de naissance**.
- L'encodage UTF-8, les tabulations et les fins de ligne CRLF sont restitués à
  l'identique : le fichier de sortie doit rester un FEC valide, relisible par un
  tableur ou un outil de contrôle.
- Les montants, les numéros de compte et les dates ne sont **pas** touchés.
- L'équilibre débit/crédit est intact après masquage.
- Ce fichier fait aussi remonter du bruit de détection — voir ci-dessous.

---

## FEC : bruit de détection corrigé

Lu à l'origine (v0.8.1) comme un texte libre, le FEC faisait remonter une
trentaine de fausses détections : téléphones fabriqués à cheval sur une
tabulation, montants pris pour des codes postaux, références de pièce au
format d'un IBAN. Le motif téléphone ne traverse plus une tabulation ni un saut
de ligne, et un `.txt` délimité est désormais traité **par colonnes**, comme un
`.csv` (voir `docs/RELEASE.md`). Le fichier reste le meilleur témoin de ce bruit :
les montants, numéros de compte et dates ne doivent pas être masqués.

---

## Fichiers des contrôles

Ces fichiers servent aux points du mémo de contrôle. Le mémo donne, pour chaque
point, la manipulation et le résultat attendu.

| Écran | Fichier | Ce qu'il contient ou provoque |
|-------|---------|-------------------------------|
| Texte | `texte_demo.txt` | noms, adresse, téléphones, identifiants et mots de passe |
| Texte | `texte_suite_demo.txt` | suite du texte : les mêmes personnes gardent la même balise |
| Texte | `texte_balises_demo.txt` | contient déjà `[PERSONNE_1]` : avertissement attendu |
| Texte | `texte_nom_seul_demo.txt` | « Claire Martin » puis « Martin » seul, « M. Martin », « MARTIN » : même balise ; « martin-pêcheur » intact |
| Texte | `texte_bic_demo.txt` | BIC annoncés par « BIC » ou « SWIFT » ; « VIREMENT » et « PAIEMENT » restent lisibles |
| Texte | `reponse_ia_demo.txt` | réponse d'IA à coller pour remettre les vrais noms |
| Fichier | `Relance_delphine.salvatore@ateliers-tanguy.net_FR7616806050140009182736413_demo.txt` | e-mail et IBAN dans le **nom** du fichier seulement : le nom produit devient `Relance_[EMAIL]_[IBAN]_demo_ano_…` |
| Fichier | `997465075FEC20251231.txt`, `Contrat_prestation_Ateliers_Tanguy_EURL.docx` | nom du fichier produit masqué comme le contenu (SIREN du FEC, raison sociale) |
| PDF | `Bulletin_de_paie_2025-06_LACROIX_Damien.pdf` | nom « NOM_Prénom » masqué comme le « Prénom NOM » du bulletin |
| Fichier | `facture_tva_demo.txt` | n° de TVA intracommunautaire écrit par groupes |
| Fichier | `clients_unicode_demo.txt` | `clients_demo.xlsx` enregistré par Excel en « Texte Unicode » (UTF-16) |
| Fichier | `clients_binaire_demo.csv` | classeur `.xlsx` renommé en `.csv`, à refuser |
| Fichier | `bilan_commercial_demo.pptx` | graphique aux noms des commerciaux, notes, texte alternatif |
| Fichier | `suivi_heures_demo.xlsx` | un onglet par salarié, tableaux, formules croisées, commentaire, propriétés |
| Fichier | `suivi_heures_endommage_demo.xlsx` | classeur tronqué, à refuser |
| Fichier | `compte_rendu_revisions_demo.docx` | révisions suivies et commentaire Word |
| Fichier | `FS_Ateliers_Tanguy_EURL_plan_de_recolte_demo.docx` | spécification avec sommaire, noms de fichiers d'export, pronoms et fonctions (« Il », « Rédacteur », « le chef de plaine ») : aucun ne doit être signalé |
| Fichier | `synthese_tcd_demo.xlsx` | tableau croisé dynamique des heures par salarié |
| PDF | `note_dossier_capture_demo.pdf` | note avec une capture d'écran porteuse de données |
| PDF | `pdf_elements_caches_demo.pdf` | pièces jointes, tampon, JavaScript, texte alternatif, vignette |
| PDF | `pdf_texte_vectorise_demo.pdf` | attestation au texte converti en dessins, pied de page en vrai texte |
| PDF | `pdf_scan_interrogeable_demo.pdf` | capture du mail en image, avec la couche de texte invisible d'un copieur |
| PDF | `pdf_mixte_demo.pdf` | une page de texte suivie d'une page scannée |
| PDF | `pdf_protege_demo.pdf` | PDF protégé par mot de passe (`demo`) |
| PDF | `pdf_endommage_demo.pdf` | début d'un PDF sans le reste, à refuser |
| Image | `capture_mail_demo.png` | noms, e-mails, adresse, SIRET, IBAN, téléphone |
| Image | `capture_mail_demo.gif` | même capture dans un format hors liste, à refuser |
| Image | `capture_gommee_demo.png` | ligne effacée par transparence |
| Image | `photo_ecran_demo.jpg` | photo d'écran rangée à l'envers et penchée |
| Image | `scan_2pages_demo.tif` | image de deux pages, à refuser |
| Image | `image_geante_demo.png` | plus de 180 millions de pixels, à refuser |
| Image | `image_endommagee_demo.png` | fichier illisible, à refuser |
| Règles | `regles_demo.json`, `regles_demo.txt` | règles reçues d'un collègue et texte pour les essayer |
| Règles | `regle_lente_demo.json`, `regle_lente_demo.txt` | règle à expression catastrophique, coupée au bout de quelques secondes |
| Règles | `regles_abimees_demo.json` | fichier de règles illisible |
| Réglages | `preferences_abimees_demo.json` | fichier de préférences illisible |
