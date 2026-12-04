import codecs

_CANDIDATES = ("utf-8", "cp1252")
_LAST_RESORT = "latin-1"

# Marques d'ordre d'octets reconnues, la plus longue d'abord : le BOM UTF-32 LE
# commence par celui de l'UTF-16 LE.
_BOMS = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)
# Part d'octets nuls, sur les positions paires ou impaires, au-delà de laquelle
# un fichier sans BOM est de l'UTF-16 : un texte latin en UTF-16 en a un sur deux.
_UTF16_NUL_RATIO = 0.3
_SNIFF = 4096


class UnreadableText(ValueError):
    """Le contenu n'est pas du texte : le traiter en produirait une copie intacte."""


def _utf16_without_bom(data: bytes) -> str | None:
    sample = data[:_SNIFF]
    if len(sample) < 4 or b"\x00" not in sample:
        return None
    even, odd = sample[0::2], sample[1::2]
    if odd.count(0) >= _UTF16_NUL_RATIO * len(odd) and even.count(0) == 0:
        return "utf-16-le"
    if even.count(0) >= _UTF16_NUL_RATIO * len(even) and odd.count(0) == 0:
        return "utf-16-be"
    return None


def detect_encoding(data: bytes) -> str:
    """Encodage sous lequel `data` se décode *réellement*.

    L'UTF-16 passe en premier. Il se décode sans erreur en cp1252 (un octet nul
    entre chaque lettre) : lu ainsi, aucune règle ni le modèle n'y trouvaient
    rien, et le fichier ressortait intact sous un nom « _ano_ », avec « 0
    détection » à l'écran. C'est le format de l'export Excel « Texte Unicode ».

    cp1252 laisse cinq octets non définis (0x81, 0x8D, 0x8F, 0x90, 0x9D) : le
    renvoyer sans vérifier ne repoussait le problème que d'une ligne, et
    l'UnicodeDecodeError remontait jusqu'au dialogue « Erreur inattendue »
    quand l'appelant décodait. latin-1 accepte tout octet : il ferme la porte,
    au prix de quelques caractères fantaisistes sur un fichier vraiment exotique
    — un fichier lisible reste toujours préférable à un plantage.
    """
    for bom, enc in _BOMS:
        if data.startswith(bom):
            return enc
    utf16 = _utf16_without_bom(data)
    if utf16:
        return utf16
    for enc in _CANDIDATES:
        try:
            data.decode(enc)
        except UnicodeDecodeError:
            continue
        return enc
    return _LAST_RESORT


def decode_text(data: bytes) -> tuple[str, str]:
    """(texte, encodage). Refuse un contenu qui garde des octets nuls une fois
    décodé : c'est un binaire ou un encodage non reconnu, et l'analyser ne
    trouverait rien — le fichier serait recopié en clair."""
    enc = detect_encoding(data)
    text = data.decode(enc)
    if "\x00" in text:
        raise UnreadableText(
            "Le fichier contient des octets nuls : ce n'est pas un texte lisible "
            "(binaire, ou encodage non reconnu). Il n'a pas été traité.")
    return text, enc
