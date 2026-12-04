import pytest
import os
from pathlib import Path
from unittest.mock import patch
from anonymator.core.model_status import is_model_available, MODEL_NAME, model_cache_dir

def test_model_name_is_gliner_multi():
    assert MODEL_NAME == "urchade/gliner_multi-v2.1"

def test_cache_dir_is_in_home(monkeypatch):
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)
    monkeypatch.delenv("HF_HOME", raising=False)
    d = model_cache_dir()
    assert d.parts[-1] == "models--urchade--gliner_multi-v2.1"
    assert str(Path.home()) in str(d)

def test_cache_dir_uses_huggingface_hub_cache(monkeypatch, tmp_path):
    monkeypatch.setenv("HUGGINGFACE_HUB_CACHE", str(tmp_path))
    monkeypatch.delenv("HF_HOME", raising=False)
    d = model_cache_dir()
    assert str(d).startswith(str(tmp_path))

def test_cache_dir_uses_hf_home(monkeypatch, tmp_path):
    monkeypatch.delenv("HUGGINGFACE_HUB_CACHE", raising=False)
    monkeypatch.setenv("HF_HOME", str(tmp_path))
    d = model_cache_dir()
    assert str(d).startswith(str(tmp_path / "hub"))

def _snap(hub, repo, files, rev="abc123", ref=True):
    """Instantané factice d'un dépôt dans le cache HuggingFace `hub`."""
    cache = hub / f"models--{repo.replace('/', '--')}"
    snap = cache / "snapshots" / rev; snap.mkdir(parents=True)
    if ref:
        (cache / "refs").mkdir(exist_ok=True); (cache / "refs" / "main").write_text(rev)
    for name in files:
        (snap / name).write_bytes(b"x" * 10)
    return cache


MODEL_OK = ("gliner_config.json", "model.safetensors")
BACKBONE_OK = ("config.json", "spm.model", "tokenizer_config.json")


@pytest.fixture
def hub(tmp_path, monkeypatch):
    monkeypatch.setenv("HUGGINGFACE_HUB_CACHE", str(tmp_path))
    return tmp_path


def test_available_when_model_and_backbone_complete(hub):
    _snap(hub, MODEL_NAME, MODEL_OK)
    _snap(hub, "microsoft/mdeberta-v3-base", BACKBONE_OK)
    assert is_model_available() is True


def test_unavailable_without_backbone_tokenizer(hub):
    """Le dépôt GLiNER n'a pas de tokenizer : sans celui du socle en cache,
    la première analyse partait le chercher sur huggingface.co."""
    _snap(hub, MODEL_NAME, MODEL_OK)
    assert is_model_available() is False


def test_unavailable_when_dir_absent(hub):
    assert is_model_available() is False


def test_unavailable_when_snapshot_revision_is_empty(hub):
    """Téléchargement interrompu : `snapshots/<rev>/` existe mais vide."""
    cache = _snap(hub, MODEL_NAME, ())
    _snap(hub, "microsoft/mdeberta-v3-base", BACKBONE_OK)
    (cache / "blobs").mkdir()
    (cache / "blobs" / "14208dbc.incomplete").write_bytes(b"x" * 1024)
    assert is_model_available() is False


def test_unavailable_with_only_one_weight_file(hub):
    """Fichiers téléchargés en parallèle : le .bin arrivé seul ne suffit pas
    (« Installé » s'affichait, puis la 1re analyse retéléchargeait 1,1 Go)."""
    _snap(hub, MODEL_NAME, ("gliner_config.json", "pytorch_model.bin"))
    _snap(hub, "microsoft/mdeberta-v3-base", BACKBONE_OK)
    assert is_model_available() is False


def test_unavailable_without_gliner_config(hub):
    _snap(hub, MODEL_NAME, ("model.safetensors",))
    _snap(hub, "microsoft/mdeberta-v3-base", BACKBONE_OK)
    assert is_model_available() is False


def test_snapshot_follows_refs_main(hub):
    from anonymator.core.model_status import model_snapshot
    _snap(hub, MODEL_NAME, MODEL_OK, rev="aaa", ref=False)
    _snap(hub, MODEL_NAME, MODEL_OK, rev="zzz")
    assert model_snapshot().name == "zzz"


def test_installed_size_none_when_absent(hub):
    from anonymator.core.model_status import installed_size
    assert installed_size() is None


def test_installed_size_sums_used_files(hub):
    from anonymator.core.model_status import installed_size
    _snap(hub, MODEL_NAME, MODEL_OK)
    _snap(hub, "microsoft/mdeberta-v3-base", BACKBONE_OK)
    assert installed_size() == 50


def test_announced_download_size_only_counts_used_files():
    """Seul model.safetensors sert : le .bin doublait le téléchargement."""
    from anonymator.core.model_status import (MODEL_DOWNLOAD_SIZE,
                                              MODEL_DOWNLOAD_SIZE_BYTES)
    assert 1_155_830_112 < MODEL_DOWNLOAD_SIZE_BYTES < 1_200_000_000
    assert MODEL_DOWNLOAD_SIZE == "~1,1 Go"
