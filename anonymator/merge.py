from dataclasses import replace

from anonymator.model import Entity


def _overlaps(a: Entity, b: Entity) -> bool:
    return a.start < b.end and b.start < a.end


def _rank(e: Entity) -> tuple:
    # 1) déterministe ou règle utilisateur prioritaire  2) confiance  3) span long
    # 4) à span égal, validé plutôt que seulement plausible (« FR47404833048 »
    # : TVA validée contre IBAN invalide). Pas avant la longueur : un IBAN non
    # confirmé doit continuer de couvrir le faux téléphone lu en son milieu.
    return (e.source in ("deterministic", "rule"), e.confidence, e.length,
            e.confirmed)


def _uncovered(e: Entity, kept: list[Entity]) -> list[tuple[int, int]]:
    """Morceaux de `e` qu'aucune entité gardée ne couvre."""
    pieces = [(e.start, e.end)]
    for k in kept:
        nxt = []
        for a, b in pieces:
            if k.end <= a or b <= k.start:
                nxt.append((a, b))
                continue
            if a < k.start:
                nxt.append((a, k.start))
            if k.end < b:
                nxt.append((k.end, b))
        pieces = nxt
    return pieces


def _piece(e: Entity, a: int, b: int) -> Entity | None:
    """Sous-entité [a, b) de `e`, bornée aux caractères utiles. `value` est la
    tranche exacte quand elle correspond aux offsets ; sinon (valeur
    canonique d'une propagation) on garde la valeur entière."""
    if len(e.value) != e.length:
        return replace(e, start=a, end=b)
    sub = e.value[a - e.start:b - e.start]
    lead = len(sub) - len(sub.lstrip(" \t\r\n,;:.()-'  "))
    trail = len(sub) - len(sub.rstrip(" \t\r\n,;:.()-'  "))
    sub = sub[lead:len(sub) - trail]
    if not any(c.isalnum() for c in sub):
        return None
    return replace(e, value=sub, start=a + lead, end=b - trail)


def merge_entities(entities: list[Entity]) -> list[Entity]:
    """Élimine les chevauchements : l'entité la mieux classée garde son span.

    Une entité perdante qui dépasse de la gagnante n'est pas jetée en entier :
    ses morceaux non couverts restent masqués (« Jean Dupont-Durand » contre
    une règle sur « Dupont-Durand 06 » : « Jean » ne doit pas rester en clair)."""
    ordered = sorted(entities, key=_rank, reverse=True)
    kept: list[Entity] = []
    for e in ordered:
        overlapping = [k for k in kept if _overlaps(e, k)]
        if not overlapping:
            kept.append(e)
            continue
        for a, b in _uncovered(e, overlapping):
            piece = _piece(e, a, b)
            if piece is not None and not any(_overlaps(piece, k) for k in kept):
                kept.append(piece)
    return sorted(kept)
