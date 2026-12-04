"""Table des pseudonymes : `[PERSONNE_1]`, `[ORG_2]`… et remise des vrais noms.

La table vit en mémoire seulement, le temps d'un document : elle n'est jamais
écrite sur disque. Elle associe à chaque nom distinct un numéro par type, dans
l'ordre de première apparition, et rattache les variantes d'un même nom
(« Claire », « C. Martin » → Claire Martin) quand le rattachement est sûr. Quand
il ne l'est pas (deux Martin dans le document), la variante reçoit son propre
numéro et l'entrée est marquée ambiguë : l'utilisateur tranche.

Les numéros donnés ne changent plus tant que la table vit : une réponse d'IA
reçue entre-temps doit pouvoir être retraduite."""

import re
from dataclasses import dataclass, field
from typing import Iterable

from anonymator.model import Entity
from anonymator.textnorm import normalize

# Types comparés sur leurs seuls caractères alphanumériques : « 06 12 34 56 78 »
# et « 06.12.34.56.78 » sont le même numéro.
_COMPACT_TYPES = {"PHONE", "IBAN", "BIC", "SIREN", "SIRET", "VAT", "NIR",
                  "POSTAL_CODE"}
_LEGAL_FORMS = {"sa", "sas", "sasu", "sarl", "eurl", "sci", "snc", "gaec",
                "earl", "scea", "cuma", "sca", "scop"}
_INITIAL = re.compile(r"^[a-z]\.?$")


@dataclass(eq=False)
class Entry:
    type: str
    number: int | None
    canonical: str
    variants: set[str] = field(default_factory=set)
    ambiguous: bool = False
    candidates: list["Entry"] = field(default_factory=list)

    def _add(self, value: str) -> None:
        self.variants.add(value)
        if len(value) > len(self.canonical):
            self.canonical = value


@dataclass
class RestoreResult:
    text: str
    replaced: int = 0
    tolerated: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    # (début, fin, type) de chaque vrai nom remis, dans `text`
    spans: list[tuple[int, int, str]] = field(default_factory=list)
    # formes courtes de PDF (« P1 », « T2 ») remplacées : elles peuvent
    # ressembler à un mot ordinaire (« appartement T2 »), donc à vérifier
    short: list[str] = field(default_factory=list)


def _key(etype: str, value: str) -> str:
    norm = normalize(value)
    if etype in _COMPACT_TYPES:
        return re.sub(r"[^0-9a-z]", "", norm)
    return re.sub(r"^\W+|\W+$", "", norm)


def _words(key: str) -> list[str]:
    return [w for w in re.split(r"[\s\-]+", key) if w]


def _significant_words(key: str) -> int:
    """Nombre de mots hors initiales : « C. Martin » compte pour 1."""
    return sum(1 for w in _words(key) if not _INITIAL.match(w))


class PseudonymTable:
    def __init__(self, ref):
        self.ref = ref
        self._labels = {code: ref.tag_for(code).strip("[]")
                        for code in ref.codes()}
        self._short = self._build_short_prefixes()
        self._tag_re = self._build_tag_regex()
        self.clear()

    # --- cycle de vie ---
    def clear(self) -> None:
        self._entries: list[Entry] = []
        self._by_key: dict[tuple[str, str], Entry] = {}
        self._next: dict[str, int] = {}
        self._short_emitted: dict[str, Entry] = {}
        # (type, numéro) d'une entrée fusionnée → entrée qui l'a absorbée :
        # une réponse d'IA qui emploie encore l'ancien numéro reste traduisible
        self._aliases: dict[tuple[str, int], Entry] = {}
        self.source: str | None = None

    def is_empty(self) -> bool:
        return not self._entries

    # --- lecture ---
    def entries(self) -> list[Entry]:
        """Entrées dans l'ordre du référentiel (personnes d'abord), puis par numéro."""
        rank = {code: i for i, code in enumerate(self._labels)}
        return sorted(self._entries,
                      key=lambda e: (rank.get(e.type, len(rank)), e.number or 0))

    def entry_for(self, e: Entity) -> Entry | None:
        return self._by_key.get((e.type, _key(e.type, e.value)))

    def short_prefixes(self) -> dict[str, str]:
        return dict(self._short)

    # --- construction ---
    def bind(self, entities: Iterable[Entity]) -> None:
        """Rattache chaque entité à une entrée, en créant celles qui manquent.

        Deux temps : les formes longues d'abord, pour que « Martin » trouve
        « Claire Martin » même s'il apparaît avant ; puis les numéros, dans
        l'ordre du document."""
        ents = list(entities)
        order = sorted(range(len(ents)),
                       key=lambda i: -_significant_words(_key(ents[i].type, ents[i].value)))
        for i in order:
            self._resolve(ents[i])
        for e in ents:
            entry = self.entry_for(e)
            if entry.number is None:
                n = self._next.get(e.type, 0) + 1
                self._next[e.type] = n
                entry.number = n

    def _resolve(self, e: Entity) -> Entry:
        key = _key(e.type, e.value)
        entry = self._by_key.get((e.type, key))
        if entry is None:
            candidates = self._candidates(e.type, key)
            if len(candidates) == 1:
                entry = candidates[0]
            else:
                entry = Entry(e.type, None, e.value,
                              ambiguous=len(candidates) > 1,
                              candidates=candidates)
                self._entries.append(entry)
            self._by_key[(e.type, key)] = entry
        entry._add(e.value)
        return entry

    def _candidates(self, etype: str, key: str) -> list[Entry]:
        words = _words(key)
        if not words:
            return []
        out = []
        for entry in self._entries:
            if entry.type != etype or entry.ambiguous:
                continue
            for variant in entry.variants:
                if self._is_variant(etype, words, _words(_key(etype, variant))):
                    out.append(entry)
                    break
        return out

    @staticmethod
    def _is_variant(etype: str, short: list[str], full: list[str]) -> bool:
        if etype == "PERSON":
            if len(full) < 2:
                return False
            if len(short) == 1:
                return short[0] in (full[0], full[-1])
            if len(short) == 2 and _INITIAL.match(short[0]):
                return short[1] == full[-1] and full[0].startswith(short[0][0])
            return False
        if etype == "ORG":
            core_s = [w for w in short if w not in _LEGAL_FORMS]
            core_f = [w for w in full if w not in _LEGAL_FORMS]
            if not core_s:
                return False
            return core_s == core_f or (len(core_s) < len(core_f)
                                        and core_f[:len(core_s)] == core_s)
        return False

    # --- arbitrages de l'utilisateur ---
    def merge(self, src: Entry, dst: Entry) -> None:
        """« Même personne que… » : `src` disparaît dans `dst`. Les autres
        numéros ne bougent pas (le numéro de `src` reste un trou)."""
        if src is dst:
            return
        for v in src.variants:
            dst._add(v)
        for k, entry in list(self._by_key.items()):
            if entry is src:
                self._by_key[k] = dst
        for s, entry in list(self._short_emitted.items()):
            if entry is src:
                self._short_emitted[s] = dst
        for k, entry in list(self._aliases.items()):
            if entry is src:
                self._aliases[k] = dst
        if src.number is not None:
            self._aliases[(src.type, src.number)] = dst
        self._entries.remove(src)

    def keep_apart(self, entry: Entry) -> None:
        entry.ambiguous = False
        entry.candidates = []

    # --- balises ---
    def _entry(self, e: Entity) -> Entry:
        entry = self.entry_for(e)
        if entry is None:
            self.bind([e])
            entry = self.entry_for(e)
        return entry

    def tag(self, e: Entity) -> str:
        return self.tag_of(self._entry(e))

    def tag_of(self, entry: Entry) -> str:
        """Balise d'une entrée de la table (« [PERSONNE_1] ».)"""
        return f"[{self._labels[entry.type]}_{entry.number}]"

    def short_tag(self, e: Entity) -> str:
        """Forme courte (« P3 ») pour une zone de PDF trop étroite. Elle n'est
        reconnue au retour que si elle a été réellement produite."""
        entry = self._entry(e)
        s = f"{self._short[e.type]}{entry.number}"
        self._short_emitted[s] = entry
        return s

    def _build_short_prefixes(self) -> dict[str, str]:
        out: dict[str, str] = {}
        taken: set[str] = set()
        for code, label in self._labels.items():
            letters = re.sub(r"[^A-Z]", "", normalize(label).upper())
            for n in range(1, len(letters) + 1):
                if letters[:n] not in taken:
                    out[code] = letters[:n]
                    taken.add(letters[:n])
                    break
            else:
                out[code] = letters or code
        return out

    # --- remise des vrais noms ---
    def _build_tag_regex(self) -> re.Pattern:
        by_len = sorted(self._labels.values(), key=len, reverse=True)
        alts = "|".join(re.escape(l).replace(r"\-", r"[-_ ]") for l in by_len)
        # Entre crochets : tolérant (casse, espaces). Sans crochets : seulement
        # la forme exacte en capitales avec « _ » (« PERSONNE_2 ») ; sinon
        # « la personne 1 » ou « www.org2.fr » recevraient un vrai nom.
        return re.compile(
            rf"(?i:\[\s*(?P<bl>{alts})\s*(?:[_\s\-]*(?P<bn>\d+))?\s*\])"
            rf"|(?<![\w.\-/@])(?P<ul>{alts})_(?P<un>\d+)(?![\w\-/@]|\.\w)")

    def _code_for_label(self, label: str) -> str | None:
        wanted = re.sub(r"[-_ ]", "-", label).upper()
        for code, l in self._labels.items():
            if l.upper() == wanted:
                return code
        return None

    def tag_spans(self, text: str) -> list[tuple[int, int, str | None]]:
        """(début, fin, type) de chaque balise numérotée du texte."""
        out = []
        for m in self._tag_re.finditer(text):
            if m.group("bn") or m.group("un"):
                code = self._code_for_label(m.group("bl") or m.group("ul"))
                out.append((m.start(), m.end(), code))
        return out

    def find_tags(self, text: str) -> list[str]:
        """Balises numérotées déjà présentes dans un texte (texte d'origine
        déjà pseudonymisé : à signaler avant d'analyser)."""
        return [text[a:b] for a, b, _ in self.tag_spans(text)]

    def restore(self, text: str) -> RestoreResult:
        result = RestoreResult(text)
        numbered = dict(self._aliases)
        numbered.update({(e.type, e.number): e for e in self._entries})
        shorts = sorted(self._short_emitted, key=len, reverse=True)
        pattern = self._tag_re
        if shorts:
            # casse exacte : seules les formes réellement produites
            pattern = re.compile(
                self._tag_re.pattern + r"|(?<![\w\-/@.])(?P<sh>"
                + "|".join(re.escape(s) for s in shorts) + r")(?![\w\-/@]|\.\w)")

        def resolve(m: re.Match) -> Entry | None:
            raw = m.group(0)
            if m.groupdict().get("sh"):
                entry = self._short_emitted[raw]
                result.short.append(raw)
                return entry
            label = m.group("bl") or m.group("ul")
            number = m.group("bn") or m.group("un")
            if not number:
                return None     # « [PERSONNE] » : étiquette générique, pas un pseudonyme
            code = self._code_for_label(label)
            entry = numbered.get((code, int(number)))
            if entry is None:
                result.unknown.append(raw)
            elif raw != f"[{self._labels[code]}_{number}]":
                result.tolerated.append(raw)
            return entry

        parts, pos, out_len = [], 0, 0
        for m in pattern.finditer(text):
            parts.append(text[pos:m.start()]); out_len += m.start() - pos
            entry = resolve(m)
            piece = m.group(0) if entry is None else entry.canonical
            if entry is not None:
                result.replaced += 1
                result.spans.append((out_len, out_len + len(piece), entry.type))
            parts.append(piece); out_len += len(piece)
            pos = m.end()
        parts.append(text[pos:])
        result.text = "".join(parts)
        return result


class PseudonymTagger:
    """Étiqueteur de `apply_masking` qui écrit le pseudonyme numéroté."""

    def __init__(self, table: PseudonymTable):
        self.table = table

    def tag(self, e: Entity) -> str:
        return self.table.tag(e)
