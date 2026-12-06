from dataclasses import dataclass, field, asdict
from pathlib import Path
from anonymator.core.jsonstore import read_json_dict, write_json_atomic


def _typed(value, kind, default):
    return value if isinstance(value, kind) else default


@dataclass
class Preferences:
    theme: str = "cuma"
    output_dir: str | None = None
    entity_overrides: dict[str, bool] = field(default_factory=dict)
    ner_stoplist: list[str] | None = None
    # Invitation à s'enregistrer : "pending" | "done" | "never"
    registration: str = "pending"
    launch_count: int = 0
    # Pseudonymes numérotés ([PERSONNE_1]) plutôt qu'étiquette unique ([PERSONNE])
    pseudonyms: bool = True
    # Masquer aussi dans le nom du fichier produit ce que le contenu masque
    anonymize_filename: bool = True
    # Rempli au chargement si le fichier était illisible et a été mis de côté
    # (jamais enregistré) : MainWindow le signale à l'utilisateur.
    set_aside: Path | None = field(default=None, repr=False, compare=False)

    def save(self, path: Path) -> None:
        data = asdict(self)
        data.pop("set_aside", None)
        write_json_atomic(path, data)

    @classmethod
    def load(cls, path: Path) -> "Preferences":
        res = read_json_dict(path)
        if res.data is None:
            return cls(set_aside=res.set_aside)
        data = res.data
        overrides = _typed(data.get("entity_overrides"), dict, {})
        stoplist = data.get("ner_stoplist")
        if not (isinstance(stoplist, list) and all(isinstance(t, str) for t in stoplist)):
            stoplist = None
        output_dir = data.get("output_dir")
        return cls(theme=_typed(data.get("theme"), str, "cuma"),
                   output_dir=output_dir if isinstance(output_dir, str) and output_dir else None,
                   entity_overrides={k: v for k, v in overrides.items()
                                     if isinstance(k, str) and isinstance(v, bool)},
                   ner_stoplist=stoplist,
                   registration=_typed(data.get("registration"), str, "pending"),
                   launch_count=_typed(data.get("launch_count"), int, 0),
                   pseudonyms=_typed(data.get("pseudonyms"), bool, True),
                   anonymize_filename=_typed(data.get("anonymize_filename"), bool, True))
