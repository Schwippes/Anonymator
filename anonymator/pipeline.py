import re

from anonymator.model import Entity
from anonymator.deterministic import detect_deterministic
from anonymator.secrets_detect import detect_secrets
from anonymator.merge import merge_entities
from anonymator.ner import NerDetector
from anonymator.ner_filter import drop_spurious
from anonymator.referential import Referential
from anonymator.user_rules import detect_forced, apply_allow


def detect_column(value: str, etype: str, ref: Referential,
                  force: bool = False) -> list[Entity]:
    """Détection d'une cellule appartenant à une colonne typée.

    Le type vient de la colonne (en-tête ou contenu homogène), pas du contenu
    de la cellule : la cellule entière est l'entité. C'est ce qui garantit un
    traitement identique sur toute la colonne, là où le NER, appelé sur une
    valeur isolée et sans contexte, reconnaît « Nantes » mais pas
    « La Rochelle ». Les règles utilisateur « conserver » restent prioritaires,
    sauf sur une colonne forcée à la main.

    `force=True` court-circuite le garde `is_active` : c'est le chemin d'un
    forçage manuel de colonne, décision explicite de l'utilisateur devant son
    fichier, qui doit primer sur le défaut du référentiel (ex. masquer une
    colonne de codes postaux, type inactif par défaut). La détection
    automatique, elle, appelle sans `force` et respecte l'état du référentiel.
    """
    if not force and not ref.is_active(etype):
        return []
    stripped = value.strip()
    if not stripped:
        return []
    start = len(value) - len(value.lstrip())
    entity = Entity(etype, stripped, start, start + len(stripped), "column", 1.0)
    if force:
        # Forçage manuel : l'utilisateur a décidé devant son fichier de masquer
        # cette colonne ; une règle « Ne jamais masquer » à joker large ne doit
        # pas en sortir des cellules en clair dans son dos.
        return [entity]
    return apply_allow([entity], ref.user_rules)


def detect_rules_only(text: str, ref: Referential) -> list[Entity]:
    """Détection sans modèle : règles déterministes, secrets, règles utilisateur.

    Sert aux colonnes que la classification met hors périmètre. Le motif de
    cette mise à l'écart — une poignée de modalités répétées, des valeurs
    purement numériques — vise les faux positifs du modèle sur une cellule
    isolée, pas les motifs sûrs : une adresse e-mail reste une adresse e-mail
    dans une colonne « médecin » à cinq praticiens. Ne pas y détecter du tout
    faisait sortir la colonne entière en clair avec, à l'écran, « aucune
    détection »."""
    from anonymator.ner import NullNer
    return detect(text, NullNer(), ref)


# Un nom de famille d'au moins deux lettres, commençant par une capitale
# (« Martin », « Le Goff » n'est repris que par son dernier mot « Goff »).
_SURNAME = re.compile(r"^[A-ZÀ-Ý][\w'’-]*[^\W\d_]$")


def _surname_echoes(text: str, persons: list[Entity]) -> list[Entity]:
    """Occurrences isolées du nom de famille d'une personne déjà repérée.

    Le modèle rate souvent un nom employé seul : en début de phrase, sans
    prénom ni civilité (« Martin signera le bail. »), ou derrière « M. ».
    Quand « Claire Martin » est reconnue ailleurs dans le même texte, ce
    « Martin » désigne une personne du document : il est masqué comme elle.
    Seuls le nom tel qu'il est écrit (casse comprise) et sa forme en
    capitales sont cherchés, en mot entier : « martin-pêcheur » ou le mot
    ordinaire « petit » ne sont pas touchés. Le prénom seul n'est pas repris :
    « Claire » ou « Rose » sont aussi des mots courants.

    Le rattachement à la bonne personne se fait ensuite dans la table des
    pseudonymes : un seul candidat, même numéro ; deux (« Claire Martin » et
    « Julie Martin »), un numéro à part marqué « à vérifier »."""
    surnames: dict[str, Entity] = {}
    for p in persons:
        words = p.value.split()
        if len(words) < 2 or not _SURNAME.match(words[-1]):
            continue
        surnames.setdefault(words[-1], p)
    out: list[Entity] = []
    for name, p in surnames.items():
        forms = {name, name.upper()}
        alts = "|".join(re.escape(f) for f in sorted(forms, key=len, reverse=True))
        for m in re.finditer(rf"(?<![\w'’-])(?:{alts})(?![\w-])", text):
            out.append(Entity("PERSON", m.group(0), m.start(), m.end(),
                              "propagated", p.confidence))
    return out


def detect(text: str, ner: NerDetector, ref: Referential) -> list[Entity]:
    rules = ref.user_rules
    deterministic = [e for e in detect_deterministic(text) if ref.is_active(e.type)]
    secrets = [e for e in detect_secrets(text) if ref.is_active(e.type)]
    labels = ref.active_ner_labels()
    ner_entities = ner.detect(text, labels) if labels else []
    ner_entities = [e for e in ner_entities if ref.is_active(e.type)]
    # Pronoms, fonctions (« Il », « Rédacteur », « le chef de plaine ») et
    # titres de structure (« Table des matières ») : cf. ner_filter.
    ner_entities = drop_spurious(ner_entities)
    # Après la règle « Ne jamais masquer » : une personne que l'utilisateur
    # garde en clair ne doit pas faire masquer son nom ailleurs.
    persons = [e for e in apply_allow(ner_entities, rules) if e.type == "PERSON"]
    echoes = _surname_echoes(text, persons)
    forced = detect_forced(text, rules)
    # « Ne jamais masquer » s'applique AVANT la fusion : appliquée après, elle
    # retirait une entité gagnante avec tout ce que la fusion lui avait fait
    # absorber (« CUMA de la Vallée chez Jean Dupont » gardé en entier, « Jean
    # Dupont » détecté à part perdu). Puis une seconde fois sur le résultat,
    # pour les morceaux qu'une fusion découpe (cf. merge._piece).
    candidates = apply_allow(deterministic + secrets + ner_entities + echoes
                             + forced,
                             rules)
    return apply_allow(merge_entities(candidates), rules)
