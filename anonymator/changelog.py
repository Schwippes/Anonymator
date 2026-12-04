"""Page « Nouveautés » de l'écran À propos : lecture de `nouveautes.md`.

`nouveautes.md` est le journal des versions écrit pour l'utilisateur final
(le détail technique reste dans docs/RELEASE.md). Il est livré dans l'exe
(datas du .spec) et lu localement : aucun accès réseau ni git.

Module sans dépendance (stdlib seule) : `anonymator.release` s'en sert avant
le build pour refuser une version qui n'a pas d'entrée.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

REPO_URL = "https://github.com/gudr-perso/Anonymator"
CHANGELOG_PATH = Path(__file__).resolve().parent / "nouveautes.md"
SHOWN = 5          # nombre de versions affichées dans l'écran

_MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet",
           "août", "septembre", "octobre", "novembre", "décembre")
_HEADING = re.compile(r"^##\s+v(\d+\.\d+\.\d+)\s+[—-]\s+(\d{4}-\d{2}-\d{2})\s*$")


@dataclass(frozen=True)
class Release:
    version: str
    date: date
    items: tuple[str, ...]

    @property
    def tag_url(self) -> str:
        """Code source de la version sur GitHub (tag vX.Y.Z, posé à la release)."""
        return f"{REPO_URL}/tree/v{self.version}"

    @property
    def date_label(self) -> str:
        """« 3 décembre 2026 »."""
        day = "1er" if self.date.day == 1 else str(self.date.day)
        return f"{day} {_MONTHS[self.date.month - 1]} {self.date.year}"


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in re.findall(r"\d+", version.split("-")[0])[:3])


def parse(text: str) -> list[Release]:
    """Entrées « ## vX.Y.Z — AAAA-MM-JJ » suivies de puces « - ».

    Les autres titres (« À venir ») et leurs puces sont ignorés, ainsi que les
    commentaires HTML. Une puce peut continuer sur les lignes suivantes."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    releases: list[Release] = []
    current: tuple[str, date, list[str]] | None = None

    def close():
        if current is not None:
            releases.append(Release(current[0], current[1], tuple(current[2])))

    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            close()
            m = _HEADING.match(line)
            current = (m.group(1), date.fromisoformat(m.group(2)), []) if m else None
        elif current is None or not line:
            continue
        elif line.startswith("- "):
            current[2].append(line[2:].strip())
        elif current[2]:
            current[2][-1] += " " + line
    close()
    return releases


def load(path: Path = CHANGELOG_PATH) -> list[Release]:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except OSError:
        return []


def recent(releases: list[Release], up_to: str, count: int = SHOWN) -> list[Release]:
    """Les `count` dernières versions jusqu'à `up_to` inclus, de la plus récente
    à la plus ancienne. Une entrée préparée pour une version future n'apparaît
    pas dans un exe plus ancien."""
    kept = [r for r in releases if _key(r.version) <= _key(up_to)]
    return sorted(kept, key=lambda r: _key(r.version), reverse=True)[:count]


def has_entry(version: str, path: Path = CHANGELOG_PATH) -> bool:
    return any(r.version == version for r in load(path))
