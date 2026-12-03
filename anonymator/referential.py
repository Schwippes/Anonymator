import json
from pathlib import Path
from anonymator.textnorm import normalize
from anonymator.user_rules import UserRules, Rule

_TYPE_TO_NER_LABEL = {
    "PERSON": "personne",
    "ADDRESS": "adresse postale",
    "ORG": "organisation",
}
_DEFAULT_PATH = Path(__file__).parent / "config" / "entities.json"
_STOPLIST_PATH = Path(__file__).parent / "config" / "ner_stoplist.json"


class Referential:
    def __init__(self, entries: list[dict],
                 overrides: dict[str, bool] | None = None,
                 stoplist: list[str] | None = None,
                 user_rules: UserRules | None = None):
        self._by_code = {e["code"]: e for e in entries}
        self._overrides = overrides or {}
        self._stoplist = stoplist or []
        self.user_rules = user_rules or self._seed_rules_from_stoplist()
        # Étiqueteur optionnel (pseudonymes numérotés) : voir with_tagger.
        self.tagger = None

    def _seed_rules_from_stoplist(self) -> UserRules:
        return UserRules([Rule("simple", t, "keep", True,
                               "importé de la liste d'exclusion")
                          for t in self._stoplist])

    def with_user_rules(self, user_rules: UserRules) -> "Referential":
        out = Referential(list(self._by_code.values()),
                          self._overrides, self._stoplist, user_rules)
        out.tagger = self.tagger
        return out

    def with_tagger(self, tagger) -> "Referential":
        """Copie qui écrit, pour chaque entité, l'étiquette donnée par `tagger`
        (pseudonymes numérotés) au lieu de l'étiquette du type. Passer cette
        copie à un écrivain de fichier suffit : tous passent par tag_entity."""
        out = Referential(list(self._by_code.values()),
                          self._overrides, self._stoplist, self.user_rules)
        out.tagger = tagger
        return out

    def tag_entity(self, e) -> str:
        """Étiquette écrite à la place de l'entité `e`."""
        if self.tagger is not None:
            return self.tagger.tag(e)
        return self.tag_for(e.type)

    @classmethod
    def load_default(cls, overrides: dict[str, bool] | None = None) -> "Referential":
        data = json.loads(_DEFAULT_PATH.read_text(encoding="utf-8"))
        stoplist: list[str] = []
        if _STOPLIST_PATH.exists():
            stoplist = json.loads(_STOPLIST_PATH.read_text(encoding="utf-8"))
        return cls(data["entities"], overrides=overrides, stoplist=stoplist)

    def codes(self) -> list[str]:
        """Tous les types du référentiel, actifs ou non."""
        return list(self._by_code)

    def tag_for(self, code: str) -> str:
        return self._by_code[code]["tag"]

    def label_for(self, code: str) -> str:
        """Libellé lisible du type (repli sur le code si absent)."""
        return self._by_code.get(code, {}).get("label", code)

    def is_active(self, code: str) -> bool:
        if code in self._overrides:
            return self._overrides[code]
        return self._by_code.get(code, {}).get("active", False)

    def active_ner_labels(self) -> list[str]:
        return [_TYPE_TO_NER_LABEL[c] for c in self._by_code
                if self._by_code[c]["method"] == "ner" and self.is_active(c)
                and c in _TYPE_TO_NER_LABEL]

    def active_deterministic_types(self) -> set[str]:
        return {c for c, e in self._by_code.items()
                if e["method"] == "deterministic" and self.is_active(c)}

    def active_codes(self) -> list[str]:
        """Codes des types actifs, dans l'ordre du référentiel.

        Sert à la détection automatique, qui respecte l'état du référentiel."""
        return [c for c in self._by_code if self.is_active(c)]

    def forceable_codes(self) -> list[str]:
        """Codes proposables au forçage manuel d'une colonne, dans l'ordre du
        référentiel. Un forçage étant une décision explicite de l'utilisateur,
        les types inactifs (POSTAL_CODE, BIC, URL) y figurent — à la différence
        de la détection automatique. Le pseudo-type neutre `MASK` en est exclu :
        l'UI le présente à part, pour masquer une colonne sans type sémantique."""
        return [c for c in self._by_code if c != "MASK"]

    def ner_stoplist(self) -> set[str]:
        return {normalize(t) for t in self._stoplist}

    def stoplist_terms(self) -> list[str]:
        """Termes bruts de la liste d'exclusion (avant normalisation)."""
        return list(self._stoplist)

    def sensitivity_for(self, code: str) -> str:
        return self._by_code.get(code, {}).get("sensitivity", "Basse")
