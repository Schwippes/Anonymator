"""Accès réseau de huggingface_hub : coupé partout, sauf pendant le
téléchargement demandé dans les Réglages.

Sans cela, `GLiNER.from_pretrained` interroge huggingface.co à chaque
premier chargement de session, même modèle en cache : l'application se dit
locale et sortait sur Internet à chaque analyse, échouait derrière un proxy
filtrant, et prenait au passage la dernière version publiée du modèle.

`huggingface_hub` et `transformers` relisent `constants.HF_HUB_OFFLINE` à
chaque requête (via `is_offline_mode()`), d'où la bascule par attribut. Un
verrou sérialise les deux usages : un chargement attend la fin d'un
téléchargement plutôt que de le couper."""
import contextlib
import threading

import huggingface_hub.constants as _hub_constants

_lock = threading.RLock()


def set_offline(offline: bool) -> None:
    _hub_constants.HF_HUB_OFFLINE = offline


def is_offline() -> bool:
    return bool(_hub_constants.HF_HUB_OFFLINE)


@contextlib.contextmanager
def online():
    """Réseau autorisé le temps du bloc (téléchargement du modèle)."""
    with _lock:
        before = is_offline()
        set_offline(False)
        try:
            yield
        finally:
            set_offline(before)


@contextlib.contextmanager
def offline():
    """Réseau interdit le temps du bloc (chargement du modèle)."""
    with _lock:
        before = is_offline()
        set_offline(True)
        try:
            yield
        finally:
            set_offline(before)
