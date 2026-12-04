# tests/test_model_download.py
import sys
from anonymator.core import model_download


def test_progress_tracker_accumulates():
    seen = []
    t = model_download.ProgressTracker(total=300, emit=lambda r, tot: seen.append((r, tot)))
    t.add(100)
    t.add(50)
    assert seen == [(100, 300), (150, 300)]


def test_download_model_aggregates_progress_across_files(monkeypatch):
    # snapshot_download factice : instancie le tqdm_class et simule deux fichiers
    def fake_snapshot(model_name, tqdm_class=None, **kwargs):
        bar1 = tqdm_class(total=100, unit="B"); bar1.update(100); bar1.close()
        bar2 = tqdm_class(total=200, unit="B"); bar2.update(200); bar2.close()

    monkeypatch.setattr(model_download, "snapshot_download", fake_snapshot)
    monkeypatch.setattr(model_download, "total_download_size", lambda: 600)

    received = []
    statuses = []
    model_download.download_model(on_progress=lambda r, t: received.append((r, t)),
                                  on_status=statuses.append)

    # cumul final sur tous les fichiers des deux dépôts (modèle + socle)
    assert received[-1] == (600, 600)
    assert "Téléchargement…" in statuses


def test_download_model_survives_none_stderr(monkeypatch):
    # Reproduit l'exe windowed : sys.stderr est None → tqdm ne doit PAS planter.
    monkeypatch.setattr(sys, "stderr", None)

    def fake_snapshot(model_name, tqdm_class=None, **kwargs):
        bar = tqdm_class(total=10, unit="B"); bar.update(10); bar.close()

    monkeypatch.setattr(model_download, "snapshot_download", fake_snapshot)
    monkeypatch.setattr(model_download, "total_download_size", lambda: 20)

    received = []
    model_download.download_model(on_progress=lambda r, t: received.append((r, t)))
    assert received[-1] == (20, 20)


def test_tqdm_class_raises_when_cancelled():
    """Point d'annulation : `snapshot_download` ne sait pas s'interrompre, mais
    il passe par tqdm à chaque incrément d'octets."""
    import pytest
    tqdm_class = model_download.make_tqdm_class(None, should_cancel=lambda: True)
    bar = tqdm_class(total=100, unit="B")
    with pytest.raises(model_download.DownloadCancelled):
        bar.update(10)
    bar.close()


def test_download_model_passes_cancel_hook_to_tqdm(monkeypatch):
    cancelled = {"value": False}

    def fake_snapshot(model_name, tqdm_class=None, **kwargs):
        bar = tqdm_class(total=100, unit="B")
        bar.update(10)              # avant annulation : passe
        cancelled["value"] = True
        try:
            bar.update(10)          # après : doit lever
        finally:
            bar.close()

    monkeypatch.setattr(model_download, "snapshot_download", fake_snapshot)
    monkeypatch.setattr(model_download, "total_download_size", lambda: 100)

    import pytest
    with pytest.raises(model_download.DownloadCancelled):
        model_download.download_model(should_cancel=lambda: cancelled["value"])


def test_download_fetches_only_used_files_and_backbone(monkeypatch):
    """Seuls les fichiers chargés sont demandés (pas le .bin en double), et le
    tokenizer du socle est récupéré : rien ne reste à aller chercher en ligne."""
    calls = []
    monkeypatch.setattr(model_download, "snapshot_download",
                        lambda name, **kw: calls.append((name, kw)))
    monkeypatch.setattr(model_download, "total_download_size", lambda: None)
    model_download.download_model()
    assert [c[0] for c in calls] == ["urchade/gliner_multi-v2.1",
                                     "microsoft/mdeberta-v3-base"]
    assert calls[0][1]["allow_patterns"] == ["gliner_config.json", "model.safetensors"]
    assert "spm.model" in calls[1][1]["allow_patterns"]
    assert all(kw["force_download"] is False for _, kw in calls)


def test_repair_forces_redownload(monkeypatch):
    calls = []
    monkeypatch.setattr(model_download, "snapshot_download",
                        lambda name, **kw: calls.append(kw))
    monkeypatch.setattr(model_download, "total_download_size", lambda: None)
    model_download.download_model(force=True)
    assert all(kw["force_download"] is True for kw in calls)


def test_download_is_the_only_online_window(monkeypatch):
    """Réseau autorisé pendant le téléchargement, interdit avant et après."""
    from anonymator.core import hub_mode
    seen = []
    monkeypatch.setattr(model_download, "snapshot_download",
                        lambda name, **kw: seen.append(hub_mode.is_offline()))
    monkeypatch.setattr(model_download, "total_download_size", lambda: None)
    hub_mode.set_offline(True)
    try:
        model_download.download_model()
        assert seen == [False, False]
        assert hub_mode.is_offline() is True
    finally:
        hub_mode.set_offline(False)


def test_repo_total_size_counts_only_selected_files(monkeypatch):
    class _S:
        def __init__(self, n, size): self.rfilename, self.size = n, size
    class _Api:
        def model_info(self, *a, **k):
            class I: siblings = [_S("pytorch_model.bin", 1000), _S("model.safetensors", 900),
                                 _S("gliner_config.json", 7)]
            return I()
    monkeypatch.setattr(model_download, "HfApi", _Api)
    assert model_download.repo_total_size(
        "x", ["gliner_config.json", "model.safetensors"]) == 907
