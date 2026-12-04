"""Message affichable pour une erreur remontée d'un worker."""
import zipfile

ENDOMMAGE = ("Fichier illisible ou endommagé : ce n'est pas un document Office "
             "valide (fichier tronqué, ou d'un autre format renommé). "
             "Il n'a pas été traité.")


def worker_error_message(exc: Exception) -> str:
    """Un document Office est une archive zip : une archive cassée faisait
    afficher « File is not a zip file », en anglais et sans explication."""
    if isinstance(exc, zipfile.BadZipFile):
        return ENDOMMAGE
    return str(exc)
