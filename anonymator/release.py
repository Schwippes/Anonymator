"""Garde-fous de build : la version affichée par l'exe doit être celle du code compilé.

L'écran « À propos » affiche `anonymator.__version__`, lu dans le code compilé :
l'exe reçoit donc toujours le numéro de la version qu'il contient. Ce qui
peut tromper, c'est de compiler un autre code que celui de la version annoncée
(commits de `main` après le tag, fichiers modifiés non commités). D'où :

    python -m anonymator.release check

appelé par `scripts/build.ps1` et `scripts/build.sh` avant PyInstaller. Il
échoue si le commit compilé ne porte pas le tag `v<__version__>` ou si des
fichiers suivis sont modifiés. Les scripts permettent de passer outre pour un
build hors release, qui n'est alors pas diffusable (nom d'archive marqué).

Module sans dépendance (stdlib seule) : lancé avant que PyInstaller n'importe
quoi que ce soit, et testable sans git.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

from anonymator import __version__
from anonymator.changelog import has_entry


def version_tuple(version: str) -> tuple[int, int, int, int]:
    """« 0.11.0 » → (0, 11, 0, 0) pour la ressource de version Windows.

    Un suffixe (« 0.12.0-dev ») est ignoré ; les champs manquants valent 0."""
    nums = [int(n) for n in re.findall(r"\d+", version.split("-")[0].split("+")[0])][:4]
    return tuple(nums + [0] * (4 - len(nums)))  # type: ignore[return-value]


def release_problems(version: str, tags_at_head: list[str], dirty: list[str],
                     has_changelog: bool = True) -> list[str]:
    """Raisons pour lesquelles ce commit n'est pas la release `version` (vide = OK)."""
    problems = []
    if not has_changelog:
        problems.append(
            f"anonymator/nouveautes.md n'a pas d'entrée « v{version} » : la page "
            f"Nouveautés de l'écran À propos n'annoncerait pas cette version. Renommer "
            f"« À venir » en « v{version} — AAAA-MM-JJ ».")
    expected = f"v{version}"
    if expected not in tags_at_head:
        found = ", ".join(tags_at_head) if tags_at_head else "aucun tag"
        problems.append(
            f"le commit compilé ne porte pas le tag {expected} ({found}). "
            f"L'exe afficherait v{version} avec un autre code : se placer sur le tag "
            f"(git checkout {expected}) ou bumper la version.")
    if dirty:
        listed = ", ".join(dirty[:5]) + (" …" if len(dirty) > 5 else "")
        problems.append(f"fichiers modifiés non commités : {listed}.")
    return problems


def _git(root: Path, *args: str) -> list[str]:
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True,
                         text=True, check=True).stdout
    return [line for line in out.splitlines() if line.strip()]


def _tags_at_head(root: Path) -> list[str]:
    tags = _git(root, "tag", "--points-at", "HEAD")
    # CI déclenchée par un tag : le nom du tag est aussi fourni par l'environnement.
    if os.environ.get("GITHUB_REF_TYPE") == "tag" and os.environ.get("GITHUB_REF_NAME"):
        tags.append(os.environ["GITHUB_REF_NAME"])
    return tags


def _dirty(root: Path) -> list[str]:
    return [line[3:] for line in _git(root, "status", "--porcelain", "--untracked-files=no")]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["version"]:
        print(__version__)
        return 0
    if argv[:1] != ["check"]:
        print("usage : python -m anonymator.release check|version", file=sys.stderr)
        return 2
    root = Path(__file__).resolve().parents[1]
    try:
        problems = release_problems(__version__, _tags_at_head(root), _dirty(root),
                                    has_changelog=has_entry(__version__))
    except (OSError, subprocess.CalledProcessError) as e:
        problems = [f"impossible d'interroger git ({e})."]
    if problems:
        print(f"Build de release v{__version__} refusé :", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    print(f"OK : le commit compilé est bien la release v{__version__}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
