"""Lecture tolérante et écriture atomique des fichiers de réglages JSON
(`preferences.json`, `user_rules.json`).

Écriture : dans un fichier temporaire du même dossier, vidé sur disque, puis
substitué d'un coup (`os.replace`). Une coupure de courant ou un plantage en
pleine écriture laisse l'ancien fichier intact, jamais un fichier tronqué.

Lecture : un fichier illisible (JSON tronqué, mauvais encodage, mauvais type
racine) ne doit plus empêcher l'application de démarrer. Il est mis de côté
sous `<nom>.illisible-<horodatage>.json` (rien n'est effacé) et l'appelant
repart des valeurs par défaut, en le disant à l'utilisateur."""
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass
class LoadResult:
    data: dict | None              # None : fichier absent ou illisible
    set_aside: Path | None = None  # copie mise de côté si illisible


def write_json_atomic(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def read_json_dict(path: Path) -> LoadResult:
    """Contenu de `path` s'il s'agit d'un objet JSON lisible."""
    path = Path(path)
    if not path.exists():
        return LoadResult(None)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return LoadResult(data)
    except (OSError, UnicodeDecodeError, ValueError):
        pass
    return LoadResult(None, _set_aside(path))


def _set_aside(path: Path) -> Path | None:
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    target = path.with_name(f"{path.stem}.illisible-{stamp}{path.suffix}")
    try:
        os.replace(path, target)
        return target
    except OSError:
        return None
