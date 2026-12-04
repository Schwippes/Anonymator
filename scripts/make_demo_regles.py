"""Génère les fichiers d'exemple des points « Gestion des règles » du mémo
de contrôle :

    .venv/Scripts/python scripts/make_demo_regles.py

- `regles_demo.json` : un fichier de règles comme on en reçoit d'un collègue,
  à copier dans le dossier `.anonymator` de l'utilisateur (sous le nom
  `user_rules.json`). Il contient les règles à tester sur `regles_demo.txt`,
  une règle écrite à la main avec une action inconnue (« masquer » au lieu de
  « mask »), une autre désactivée en texte (`"enabled": "false"`) ;
- `regles_demo.txt` : le texte qui pose les variantes que les règles
  laissaient passer (sans accents, espace insécable, double espace, retour à
  la ligne, trait d'union insécable, code plus long que le motif) ;
- `regle_lente_demo.json` et `regle_lente_demo.txt` : une règle catastrophique
  « (a|aa)+$ » et le texte qui la fait exploser : l'analyse doit s'arrêter
  avec un message au bout de quelques secondes, sans figer l'application.

**Toutes les données sont fictives.**
"""
import json
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
EX = RACINE / "exemples"
NBSP, NNBSP, NBHY = " ", " ", "‑"


def regles():
    rules = [
        {"mode": "simple", "pattern": "Hélène Martin", "action": "mask",
         "enabled": True, "note": "cliente du dossier"},
        {"mode": "simple", "pattern": "DOS-#### ####", "action": "mask",
         "enabled": True, "note": "numéros de dossier"},
        {"mode": "simple", "pattern": "A#######", "action": "mask",
         "enabled": True, "note": "numéros d'adhérent"},
        {"mode": "simple", "pattern": "CUMA*", "action": "keep",
         "enabled": True, "note": "nos CUMA (un seul mot)"},
        {"mode": "simple", "pattern": "Durand", "action": "masquer",
         "enabled": True, "note": "écrite à la main : action inconnue"},
        {"mode": "simple", "pattern": "Projet Ardoise", "action": "mask",
         "enabled": "false", "note": "désactivée à la main"},
    ]
    (EX / "regles_demo.json").write_text(
        json.dumps({"rules": rules}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    texte = "\n".join([
        "Note de suivi du dossier DOS-2024 0012 (fictif)",
        "",
        "1. Hélène Martin a rappelé ce matin.",
        "2. Sans accents : Helene Martin confirme le rendez-vous.",
        f"3. Espace insécable : Hélène{NBSP}Martin signe le bon.",
        "4. Deux espaces : Hélène  Martin, en copie.",
        "5. Coupure de ligne : le dossier de Hélène",
        "   Martin est complet.",
        f"6. Dossier avec espace fine insécable : DOS-2024{NNBSP}0013.",
        f"7. Dossier avec trait d'union insécable : DOS{NBHY}2024 0014.",
        "8. Adhérent A1234567, et code plus long A12345678.",
        "9. Courrier : CUMA de la Vallée chez Jean Dupont, 06 12 34 56 78.",
        "10. M. Durand est absent ; le Projet Ardoise reprend lundi.",
    ]) + "\n"
    (EX / "regles_demo.txt").write_text(texte, encoding="utf-8")


def regle_lente():
    rules = [{"mode": "regex", "pattern": "(a|aa)+$", "action": "mask",
              "enabled": True, "note": "règle catastrophique (exemple)"}]
    (EX / "regle_lente_demo.json").write_text(
        json.dumps({"rules": rules}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    (EX / "regle_lente_demo.txt").write_text(
        "Relevé de la sonde : " + "a" * 60 + "!\n", encoding="utf-8")


if __name__ == "__main__":
    regles()
    regle_lente()
    print("Exemples écrits dans", EX)
