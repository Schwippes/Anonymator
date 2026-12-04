import os
from pathlib import Path

MODEL_NAME = "urchade/gliner_multi-v2.1"
_CACHE_SUBDIR = "models--urchade--gliner_multi-v2.1"

# Socle du modèle. Le dépôt GLiNER ne contient ni tokenizer ni configuration
# d'encodeur : `GLiNER.from_pretrained` les demande à ce dépôt-ci au premier
# chargement. Sans eux en cache, la première analyse partait sur
# huggingface.co, et échouait sur un poste hors ligne ou derrière un proxy
# filtrant. Le téléchargement des Réglages les récupère donc aussi.
BACKBONE_NAME = "microsoft/mdeberta-v3-base"
_BACKBONE_SUBDIR = "models--microsoft--mdeberta-v3-base"

# Fichiers réellement utilisés. Le dépôt publie les mêmes poids deux fois
# (pytorch_model.bin et model.safetensors) : GLiNER prend le safetensors, le
# .bin doublait le téléchargement pour rien. Du socle, seuls la configuration
# et le tokenizer servent (les poids viennent du modèle GLiNER).
MODEL_PATTERNS = ["gliner_config.json", "model.safetensors"]
BACKBONE_PATTERNS = ["config.json", "tokenizer_config.json", "spm.model",
                     "special_tokens_map.json", "added_tokens.json",
                     "tokenizer.json"]
_MODEL_REQUIRED = ("gliner_config.json", "model.safetensors")
_BACKBONE_REQUIRED = ("config.json", "spm.model")

# Taille relevée via l'API HuggingFace (2026-07-29) : model.safetensors
# 1 155 830 112 octets + gliner_config.json, plus ~4,3 Mo de tokenizer du socle.
MODEL_DOWNLOAD_SIZE_BYTES = 1_160_200_000
# Libellé unique affiché dans l'IHM, dérivé de la valeur ci-dessus.
MODEL_DOWNLOAD_SIZE = f"~{MODEL_DOWNLOAD_SIZE_BYTES / 1024 ** 3:.1f} Go".replace(".", ",")


def hub_cache_dir() -> Path:
    if hub_cache := os.environ.get("HUGGINGFACE_HUB_CACHE"):
        return Path(hub_cache)
    if hf_home := os.environ.get("HF_HOME"):
        return Path(hf_home) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def model_cache_dir() -> Path:
    return hub_cache_dir() / _CACHE_SUBDIR


def backbone_cache_dir() -> Path:
    return hub_cache_dir() / _BACKBONE_SUBDIR


def _complete_snapshot(cache: Path, required) -> Path | None:
    """Instantané contenant tous les fichiers `required`, ou None.

    Celui que désigne `refs/main` d'abord (c'est celui qu'a écrit le dernier
    téléchargement), sinon n'importe quel instantané complet. Il ne suffit pas
    que `snapshots/` existe : un téléchargement interrompu crée le dossier de
    révision vide, ou n'y pose qu'une partie des fichiers (ils arrivent en
    parallèle). L'app affichait alors « ✅ Installé » et la première analyse
    retéléchargeait le reste en silence."""
    snapshots = cache / "snapshots"
    if not snapshots.is_dir():
        return None
    candidates = []
    ref = cache / "refs" / "main"
    try:
        candidates.append(snapshots / ref.read_text(encoding="utf-8").strip())
    except OSError:
        pass
    candidates += sorted(p for p in snapshots.iterdir() if p.is_dir())
    for rev in candidates:
        if rev.is_dir() and all((rev / name).is_file() for name in required):
            return rev
    return None


def model_snapshot() -> Path | None:
    """Dossier local du modèle GLiNER complet, ou None."""
    return _complete_snapshot(model_cache_dir(), _MODEL_REQUIRED)


def backbone_available() -> bool:
    return _complete_snapshot(backbone_cache_dir(), _BACKBONE_REQUIRED) is not None


def is_model_available() -> bool:
    """Vrai seulement si tout ce que le chargement hors ligne demande est en
    cache : poids et configuration GLiNER, configuration et tokenizer du socle."""
    return model_snapshot() is not None and backbone_available()


def installed_size() -> int | None:
    """Taille en octets des fichiers utilisés, ou None si incomplet."""
    if not is_model_available():
        return None
    total = 0
    for cache, required in ((model_cache_dir(), _MODEL_REQUIRED),
                            (backbone_cache_dir(), _BACKBONE_REQUIRED)):
        snap = _complete_snapshot(cache, required)
        # stat() suit les liens symboliques vers blobs/ : on compte la taille
        # réelle du fichier, que Windows ait copié ou lié.
        total += sum(p.stat().st_size for p in snap.iterdir() if p.is_file())
    return total
