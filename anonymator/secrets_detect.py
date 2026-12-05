import re
from anonymator.model import Entity

# Jeton « secret » : suite sans espace ; on retire une ponctuation de fin (.!:).
_TOKEN = r"[^\s,;)\]]+(?<![.!:])"

# (?<!\w) empêche de matcher "passe"/"pass" À L'INTÉRIEUR d'un mot (impasse, bypass).
_PWD_KEYS = r"(?<!\w)(?:mots? de passe|mdp|password)"
_LOGIN_KEYS = (r"(?<!\w)(?:login|identifiant|utilisateur|username|"
               r"acc[eè]s au compte|connect[ée]\w*(?:\s+\w+){0,3}\s+avec)")
# séparateurs entre le mot-clé et la valeur : : — - ( espace, "provisoire/temporaire"
_SEP = r"(?:\s+(?:provisoire|temporaire))?\s*(?:[:\-—(]\s*|\s+)"

_PWD_RE = re.compile(_PWD_KEYS + _SEP + r"(" + _TOKEN + r")", re.IGNORECASE)
_LOGIN_RE = re.compile(_LOGIN_KEYS + _SEP + r"(" + _TOKEN + r")", re.IGNORECASE)


def _matches(regex, text, etype):
    out = []
    for m in regex.finditer(text):
        value = m.group(1)
        if value.isalpha():            # mot ordinaire (pas de chiffre/point/symbole) → pas un identifiant
            continue
        # Ponctuation seule : « L'utilisateur / chef de plaine » donnait
        # l'identifiant « / ». Un identifiant a au moins une lettre ou un chiffre.
        if not any(c.isalnum() for c in value):
            continue
        out.append(Entity(etype, value, m.start(1), m.end(1), "secret", 1.0))
    return out


_WORD_RE = re.compile(r"\S+")

# Noms de signets que Word fabrique lui-même (sommaire, renvois, surlignage) :
# « _Toc195523712 » a majuscule, minuscules et chiffres, mais ne dit rien de
# personne. Le masquer cassait en plus les liens du sommaire du document.
_WORD_BOOKMARK_RE = re.compile(r"_(?:Toc|Ref|Hlk|GoBack|Hlt)\d*")

# Nom de fichier : un mot de passe ne finit pas par « .txt ». Les noms d'export
# (« Adh_PADE_26062.txt ») réunissent pourtant les trois signatures d'un secret.
_FILE_EXTENSIONS = (
    "txt csv tsv json xml html htm pdf doc docx docm dot dotx odt rtf xls xlsx "
    "xlsm xlsb ods ppt pptx odp png jpg jpeg gif bmp tif tiff svg webp zip rar "
    "7z gz tar log ini cfg conf yaml yml sql bak dat dbf mdb accdb eml msg vcf "
    "ics mp3 mp4 wav avi mov exe msi dll bat cmd ps1 sh py js css md").split()
_FILENAME_RE = re.compile(r"[^\\/:*?\"<>|]+\.(?:" + "|".join(_FILE_EXTENSIONS)
                          + r")", re.IGNORECASE)


def _is_known_identifier(token: str) -> bool:
    t = token.strip("\"'«»“”‘’")
    return bool(_WORD_BOOKMARK_RE.fullmatch(t) or _FILENAME_RE.fullmatch(t))


def _looks_like_secret(token: str) -> bool:
    t = token.strip(".,;:()[]")
    if len(t) < 8:
        return False
    if _is_known_identifier(t):
        return False
    if t.isdigit() or t.isalpha():          # pur numérique ou pur alpha → pas un secret
        return False
    has_lower = any(c.islower() for c in t)
    has_upper = any(c.isupper() for c in t)
    has_digit = any(c.isdigit() for c in t)
    # vraie signature de secret : minuscule ET majuscule ET chiffre présents
    # simultanément. Les conventions de nommage (FACT.01/01/2023, A0000015…),
    # en majuscules + chiffres sans minuscule, ne déclenchent plus l'entropie.
    return has_lower and has_upper and has_digit


def _entropy_secrets(text: str, already: list[Entity]) -> list[Entity]:
    taken = {(e.start, e.end) for e in already}
    out = []
    for m in _WORD_RE.finditer(text):
        raw = m.group(0)
        t = raw.strip(".,;:()[]")
        if not t or not _looks_like_secret(t):
            continue
        start = m.start() + raw.find(t)
        end = start + len(t)
        if (start, end) in taken:
            continue
        out.append(Entity("PASSWORD", t, start, end, "secret", 0.7))
    return out


def detect_secrets(text: str) -> list[Entity]:
    contextual = _matches(_PWD_RE, text, "PASSWORD") + _matches(_LOGIN_RE, text, "LOGIN")
    return contextual + _entropy_secrets(text, contextual)
