import os
import re
from datetime import datetime
from pathlib import Path

def anonymized_path(source: Path, output_dir: Path, when: datetime) -> Path:
    stamp = when.strftime("%Y%m%d%H%M%S")
    return output_dir / f"{source.stem}_ano_{stamp}{source.suffix}"


class OutputDirMissing(OSError):
    """Dossier de sortie choisi dans Réglages introuvable (clé USB retirée,
    lecteur réseau déconnecté, dossier supprimé)."""


def resolve_output_dir(configured: str | None, source: Path) -> Path:
    """Dossier où écrire le fichier anonymisé de `source`.

    Rien de configuré : à côté du fichier d'origine. Configuré mais absent :
    erreur explicite, plutôt qu'un repli silencieux à côté de l'original
    (l'utilisateur a choisi ce dossier pour une raison) ou que l'« Erreur
    inattendue » qu'affichait l'application."""
    if not configured:
        return Path(source).parent
    out = Path(configured)
    if not out.is_dir():
        raise OutputDirMissing(
            f"Le dossier de sortie choisi dans Réglages est introuvable :\n{out}\n\n"
            "Rebranchez le disque ou choisissez un autre dossier dans Réglages.")
    return out


# Caractères interdits dans un nom de fichier Windows : retirés des étiquettes
# posées dans le nom (les crochets de [PERSONNE_1] sont autorisés).
_FORBIDDEN = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
# Séparateurs qu'un nom de fichier met à la place des espaces.
_SEP = r"[\s_.\-]+"
_LOCATION = "nom du fichier"


def _value_pattern(value: str) -> re.Pattern | None:
    """Motif d'une valeur du contenu, cherchée dans un nom de fichier : casse
    ignorée, espaces du contenu acceptés comme « _ », « - » ou « . ». La valeur
    ne prend pas au milieu d'un mot (« Lucas » reste dans « Lucasfilm ») ; un
    nombre, lui, peut être collé à des lettres, comme le SIREN en tête d'un nom
    de FEC (« 997465075FEC20251231 »)."""
    parts = [re.escape(p) for p in value.split()]
    if not parts or len("".join(parts)) < 2:
        return None
    before = r"(?<!\d)" if value.strip()[0].isdigit() else r"(?<![^\W_])"
    after = r"(?!\d)" if value.strip()[-1].isdigit() else r"(?![^\W_])"
    return re.compile(before + _SEP.join(parts) + after, re.IGNORECASE)


def anonymize_stem(stem: str, replacements: list[tuple[str, str]], ref,
                   report=None) -> str:
    """Nom de fichier (sans extension) masqué comme le contenu.

    `replacements` : couples (valeur, étiquette) écrits dans le contenu ; chaque
    valeur trouvée dans le nom y prend la même étiquette (ou le même pseudonyme).
    Le nom passe en plus par les règles sûres (IBAN, SIREN, e-mail…) et les
    règles « Toujours masquer », sans le modèle : sur un nom de fichier, sans
    phrase autour, il ne ferait que des faux positifs. Ce qui n'est trouvé que
    dans le nom est ajouté à `report`."""
    spans: list[tuple[int, int, str]] = []
    for value, tag in sorted(replacements, key=lambda vt: -len(vt[0])):
        pat = _value_pattern(value)
        if pat is None or not tag:
            continue
        spans += [(m.start(), m.end(), tag) for m in pat.finditer(stem)]
    from anonymator.pipeline import detect_rules_only
    # « _ » vaut une espace pour les règles ; même longueur, mêmes positions.
    for e in detect_rules_only(stem.replace("_", " "), ref):
        if not e.confirmed:
            continue
        tag = ref.tag_entity(e)
        spans.append((e.start, e.end, tag))
        if report is not None:
            report.add(e.type, e.value, tag, _LOCATION)
    # Plus longue d'abord, puis sans chevauchement.
    kept: list[tuple[int, int, str]] = []
    for s, e, tag in sorted(spans, key=lambda x: (-(x[1] - x[0]), x[0])):
        if all(e <= ks or s >= ke for ks, ke, _ in kept):
            kept.append((s, e, tag))
    out = stem
    for s, e, tag in sorted(kept, reverse=True):
        out = out[:s] + _FORBIDDEN.sub("", tag) + out[e:]
    return out


def report_replacements(report) -> list[tuple[str, str]]:
    """Couples (valeur, étiquette) masqués dans le contenu, lus dans le rapport.
    Les lignes sans étiquette (métadonnées purgées, images retirées) ne sont pas
    des valeurs remplacées dans le texte. Un nom de personne en deux mots est
    aussi cherché à l'envers : « Damien LACROIX » dans le contenu,
    « LACROIX_Damien » dans le nom du fichier. Un SIRET masqué l'est aussi par
    son SIREN, ses neuf premiers chiffres, qui nomment souvent les fichiers
    comptables (FEC « 997465075FEC20251231 ») : il prend l'étiquette du SIRET."""
    out = []
    for r in report.to_rows():
        if not r["tag"]:
            continue
        out.append((r["original"], r["tag"]))
        words = r["original"].split()
        if r["type"] == "PERSON" and len(words) == 2:
            out.append((f"{words[1]} {words[0]}", r["tag"]))
        digits = re.sub(r"\D", "", r["original"])
        if r["type"] == "SIRET" and len(digits) == 14:
            out.append((digits[:9], r["tag"]))
    return out


def rename_output(out: Path, source: Path, report, ref) -> Path:
    """Renomme le fichier écrit `out` (nommé d'après `source`) pour masquer
    dans son nom ce que le contenu masque. Rend le chemin final ; ne touche à
    rien si le nom ne contient rien à masquer."""
    stem = Path(source).stem
    if not out.name.startswith(stem):
        return out
    new_stem = anonymize_stem(stem, report_replacements(report), ref, report)
    if new_stem == stem:
        return out
    rest = out.name[len(stem):-len(out.suffix)] if out.suffix else out.name[len(stem):]
    target = out.with_name(f"{new_stem}{rest}{out.suffix}")
    n = 2
    while target.exists():      # deux fichiers d'origine masqués en un même nom
        target = out.with_name(f"{new_stem}{rest}_{n}{out.suffix}")
        n += 1
    os.replace(out, target)
    return target
