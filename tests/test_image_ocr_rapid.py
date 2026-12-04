import sys
from pathlib import Path

import pytest
from PIL import Image

from anonymator.files.image import ocr as ocr_mod

_SNAP = ocr_mod._snap_to_ink     # le vrai, avant le neutralisant ci-dessous


class _FausseSortie:
    boxes = [[[10, 4], [30, 2], [31, 12], [11, 14]]]
    txts = ("Dupont",)
    scores = (0.87,)


@pytest.fixture(autouse=True)
def _sans_recalage(monkeypatch):
    """Ces tests épinglent la conversion des quadrilatères et la remise à
    l'échelle ; le recalage sur l'encre a ses propres tests plus bas."""
    monkeypatch.setattr(ocr_mod, "_snap_to_ink", lambda gray, rect: rect)


class _FauxMoteur:
    def __init__(self, *a, **k):
        self.params = k.get("params")

    def __call__(self, arr, **kw):
        return _FausseSortie()


def test_l_adaptateur_convertit_les_quadrilateres_en_rectangles(monkeypatch):
    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _FauxMoteur)
    engine = ocr_mod.RapidOcrEngine()
    boxes = engine.read(Image.new("RGB", (50, 20), (255, 255, 255)))
    assert len(boxes) == 1
    assert boxes[0].text == "Dupont"
    assert boxes[0].rect == (10.0, 2.0, 31.0, 14.0)
    assert boxes[0].confidence == pytest.approx(0.87)


def test_une_sortie_vide_ne_casse_rien(monkeypatch):
    class _Vide:
        boxes = None
        txts = None
        scores = None

    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            return _Vide()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    assert ocr_mod.RapidOcrEngine().read(
        Image.new("RGB", (10, 10), (0, 0, 0))) == []


def test_une_grande_image_est_reduite_mais_les_boites_reviennent_a_l_echelle(
        monkeypatch):
    """Une image de 8000 px est réduite avant l'OCR : les coordonnées rendues
    doivent être celles de l'IMAGE D'ORIGINE, sinon le caviardage tombe à côté."""
    vues = {}

    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            vues["taille"] = (arr.shape[1], arr.shape[0])
            return _FausseSortie()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    engine = ocr_mod.RapidOcrEngine()
    boxes = engine.read(Image.new("RGB", (8000, 4000), (255, 255, 255)))
    facteur = 8000 / ocr_mod.MAX_SIDE
    assert vues["taille"] == (ocr_mod.MAX_SIDE, ocr_mod.MAX_SIDE // 2)
    # La boîte fictive (10,2)-(31,14) doit être remise à l'échelle d'origine.
    assert boxes[0].rect == pytest.approx(
        (10 * facteur, 2 * facteur, 31 * facteur, 14 * facteur))


def test_une_petite_image_n_est_pas_redimensionnee(monkeypatch):
    vues = {}

    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            vues["taille"] = (arr.shape[1], arr.shape[0])
            return _FausseSortie()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    boxes = ocr_mod.RapidOcrEngine().read(Image.new("RGB", (50, 20), (0, 0, 0)))
    assert vues["taille"] == (50, 20)
    assert boxes[0].rect == (10.0, 2.0, 31.0, 14.0)


def test_les_modeles_sont_verrouilles_sur_les_fichiers_embarques(monkeypatch):
    captured = {}

    class _Moteur(_FauxMoteur):
        def __init__(self, *a, **k):
            captured.update(k.get("params") or {})

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    ocr_mod.RapidOcrEngine()
    for key in ("Det.model_path", "Rec.model_path", "Cls.model_path"):
        assert key in captured, f"{key} doit etre impose"
        assert str(captured[key]).endswith(".onnx")


# --- resolution des modeles embarques --------------------------------------

def test_les_trois_modeles_sont_presents_sur_cette_machine():
    """Invariant d'empaquetage : si un modele manque, l'OCR ne peut pas
    fonctionner et il vaut mieux le savoir ici qu'a la premiere analyse."""
    chemins = ocr_mod._bundled_model_paths()
    assert len(chemins) == 3
    for chemin in chemins.values():
        assert Path(chemin).exists(), chemin


def test_un_modele_manquant_leve_une_erreur_explicite(monkeypatch, tmp_path):
    """Un exe empaquete sans les modeles doit le dire, pas rendre une analyse
    vide : le worker remonte ce message a l'utilisateur."""
    monkeypatch.setattr(ocr_mod, "_models_dir", lambda: tmp_path)
    with pytest.raises(FileNotFoundError) as exc:
        ocr_mod._bundled_model_paths()
    assert "PP-OCRv6_det_small.onnx" in str(exc.value)


def test_repli_sur_meipass_quand_le_dossier_du_module_n_existe_pas(monkeypatch, tmp_path):
    """Dans un exe gele, rapidocr.__file__ est un chemin virtuel."""
    faux = tmp_path / "rapidocr" / "models"
    faux.mkdir(parents=True)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)

    class _FauxModule:
        __file__ = str(tmp_path / "inexistant" / "__init__.pyc")

    monkeypatch.setitem(sys.modules, "rapidocr", _FauxModule())
    assert ocr_mod._models_dir() == faux


# --- granularite des boites -------------------------------------------------
# RapidOCR rend par defaut UNE boite par LIGNE. Traitee comme un mot, une telle
# boite fait caviarder la phrase entiere : masquer « Damien Lacroix » effacait
# « Pour toute question, notre comptable ... reste ». On demande donc le decoupage
# mot a mot, que le moteur sait produire.

class _SortieMots:
    boxes = [[[0, 0], [400, 0], [400, 20], [0, 20]]]
    txts = ("joignable au 05 32 14 79 60",)
    scores = (0.99,)
    word_results = (
        (
            ("joignable", 0.99, [[0, 0], [80, 0], [80, 20], [0, 20]]),
            ("au", 0.99, [[85, 0], [110, 0], [110, 20], [85, 20]]),
            ("05 32 14 79 60", 0.98, [[115, 0], [260, 0], [260, 20], [115, 20]]),
        ),
    )


def test_les_boites_sont_rendues_mot_a_mot(monkeypatch):
    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            return _SortieMots()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    boxes = ocr_mod.RapidOcrEngine().read(Image.new("RGB", (400, 20), (255,) * 3))
    assert [b.text for b in boxes] == ["joignable", "au", "05 32 14 79 60"]
    assert boxes[0].rect == (0.0, 0.0, 80.0, 20.0)
    assert boxes[2].rect == (115.0, 0.0, 260.0, 20.0)


def test_repli_sur_la_ligne_si_un_mot_n_a_pas_de_boite(monkeypatch):
    """Mieux vaut caviarder trop large que perdre la zone : sans boite de mot,
    on retombe sur la ligne."""
    class _SortieIncomplete(_SortieMots):
        word_results = ((("joignable", 0.99, None),),)

    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            return _SortieIncomplete()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    boxes = ocr_mod.RapidOcrEngine().read(Image.new("RGB", (400, 20), (255,) * 3))
    assert [b.text for b in boxes] == ["joignable au 05 32 14 79 60"]
    assert boxes[0].rect == (0.0, 0.0, 400.0, 20.0)


def test_sans_word_results_on_garde_les_lignes(monkeypatch):
    """Compatibilite : un moteur qui ne sait pas decouper reste exploitable."""
    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _FauxMoteur)
    boxes = ocr_mod.RapidOcrEngine().read(Image.new("RGB", (50, 20), (255,) * 3))
    assert [b.text for b in boxes] == ["Dupont"]


# --- recalage des boîtes de mots sur l'encre ---------------------------------

import numpy as np


def _ligne(*mots):
    """Fond blanc, un bloc noir par (x0, x1) : des « mots » de 20 px de haut."""
    gray = np.full((40, 300), 255, dtype=np.uint8)
    for x0, x1 in mots:
        gray[10:30, x0:x1] = 0
    return gray


def test_une_boite_rognee_a_gauche_est_etendue_jusqu_au_blanc():
    # Mot dessiné de 100 à 160, boîte rendue par le moteur à partir de 107 :
    # la première lettre restait lisible.
    x0, _y0, x1, _y1 = _SNAP(_ligne((100, 160)), (107, 10, 160, 30))
    assert x0 <= 100 and x1 >= 160


def test_le_recalage_s_arrete_au_blanc_entre_deux_mots():
    # Mot voisin de 40 à 90, blanc de 10 px : il ne doit pas être mangé.
    x0, *_ = _SNAP(_ligne((40, 90), (100, 160)), (107, 10, 160, 30))
    assert 95 <= x0 <= 100


def test_sans_blanc_visible_la_marge_est_bornee():
    gray = np.zeros((40, 300), dtype=np.uint8)
    gray[::2, ::2] = 255                       # fond bruité, aucun blanc franc
    x0, y0, x1, y1 = _SNAP(gray, (100, 10, 160, 30))
    assert 100 - 0.6 * 20 - 1 <= x0 < 100
    assert 160 < x1 <= 160 + 0.6 * 20 + 1
    assert y0 < 10 and y1 > 30


def test_le_recalage_ne_retrecit_jamais():
    rect = (90, 5, 170, 35)
    x0, y0, x1, y1 = _SNAP(_ligne((100, 160)), rect)
    assert x0 <= 90 and y0 <= 5 and x1 >= 170 and y1 >= 35


def test_le_classifieur_d_orientation_est_coupe(monkeypatch):
    """Avec lui, une ligne lue à l'envers rend un texte juste mais des boîtes
    de mots en miroir : le caviardage tombait à côté."""
    captured = {}

    class _Moteur(_FauxMoteur):
        def __init__(self, *a, **k):
            captured.update(k.get("params") or {})

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    ocr_mod.RapidOcrEngine()
    assert captured["Global.use_cls"] is False


def test_une_ligne_debout_garde_sa_boite_entiere():
    """Le moteur tourne une ligne debout pour la lire : ses boîtes de mots
    sont alors placées comme si elle était couchée."""
    ligne = [[10, 10], [30, 10], [30, 200], [10, 200]]
    mots = (("Claire", 0.9, [[10, 10], [60, 10], [60, 30], [10, 30]]),
            ("Martin", 0.9, [[70, 10], [120, 10], [120, 30], [70, 30]]))
    boxes = ocr_mod._split_into_words([(ligne, "Claire Martin", 0.9)], [mots])
    assert [b.text for b in boxes] == ["Claire Martin"]
    assert boxes[0].rect == (10.0, 10.0, 30.0, 200.0)


def test_les_mots_portent_le_numero_de_leur_ligne():
    l0 = [[0, 0], [100, 0], [100, 20], [0, 20]]
    l1 = [[0, 30], [100, 30], [100, 50], [0, 50]]
    mots0 = (("a", 0.9, [[0, 0], [40, 0], [40, 20], [0, 20]]),
             ("b", 0.9, [[50, 0], [100, 0], [100, 20], [50, 20]]))
    boxes = ocr_mod._split_into_words([(l0, "a b", 0.9), (l1, "c", 0.9)],
                                      [mots0, ()])
    assert [(b.text, b.line) for b in boxes] == [("a", 0), ("b", 0), ("c", 1)]


def test_une_ligne_debout_n_est_pas_elargie(monkeypatch):
    """Élargie selon sa hauteur, une ligne debout passait pour couchée : une
    image à l'envers relue d'un quart de tour gagnait, avec des zones géantes."""
    monkeypatch.setattr(ocr_mod, "_snap_to_ink", _SNAP)

    class _Debout:
        boxes = [[[10, 10], [30, 10], [30, 190], [10, 190]]]
        txts = ("Claire Martin",)
        scores = (0.99,)
        word_results = ((("Claire", 0.99, [[10, 10], [60, 10], [60, 30], [10, 30]]),),)

    class _Moteur(_FauxMoteur):
        def __call__(self, arr, **kw):
            return _Debout()

    monkeypatch.setattr(ocr_mod, "_load_rapidocr", lambda: _Moteur)
    image = Image.new("RGB", (100, 200), (255, 255, 255))
    image.paste((0, 0, 0), (0, 0, 100, 200))           # encre partout autour
    boxes = ocr_mod.RapidOcrEngine().read(image)
    assert [b.rect for b in boxes] == [(10.0, 10.0, 30.0, 190.0)]
