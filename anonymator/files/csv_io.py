import csv
import io
from dataclasses import dataclass
from pathlib import Path

from anonymator.files.encoding import decode_text

_PRIMARY = [";", "|", "\t"]
_FALLBACK = [","]


@dataclass
class CsvDocument:
    rows: list[list[str]]
    delimiter: str
    encoding: str
    has_header: bool
    line_terminator: str


def _field_counts(sample: str, delimiter: str) -> list[int]:
    """Nombre de champs par ligne non vide, tel que le lira `csv.reader`.

    On délègue le découpage au parseur qui lira le fichier pour de bon, au lieu
    de compter les séparateurs dans la ligne brute : un champ entre guillemets
    a le droit de contenir le séparateur (« "Dupont, Jean" » dans un CSV à
    virgules), et le compter faisait échouer le test de consistance, d'où un
    repli sur « ; » et un fichier relu — puis réécrit — en une seule colonne.
    """
    try:
        rows = csv.reader(io.StringIO(sample, newline=""), delimiter=delimiter)
        return [len(row) for row in rows if row]
    except csv.Error:
        return []


def _consistent(counts: list[int]) -> int:
    """Nombre de champs si toutes les lignes s'accordent, 0 sinon."""
    if not counts or len(set(counts)) != 1:
        return 0
    return counts[0]


def _majority(counts: list[int]) -> tuple[int, int]:
    """(lignes d'accord, champs) de la découpe la plus fréquente.

    Dernier recours quand aucun candidat n'est parfaitement consistant : un
    échantillon tronqué au milieu d'un champ entre guillemets laisse un
    guillemet ouvert, et la ou les lignes suivantes fusionnent. Mieux vaut le
    séparateur sur lequel le gros du fichier s'accorde que le défaut « ; »,
    qui rend le fichier en une colonne."""
    if not counts:
        return (0, 0)
    fields = max(set(counts), key=counts.count)
    return (counts.count(fields), fields)


def sniff_delimiter(sample: str) -> str:
    """Choisit le séparateur qui découpe l'échantillon en lignes régulières.
    Priorité aux séparateurs structurels (;, |, tab) ; la virgule (souvent une
    virgule décimale en français) n'est retenue que si aucun structurel ne convient.
    Défaut ";"."""
    # Un échantillon tronqué (text[:4096]) coupe la dernière ligne en plein milieu :
    # son décompte de champs fausse le test de consistance. On l'écarte.
    if "\n" in sample and not sample.endswith("\n"):
        sample = sample[:sample.rfind("\n")]
    if not sample.strip():
        return ";"

    counts = {d: _field_counts(sample, d) for d in _PRIMARY + _FALLBACK}

    def best_consistent(candidates):
        best_delim, best_fields = None, 1
        for delim in candidates:
            fields = _consistent(counts[delim])
            if fields > best_fields:
                best_delim, best_fields = delim, fields
        return best_delim

    def best_majority(candidates):
        best_delim, best_score = None, (0, 1)
        for delim in candidates:
            score = _majority(counts[delim])
            if score[1] > 1 and score > best_score:
                best_delim, best_score = delim, score
        return best_delim

    return (best_consistent(_PRIMARY) or best_consistent(_FALLBACK)
            or best_majority(_PRIMARY) or best_majority(_FALLBACK) or ";")


def looks_tabular(sample: str, min_fields: int = 3) -> bool:
    """Vrai si le texte est un tableau délimité (FEC, export comptable…) et non
    de la prose.

    Critère volontairement strict : un séparateur structurel (;, |, tab) qui
    découpe TOUTES les lignes de l'échantillon en un même nombre de champs, au
    moins `min_fields`, sur au moins deux lignes. Une lettre ou un compte rendu
    ne tient pas ce rythme, même semé de points-virgules."""
    if "\n" in sample and not sample.endswith("\n"):
        sample = sample[:sample.rfind("\n")]
    for delim in _PRIMARY:
        counts = _field_counts(sample, delim)
        if len(counts) >= 2 and _consistent(counts) >= min_fields:
            return True
    return False


def read_csv(path: Path) -> CsvDocument:
    text, encoding = decode_text(path.read_bytes())
    line_terminator = "\r\n" if "\r\n" in text else "\n"
    sample = text[:4096]
    delimiter = sniff_delimiter(sample)
    try:
        has_header = csv.Sniffer().has_header(sample)
    except csv.Error:
        has_header = False
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = [row for row in reader]
    return CsvDocument(rows, delimiter, encoding, has_header, line_terminator)


def write_csv(doc: CsvDocument, path: Path) -> None:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=doc.delimiter,
                        lineterminator=doc.line_terminator,
                        quoting=csv.QUOTE_MINIMAL)
    writer.writerows(doc.rows)
    path.write_bytes(buffer.getvalue().encode(doc.encoding))
