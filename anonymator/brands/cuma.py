"""Point d'entrée verrouillé — marque CUMA (Cum'Anonyme)."""
import multiprocessing

from anonymator.brand import lock_brand
from anonymator.__main__ import main


def run() -> int:
    lock_brand("cuma")
    return main()


if __name__ == "__main__":
    # Avant tout : dans l'app construite (PyInstaller), multiprocessing relance
    # sys.executable — l'app elle-même — pour ses processus d'aide (le
    # resource_tracker qu'ouvre le verrou de tqdm pendant le téléchargement du
    # modèle, sur macOS et Linux). Sans cet appel, l'aide démarre une seconde
    # fenêtre d'Anonymator ; avec, elle exécute sa tâche et se termine.
    multiprocessing.freeze_support()
    raise SystemExit(run())
