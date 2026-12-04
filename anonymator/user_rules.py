import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Moteur `regex` plutôt que `re` : il accepte un délai (`timeout`) et rend la
# main aux autres fils pendant la recherche (`concurrent`). Avec `re`, un motif
# catastrophique (« (a|aa)+$ ») figeait toute l'application, interface
# comprise, sans recours. Déjà embarqué (dépendance de transformers).
import regex

from anonymator.core.jsonstore import read_json_dict, write_json_atomic
from anonymator.model import Entity

# Délai maximal d'une règle sur un texte (secondes). Au-delà, l'analyse
# s'arrête avec un message (RuleTimeout) : une règle « Toujours masquer » qui
# n'a pas pu s'appliquer ne doit pas laisser passer la valeur en silence.
DETECT_TIMEOUT = 5.0
# Délai du test de coût fait à la création d'une règle.
_PROBE_TIMEOUT = 0.3

# Caractères ramenés à leur forme simple avant comparaison : apostrophes et
# traits d'union typographiques (Word les insère tout seuls).
_PUNCT = {"\u2019": "'", "\u2018": "'", "\u02bc": "'", "\u2010": "-",
          "\u2011": "-", "\u2212": "-"}

_WILDCARDS = set("#?*")


class RuleTimeout(RuntimeError):
    """Une règle a dépassé DETECT_TIMEOUT : analyse arrêtée."""


def fold(text: str) -> tuple[str, list[int]]:
    """Forme de comparaison des règles : accents retirés, espaces de toute
    sorte (insécable, fine, tabulation, retour à la ligne) ramenés à une
    seule espace, apostrophes et traits d'union typographiques simplifiés.

    Retourne le texte plié et, pour chacun de ses caractères, l'indice du
    caractère d'origine : une correspondance trouvée dans le texte plié se
    reporte ainsi exactement sur le texte d'origine. La casse est laissée
    à l'option IGNORECASE du motif."""
    out: list[str] = []
    idx: list[int] = []
    prev_space = False
    for i, c in enumerate(text):
        if c.isspace():
            if not prev_space:
                out.append(" ")
                idx.append(i)
            prev_space = True
            continue
        prev_space = False
        c = _PUNCT.get(c, c)
        base = "".join(ch for ch in unicodedata.normalize("NFKD", c)
                       if not unicodedata.combining(ch))
        for ch in base:
            out.append(ch)
            idx.append(i)
    return "".join(out), idx


def _fold_str(text: str) -> str:
    return fold(text)[0]


def compile_pattern(mode: str, pattern: str) -> "regex.Pattern | None":
    """Traduit un motif utilisateur en regex, casse et accents ignorés.

    mode="simple" : # → un chiffre, ? → un caractère (hors espace),
    * → n'importe quelle suite sans espace ; tout autre caractère est
    échappé littéralement. Le joker * s'arrête aux espaces : « FACT.* » vise
    un code, pas le reste de la ligne, et « CUMA* » ne couvre pas « CUMA de
    la Vallée chez Jean Dupont ». Pour plusieurs mots, le mode expert.
    mode="regex"  : le motif est une regex brute.

    Le motif est plié comme le texte (cf. `fold`) : « Hélène Martin » vaut
    pour « Helene Martin » ou « Hélène Martin » avec une espace insécable.
    Retourne None si le motif n'est pas exploitable (regex invalide, motif
    absent ou d'un autre type que texte).
    """
    if not isinstance(pattern, str) or not pattern.strip():
        return None
    folded = _fold_str(pattern)
    if mode == "simple":
        parts = []
        for ch in folded:
            if ch == "#":
                parts.append(r"\d")
            elif ch == "?":
                parts.append(r"\S")
            elif ch == "*":
                parts.append(r"\S*")
            else:
                parts.append(regex.escape(ch))
        rx = "".join(parts)
    elif mode == "regex":
        rx = folded
    else:
        return None
    try:
        return regex.compile(rx, regex.IGNORECASE | regex.V0)
    except (regex.error, ValueError, OverflowError):
        return None


# Textes de sonde du test de coût : longues suites répétitives, là où un
# motif à quantificateurs imbriqués explose.
_PROBES = ["a" * 3000 + "!", "1" * 3000 + "x", "ab " * 1000 + "!",
           "aA1-_. " * 500 + "\x00", " " * 3000 + "!"]


def is_too_costly(pat: "regex.Pattern") -> bool:
    """Vrai si le motif met trop de temps sur un texte de sonde : il bloquerait
    l'analyse des vrais documents."""
    for probe in _PROBES:
        try:
            for _ in pat.finditer(probe, timeout=_PROBE_TIMEOUT, concurrent=True):
                pass
            pat.fullmatch(probe, timeout=_PROBE_TIMEOUT, concurrent=True)
        except TimeoutError:
            return True
    return False


# Valeurs sensibles typiques : une règle « Ne jamais masquer » à joker qui en
# couvre une laisserait passer bien plus que ce qu'on visait.
SENSITIVE_SAMPLES = [
    "Jean Dupont", "Alain", "jean.dupont@exemple.fr", "06 12 34 56 78",
    "+33 6 12 34 56 78", "FR76 3000 6000 0112 3456 7890 189",
    "1 85 05 78 006 084 36", "12 rue des Lilas", "732 829 320 00074",
]


def broad_keep_examples(mode: str, pattern: str) -> list[str]:
    """Valeurs sensibles typiques qu'une règle « Ne jamais masquer » laisserait
    en clair. Vide pour un motif sans joker (valeur exacte voulue)."""
    if mode == "simple" and not (_WILDCARDS & set(pattern or "")):
        return []
    pat = compile_pattern(mode, pattern)
    if pat is None:
        return []
    out = []
    for v in SENSITIVE_SAMPLES:
        try:
            if pat.fullmatch(_fold_str(v), timeout=_PROBE_TIMEOUT):
                out.append(v)
        except TimeoutError:
            pass
    return out


def keep_term_rule(term: str) -> "Rule":
    """Règle « Ne jamais masquer » reprise d'un terme de l'ancienne liste
    d'exclusion. Le terme était une valeur exacte : un #, ? ou * qu'il
    contient reste littéral (mode expert, échappé) au lieu de devenir joker."""
    if _WILDCARDS & set(term):
        return Rule("regex", regex.escape(term), "keep", True,
                    "importé de la liste d'exclusion")
    return Rule("simple", term, "keep", True, "importé de la liste d'exclusion")


_FALSE = {"false", "faux", "non", "no", "0", "off", ""}


def _as_bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().lower() not in _FALSE
    return bool(v)


@dataclass
class Rule:
    mode: str          # "simple" | "regex"
    pattern: str
    action: str        # "keep" | "mask"
    enabled: bool = True
    note: str = ""


class UserRules:
    def __init__(self, rules: list[Rule]):
        self.rules = rules
        # Copie mise de côté si le fichier était illisible (cf. load).
        self.set_aside: Path | None = None
        self._compiled: list[tuple[Rule, "regex.Pattern"]] = []
        # Règles inertes (motif invalide, action ou mode inconnus) : gardées
        # dans le fichier tel quel, mais signalées à l'écran (`problem`).
        self.invalid: list[Rule] = []
        self._problems: dict[int, str] = {}
        for r in rules:
            reason = self._check(r)
            if reason:
                self.invalid.append(r)
                self._problems[id(r)] = reason
            else:
                self._compiled.append((r, compile_pattern(r.mode, r.pattern)))

    @staticmethod
    def _check(r: Rule) -> str:
        if not isinstance(r.pattern, str) or not r.pattern.strip():
            return "motif vide ou absent"
        if r.action not in ("keep", "mask"):
            return f"action inconnue « {r.action} » (attendu : keep ou mask)"
        if r.mode not in ("simple", "regex"):
            return f"mode inconnu « {r.mode} » (attendu : simple ou regex)"
        if compile_pattern(r.mode, r.pattern) is None:
            return "expression régulière invalide"
        return ""

    def problem(self, rule: Rule) -> str:
        """Raison pour laquelle la règle est inerte, ou chaîne vide."""
        return self._problems.get(id(rule), "")

    def keep_matches(self, value: str) -> bool:
        """Vrai si une règle « Ne jamais masquer » couvre toute la valeur.
        Un délai dépassé compte pour « non » : dans le doute, on masque."""
        folded = _fold_str(value).strip()
        for r, pat in self._compiled:
            if not (r.enabled and r.action == "keep"):
                continue
            try:
                if pat.fullmatch(folded, timeout=DETECT_TIMEOUT, concurrent=True):
                    return True
            except TimeoutError:
                continue
        return False

    def mask_rules(self) -> list[tuple[Rule, "regex.Pattern"]]:
        return [(r, pat) for r, pat in self._compiled
                if r.enabled and r.action == "mask"]

    # --- persistance -------------------------------------------------
    @classmethod
    def from_dicts(cls, dicts: list[dict]) -> "UserRules":
        """Lecture indulgente d'un fichier écrit ou retouché à la main :
        « expert » vaut « regex », « enabled » écrit en texte (« false »,
        « non ») est compris. Le reste n'est pas deviné : une action ou un
        mode inconnus rendent la règle inerte et signalée (cf. `problem`)."""
        rules = []
        for d in dicts:
            mode = d.get("mode", "simple")
            if isinstance(mode, str) and mode.strip().lower() in ("expert", "regex"):
                mode = "regex"
            rules.append(Rule(mode=mode,
                              pattern=d.get("pattern", ""),
                              action=d.get("action", "keep"),
                              enabled=_as_bool(d.get("enabled", True)),
                              note=d.get("note", "") or ""))
        return cls(rules)

    def to_dicts(self) -> list[dict]:
        return [{"mode": r.mode, "pattern": r.pattern, "action": r.action,
                 "enabled": r.enabled, "note": r.note} for r in self.rules]

    @classmethod
    def load(cls, path: Path,
             fallback_terms: list[str] | None = None) -> "UserRules":
        """Fichier illisible : mis de côté (cf. core/jsonstore), on repart de
        l'état d'une première installation et `set_aside` le signale (l'écran
        principal prévient l'utilisateur au démarrage)."""
        res = read_json_dict(path)
        if res.data is not None:
            rules = res.data.get("rules", [])
            if not isinstance(rules, list):
                rules = []
            return cls.from_dicts([d for d in rules if isinstance(d, dict)])
        rules = [keep_term_rule(t) for t in (fallback_terms or [])]
        obj = cls(rules)
        if res.set_aside is not None or not path.exists():
            obj.save(path)
        obj.set_aside = res.set_aside
        return obj

    def save(self, path: Path) -> None:
        write_json_atomic(path, {"rules": self.to_dicts()})


def _word_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    """Étend [start, end) au mot entier : une règle qui tombe au milieu d'un
    mot (« A####### » dans « A12345678 ») ne doit pas en laisser un morceau
    en clair. Masquer un peu plus est sans risque, moins ne l'est pas."""
    while start > 0 and text[start - 1].isalnum():
        start -= 1
    while end < len(text) and text[end].isalnum():
        end += 1
    return start, end


def detect_forced(text: str, rules: UserRules) -> list[Entity]:
    """Émet une entité REGLE_INTERNE par occurrence d'un motif action=mask.

    La recherche se fait sur le texte plié (cf. `fold`), les positions sont
    reportées sur le texte d'origine. Une règle qui dépasse DETECT_TIMEOUT
    arrête l'analyse (RuleTimeout) : sortir le document sans elle laisserait
    passer ce qu'elle devait masquer."""
    out: list[Entity] = []
    masks = rules.mask_rules()
    if not masks:
        return out
    folded, idx = fold(text)
    for rule, pat in masks:
        try:
            matches = list(pat.finditer(folded, timeout=DETECT_TIMEOUT,
                                        concurrent=True))
        except TimeoutError:
            raise RuleTimeout(
                f"La règle « {rule.pattern} » met trop de temps à s'appliquer. "
                "L'analyse est arrêtée pour ne rien laisser en clair : "
                "simplifiez cette règle ou désactivez-la dans « Gestion des "
                "règles ».") from None
        for m in matches:
            if m.start() == m.end():          # match vide (ex. '*') → ignoré
                continue
            start, end = _word_bounds(text, idx[m.start()], idx[m.end() - 1] + 1)
            out.append(Entity("REGLE_INTERNE", text[start:end],
                              start, end, "rule", 1.0))
    return out


def apply_allow(entities: list[Entity], rules: UserRules) -> list[Entity]:
    """Retire les entités dont la valeur correspond à une règle action=keep."""
    return [e for e in entities if not rules.keep_matches(e.value)]
