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
