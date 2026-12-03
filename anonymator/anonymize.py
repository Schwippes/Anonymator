from anonymator.model import Entity
from anonymator.merge import merge_entities
from anonymator.referential import Referential


class TypeTagger:
    """Étiqueteur par défaut : l'étiquette du type (« [PERSONNE] »)."""

    def __init__(self, ref: Referential):
        self.ref = ref

    def tag(self, e: Entity) -> str:
        return self.ref.tag_entity(e)


def apply_masking(text: str, entities: list[Entity],
                  ref: Referential, tagger=None) -> str:
    """Remplace chaque span retenu par l'étiquette que donne `tagger`.

    Sans `tagger`, l'étiquette du type (comportement historique). Avec un
    `PseudonymTagger`, le pseudonyme numéroté (« [PERSONNE_1] »).

    Les entités sont d'abord passées dans merge_entities pour éliminer
    tout chevauchement (idempotent sur une liste déjà fusionnée), puis
    remplacées de la fin vers le début pour préserver les offsets.
    """
    tagger = tagger or TypeTagger(ref)
    ents = sorted(merge_entities(entities), key=lambda e: e.start)
    # Étiquettes calculées dans l'ordre du texte : un pseudonyme nouveau prend
    # son numéro à sa première apparition, pas à la dernière.
    tags = [tagger.tag(e) for e in ents]
    for e, tag in reversed(list(zip(ents, tags))):
        text = text[:e.start] + tag + text[e.end:]
    return text
