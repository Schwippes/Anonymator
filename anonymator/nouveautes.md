# Nouveautés

<!--
Page « Nouveautés » de l'écran À propos, pour l'utilisateur final.

Règles d'écriture :
- une entrée par version diffusée, la plus récente en haut ;
- trois à sept puces d'une phrase, sans jargon (pas de nom de module, de PR,
  de bibliothèque ni de format interne), sans nommer l'édition ;
- le détail technique reste dans docs/RELEASE.md.

« À venir » réunit ce qui partira avec la prochaine version : l'écran ne
l'affiche pas. À la release, renommer ce titre en « vX.Y.Z — AAAA-MM-JJ »
(le build refuse une version sans entrée, cf. anonymator/release.py).
L'écran affiche les 5 dernières versions jusqu'à celle de l'exe.
-->

## v0.13.0 — 2026-12-06

- Beaucoup moins de fausses alertes : les pronoms et les fonctions (« Il », « Rédacteur », « le chef de plaine »), les titres comme « Table des matières », les noms de fichiers et les lignes de sommaire ne sont plus pris pour des personnes ou des mots de passe.
- Word et PowerPoint : deux mots séparés par une tabulation ou un retour à la ligne ne sont plus lus comme un seul mot.
- Le nom du fichier anonymisé est masqué lui aussi : un nom, une société ou un numéro qui figurait dans le nom d'origine y est remplacé comme dans le document. Un interrupteur dans Réglages permet de garder le nom d'origine.
- Un nom de famille employé seul (« Martin », « M. Martin ») est masqué quand la personne a été reconnue ailleurs dans le texte ; s'il peut désigner deux personnes, il est signalé « à vérifier ».
- Le BIC d'un compte bancaire est désormais masqué, quand « BIC » ou « SWIFT » l'annonce ; les mots ordinaires en capitales restent lisibles.
- Les villes (Lyon, Toulouse…) sont masquées comme les autres données : [VILLE_1], [VILLE_2]… Le type « Ville » peut être coupé dans les Réglages.

## v0.12.0 — 2026-12-04

- Chaque écran a été passé en revue sous l'angle de la sécurité : de nombreux cas où une donnée pouvait rester lisible dans le fichier produit sont corrigés.
- Word, Excel et PowerPoint : commentaires, vignettes, propriétés cachées, graphiques et noms de feuilles sont désormais nettoyés eux aussi.
- PDF : calques masqués, texte hors de la page, pièces jointes, liens vers une adresse e-mail et scans « avec texte » sont traités ou refusés.
- Images : le bord des lettres ne reste plus visible, et une image couchée, à l'envers ou penchée est caviardée au bon endroit.
- Modèle de détection : une fois téléchargé, il fonctionne entièrement hors connexion et le téléchargement est deux fois plus léger.
- Règles personnelles : les variantes d'écriture (accents, espaces) sont reconnues, et une règle mal écrite est signalée au lieu d'être ignorée.
- Écran À propos : mentions légales complètes et cette page des nouveautés.

## v0.11.0 — 2026-12-03

- Pseudonymes numérotés : chaque personne reçoit son propre repère ([PERSONNE_1], [PERSONNE_2]…), dans les écrans Texte, Fichier et PDF.
- Nouvelle page « Réponse de l'IA » : collez la réponse d'une IA, l'application y remet les vrais noms.
- La correspondance entre repères et vrais noms reste en mémoire, n'est jamais enregistrée et s'efface à la remise à zéro et à la fermeture.
- Un interrupteur permet de revenir au masquage simple, [PERSONNE] pour tous.

## v0.10.0 — 2026-12-03

- PDF : le texte des images collées dans une page (capture, tampon) est désormais lu et caviardé.
- PDF dont le texte est dessiné, ou qui mêle pages scannées et pages texte : refusés plutôt que livrés sans masquage.
- Nouveau bouton « Remise à zéro » sur chaque écran.
- Corrections de plantages lors d'une seconde analyse ou d'un second téléchargement du modèle.

## v0.9.1 — 2026-09-30

- Nouveau mode Image : captures d'écran, scans et photos, lus sans connexion. Vous validez les zones proposées et tracez à la souris ce qui a été manqué.
- Sur les images, seul le mot sensible est caviardé, pas la ligne entière.
- IBAN et numéros de sécurité sociale séparés par des espaces insécables, fréquents dans Word et les PDF, sont de nouveau masqués.
- SIRET écrit par groupes de chiffres détecté ; dans les fichiers comptables, plus de montants pris pour des numéros de téléphone.
- Mise à jour recommandée : certaines de ces données restaient lisibles dans les versions précédentes.

## v0.8.1 — 2026-09-22

- Au premier lancement, une invitation facultative à vous enregistrer, jamais bloquante.
- Le formulaire s'ouvre dans votre navigateur : l'application n'envoie toujours rien en ligne.
- Bouton « Nous contacter » dans l'écran À propos.

## v0.7.0 — 2026-09-17

- Revue de sécurité : douze cas où des données restaient lisibles dans le fichier produit sont corrigés (colonnes non lues, titres de colonnes, champs de formulaire PDF, révisions Word, commentaires Excel…).
- Le code postal est masqué par défaut et la date de naissance est détectée.
- Un même fichier peut donc sortir plus masqué qu'avec la version précédente.
