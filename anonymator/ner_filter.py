"""Filtre des détections du modèle qui ne désignent personne.

Le modèle (GLiNER) prend régulièrement pour une personne ce qui n'en est que
la place dans la phrase : un pronom (« Il »), une fonction (« Rédacteur »,
« Utilisateur », « adhérent »), un poste décrit en toutes lettres (« le chef
de plaine »). Dans une spécification ou un compte rendu, ces mots reviennent à
chaque paragraphe : la revue se noyait sous des cases à décocher, et la sortie
devenait illisible (« [PERSONNE] choisit les parcelles »). De même pour les
titres de structure du document (« Table des matières ») lus comme une
organisation.

Le filtre est volontairement étroit : il ne retire une détection que si
**chacun** de ses mots est un mot outil, un pronom ou une fonction connue,
ou s'il s'agit d'une fonction suivie de son complément en minuscules (« chef
de plaine », « responsable d'atelier »). Dès qu'un mot inconnu de ces listes
y figure (« Le chef Martin », « Rédacteur : Jean Dupont »), la détection reste
entière : on préfère une case de trop à un nom en clair.
"""
import re

from anonymator.model import Entity
from anonymator.textnorm import normalize

# Mots outils qui peuvent précéder ou relier une fonction. Normalisés
# (minuscules, sans accent) : cf. textnorm.normalize.
_DETERMINERS = {"le", "la", "les", "l", "un", "une", "des", "du", "de", "d",
                "au", "aux", "ce", "cet", "cette", "ces", "son", "sa", "ses",
                "leur", "leurs", "notre", "nos", "votre", "vos", "mon", "ma",
                "mes", "chaque", "tout", "toute", "tous", "toutes", "et", "ou"}

_PREPOSITIONS = {"de", "du", "des", "d", "a", "au", "aux", "en", "pour", "la",
                 "le", "les", "l"}

_PRONOUNS = {"il", "elle", "ils", "elles", "on", "lui", "eux", "je", "tu",
             "nous", "vous", "moi", "toi", "celui", "celle", "ceux", "celles",
             "celui-ci", "celle-ci", "ceux-ci", "celles-ci", "quelqu'un",
             "personne", "chacun", "chacune", "qui"}

# Fonctions, rôles et désignations génériques de personnes. Formes au masculin,
# au féminin et au pluriel : le filtre compare des mots entiers normalisés.
_ROLES_BASE = (
    "utilisateur utilisatrice usager adherent adherente membre associe associee "
    "client cliente fournisseur prestataire partenaire beneficiaire "
    "redacteur redactrice auteur autrice relecteur relectrice valideur "
    "approbateur approbatrice demandeur demandeuse destinataire expediteur "
    "expeditrice emetteur emettrice signataire interlocuteur interlocutrice "
    "contact referent referente correspondant correspondante "
    "chef cheffe responsable gestionnaire administrateur administratrice "
    "admin operateur operatrice technicien technicienne mecanicien "
    "mecanicienne chauffeur chauffeuse conducteur conductrice "
    "salarie salariee employe employee agent agente collaborateur "
    "collaboratrice stagiaire apprenti apprentie interimaire saisonnier "
    "saisonniere benevole manager directeur directrice president presidente "
    "vice-president vice-presidente tresorier tresoriere secretaire "
    "comptable assistant assistante conseiller conseillere animateur "
    "animatrice coordinateur coordinatrice superviseur superviseuse "
    "exploitant exploitante agriculteur agricultrice eleveur eleveuse "
    "producteur productrice entrepreneur cooperateur cooperatrice "
    "proprietaire locataire bailleur fermier fermiere vendeur vendeuse "
    "acheteur acheteuse commercial commerciale consultant consultante "
    "formateur formatrice developpeur developpeuse testeur testeuse "
    "pilote patron patronne gerant gerante dirigeant dirigeante "
    "monsieur madame mademoiselle messieurs mesdames "
    "personne individu interesse interessee titulaire tiers"
)


def _with_plurals(words: str) -> set[str]:
    out: set[str] = set()
    for w in words.split():
        out.add(w)
        out.add(w + "s")
        if w.endswith("eau"):
            out.add(w + "x")
    return out


_ROLES = _with_plurals(_ROLES_BASE)

# Titres de structure d'un document, lus à tort comme une organisation ou une
# personne quand ils sont seuls sur leur ligne.
_STRUCTURE = {normalize(t) for t in (
    "table des matières", "sommaire", "annexe", "annexes", "introduction",
    "conclusion", "glossaire", "préambule", "généralités", "objet",
    "contexte", "historique", "historique des versions", "index",
    "bibliographie", "remerciements", "résumé", "table des figures",
    "table des illustrations", "liste des figures", "liste des tableaux",
)}

_WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.UNICODE)


def _words(value: str) -> list[str]:
    """Mots normalisés ; « l'utilisateur » donne « l », « utilisateur »."""
    return [normalize(w) for w in _WORD_RE.findall(value)]


def _is_generic_person(value: str) -> bool:
    raw = _WORD_RE.findall(value)
    words = [normalize(w) for w in raw]
    if not words:
        return False
    vocab = _DETERMINERS | _PRONOUNS | _ROLES
    if all(w in vocab for w in words):
        return True
    # Fonction suivie de son complément : « chef de plaine », « le
    # responsable d'atelier ». Le complément doit être en minuscules et
    # introduit par une préposition ; « Chef Martin » (sans préposition) ou
    # « responsable de Dupont » (majuscule) restent détectés.
    i = 0
    while i < len(words) and words[i] in _DETERMINERS:
        i += 1
    if i >= len(words) or words[i] not in _ROLES:
        return False
    rest_raw, rest = raw[i + 1:], words[i + 1:]
    if not rest or rest[0] not in _PREPOSITIONS:
        return False
    return all(w.islower() for w in rest_raw)


def is_spurious(e: Entity) -> bool:
    """Vrai si la détection du modèle `e` ne désigne ni une personne ni une
    organisation réelle. Ne s'applique qu'aux détections du modèle."""
    if e.source != "ner":
        return False
    norm = normalize(e.value)
    if norm in _STRUCTURE:
        return True
    if e.type == "PERSON":
        return _is_generic_person(e.value)
    if e.type == "ORG":
        words = _words(e.value)
        return bool(words) and all(
            w in _DETERMINERS | _PRONOUNS | _ROLES for w in words)
    return False


def drop_spurious(entities: list[Entity]) -> list[Entity]:
    return [e for e in entities if not is_spurious(e)]
