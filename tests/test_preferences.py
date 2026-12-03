from pathlib import Path
from anonymator.ui.preferences import Preferences


def test_defaults():
    p = Preferences()
    assert p.theme == "cuma"
    assert p.output_dir is None
    assert p.entity_overrides == {}


def test_roundtrip_save_load(tmp_path):
    path = tmp_path / "prefs.json"
    p = Preferences(theme="cap", output_dir="D:/out",
                    entity_overrides={"BIC": True})
    p.save(path)
    loaded = Preferences.load(path)
    assert loaded.theme == "cap"
    assert loaded.output_dir == "D:/out"
    assert loaded.entity_overrides == {"BIC": True}


def test_load_missing_file_returns_defaults(tmp_path):
    assert Preferences.load(tmp_path / "absent.json").theme == "cuma"


def test_ner_stoplist_roundtrip(tmp_path):
    p = Preferences(ner_stoplist=["service client", "divers"])
    path = tmp_path / "p.json"
    p.save(path)
    loaded = Preferences.load(path)
    assert loaded.ner_stoplist == ["service client", "divers"]


def test_ner_stoplist_defaults_none():
    assert Preferences().ner_stoplist is None


def test_pseudonyms_default_on_and_round_trip(tmp_path):
    from anonymator.ui.preferences import Preferences
    assert Preferences().pseudonyms is True
    p = tmp_path / "prefs.json"
    Preferences(pseudonyms=False).save(p)
    assert Preferences.load(p).pseudonyms is False
