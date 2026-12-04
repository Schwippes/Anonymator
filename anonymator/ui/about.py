"""Contenu de l'écran « À propos » — mentions légales (AGPL-3.0, LGPL-3.0).

Source unique des textes et de la liste des composants affichés par
`about_screen.py` : les tests vérifient ce module ET l'écran construit à partir
de lui, pour qu'une licence ne puisse pas disparaître de l'un sans l'autre.

Aucun accès git ni réseau (compatible exe PyInstaller gelé).

- AGPL-3.0 §5 d) : une interface interactive affiche des « mentions légales
  appropriées » : avis de droit d'auteur, absence de garantie, licence et
  moyen d'en lire le texte.
- LGPL-3.0 §4 d) : une application qui affiche des avis de droit d'auteur doit
  y inclure celui de Qt et renvoyer au texte de la LGPL et de la GPL.
"""
import sys
from dataclasses import dataclass
from pathlib import Path

from anonymator.changelog import REPO_URL  # source unique, réexportée

COPYRIGHT = "© 2026 les contributeurs d'Anonymator"
NO_WARRANTY = ("Ce programme est fourni SANS AUCUNE GARANTIE, dans la mesure "
               "permise par la loi. Vous pouvez le redistribuer et le modifier "
               "selon les termes de la licence GNU AGPL version 3 ou ultérieure.")


@dataclass(frozen=True)
class Component:
    name: str
    description: str
    licence: str
    shipped: bool = True     # False : téléchargé au premier lancement, pas livré


COMPONENTS = (
    Component("PyMuPDF", "© Artifex Software · lecture & écriture PDF", "AGPL-3.0"),
    Component("Qt / PySide6", "© The Qt Company · interface graphique", "LGPL-3.0"),
    Component("RapidOCR + modèles PP-OCR", "lecture du texte des images "
              "(modèles livrés avec l'application)", "Apache-2.0"),
    Component("OpenCV", "traitement d'image pour l'OCR", "Apache-2.0"),
    Component("PyTorch", "© Meta et contributeurs · calcul du modèle", "BSD-3-Clause"),
    Component("GLiNER", "urchade/gliner_multi-v2.1 · détection d'entités "
              "(modèle téléchargé au premier lancement)", "Apache-2.0", shipped=False),
)

# Couleur du badge de licence : rouge pour les copyleft, vert pour le reste.
COPYLEFT = {"AGPL-3.0", "LGPL-3.0"}


def resource_root() -> Path:
    """Dossier où vivent LICENSE et third-party-licenses/.

    Exe gelé : `sys._MEIPASS` (le .spec y dépose les deux, cf. `datas`).
    Développement : la racine du dépôt."""
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return Path(base)
    return Path(__file__).resolve().parents[2]


def licence_path() -> Path:
    return resource_root() / "LICENSE"


def third_party_dir() -> Path:
    return resource_root() / "third-party-licenses"
