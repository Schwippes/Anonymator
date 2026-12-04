# anonymator/files/image/ocr.py
"""Moteur OCR derrière un protocole, sur le modèle de anonymator/ner.py.

Le protocole permet trois choses : tester toute la chaîne hors ligne avec
FakeOcr, offrir un mode dégradé avec NullOcr (tracé manuel seul), et changer de
moteur sans toucher au reste du code."""
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

Rect = tuple[float, float, float, float]


@dataclass(frozen=True)
class OcrBox:
    text: str
    rect: Rect          # rectangle englobant, en pixels de l'image source
    confidence: float
    # Ligne lue par le moteur (-1 : inconnue). Les mots d'une même ligne
    # restent ensemble dans le texte plat, même quand la ligne penche : les
    # regrouper par hauteur les mélangeait d'une ligne à l'autre.
    line: int = -1

    @classmethod
    def from_quad(cls, text: str, quad, confidence: float,
                  line: int = -1) -> "OcrBox":
        """Réduit un quadrilatère (4 coins) à son rectangle englobant.

        Un englobant déborde toujours un peu : en caviardage, déborder est sûr,
        rogner ne l'est pas."""
        xs = [float(p[0]) for p in quad]
        ys = [float(p[1]) for p in quad]
        return cls(text, (min(xs), min(ys), max(xs), max(ys)), float(confidence),
                   line)


class OcrEngine(Protocol):
    def read(self, image) -> list[OcrBox]: ...


class FakeOcr:
    """Moteur déterministe pour les tests : rend les boîtes qu'on lui donne."""
    def __init__(self, boxes: list[OcrBox]):
        self._boxes = list(boxes)

    def read(self, image) -> list[OcrBox]:
        return list(self._boxes)


class NullOcr:
    """Moteur vide : aucune lecture. Sert le mode dégradé (dépendance OCR
    absente) — le tracé manuel de zones reste disponible."""
    def read(self, image) -> list[OcrBox]:
        return []


# --- moteur réel ---

def _load_rapidocr():
    """Import paresseux : charger RapidOCR tire onnxruntime et 32 Mo de modèles.
    Isolé dans une fonction pour être remplaçable en test."""
    from rapidocr import RapidOCR
    return RapidOCR


_MODEL_FILES = {
    "Det.model_path": "PP-OCRv6_det_small.onnx",
    "Rec.model_path": "PP-OCRv6_rec_small.onnx",
    "Cls.model_path": "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
}


def _models_dir() -> Path:
    """Dossier des modèles livrés avec RapidOCR.

    Dans un exe PyInstaller, `rapidocr.__file__` est un chemin **virtuel** sous
    `sys._MEIPASS` : le module vit dans l'archive, pas sur disque. Son dossier
    parent, lui, existe bien — c'est là que le `.spec` dépose les données. Le
    repli explicite sur `_MEIPASS` couvre le cas où cette équivalence ne
    tiendrait pas."""
    import rapidocr

    models = Path(rapidocr.__file__).parent / "models"
    if models.is_dir():
        return models
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) / "rapidocr" / "models" if base else models


def _bundled_model_paths() -> dict[str, str]:
    """Chemins des trois modèles livrés dans la wheel.

    On les impose explicitement : laissés à null, les paramètres Det/Rec/Cls
    font résoudre le modèle par default_models.yaml, qui pointe vers un
    hébergeur externe. L'application promet « aucun appel réseau en usage
    normal » — ce verrou est ce qui tient la promesse.

    Une absence est signalée ici, fort et clair : l'appelant la remonte à
    l'utilisateur. Un empaquetage sans les modèles ne doit pas se traduire par
    une analyse qui ne rend rien."""
    models = _models_dir()
    manquants = [nom for nom in _MODEL_FILES.values()
                 if not (models / nom).exists()]
    if manquants:
        raise FileNotFoundError(
            "Modèles de reconnaissance de texte introuvables dans "
            f"{models} : {', '.join(manquants)}. "
            "L'application a probablement été empaquetée sans eux.")
    return {cle: str(models / nom) for cle, nom in _MODEL_FILES.items()}


# Côté le plus long au-delà duquel on réduit l'image avant l'OCR. RapidOCR
# redimensionne déjà en interne (Global.max_side_len), mais sans contrat
# documenté sur le remappage des boîtes : on maîtrise donc l'échelle nous-mêmes,
# et on remet les coordonnées à l'échelle de l'image d'origine. Une erreur ici
# ne se verrait pas à la détection — elle ferait caviarder à côté.
MAX_SIDE = 2000


def _split_into_words(lignes, word_results) -> list[OcrBox]:
    """Une OcrBox par mot, en repliant sur la ligne quand le découpage manque.

    `word_results` est une suite parallèle aux lignes : pour chacune, un tuple
    de triplets `(texte, score, quadrilatère)`. Un quadrilatère peut être absent
    — le moteur n'a pas su découper cette ligne. On garde alors sa boîte
    entière : caviarder trop large reste sûr, perdre la zone ne l'est pas.

    Même repli pour une ligne debout (plus haute que large) : le moteur la
    tourne d'un quart de tour pour la lire et rend alors des boîtes de mots
    placées comme si elle était couchée, donc à côté du texte."""
    if not word_results:
        return [OcrBox.from_quad(t, q, s, i)
                for i, (q, t, s) in enumerate(lignes)]

    boxes: list[OcrBox] = []
    for index, (quad, texte, score) in enumerate(lignes):
        mots = word_results[index] if index < len(word_results) else None
        decoupables = [m for m in (mots or ())
                       if len(m) > 2 and m[2] and m[0]]
        if (mots and not _is_upright(quad)
                and len(decoupables) == len([m for m in mots if m[0]])):
            boxes.extend(OcrBox.from_quad(m[0], m[2], m[1], index)
                         for m in decoupables)
        else:
            boxes.append(OcrBox.from_quad(texte, quad, score, index))
    return boxes


def _is_upright(quad) -> bool:
    """Vrai si la ligne est plus haute que large (texte vertical)."""
    xs = [float(p[0]) for p in quad]
    ys = [float(p[1]) for p in quad]
    return (max(ys) - min(ys)) > (max(xs) - min(xs))


# Recalage des boîtes de mots sur l'encre. Les boîtes de mots du moteur sont
# déduites de la position des caractères reconnus, pas du dessin : mesuré sur
# une capture nette, le bord gauche tombe jusqu'à un tiers de hauteur de
# ligne à l'intérieur du mot, et la première lettre restait lisible après
# caviardage (« C » de Claire, premier chiffre de chaque groupe d'un IBAN).
# On élargit donc chaque boîte jusqu'au premier blanc franc, dans la limite
# d'une marge fixe quand le fond ne laisse voir aucun blanc (photo bruitée).
_INK_DELTA = 48          # écart au fond (niveaux de gris) qui fait de l'encre
_GAP_RATIO = 0.15        # blanc entre deux mots, en hauteur de ligne
_REACH_RATIO = 0.6       # élargissement maximal de chaque côté
_PAD_Y_RATIO = 0.1       # marge verticale (accents, jambages)


def _snap_to_ink(gray, rect: Rect) -> Rect:
    """Élargit `rect` à gauche et à droite jusqu'au premier blanc franc, plus
    une petite marge verticale. Ne rétrécit jamais."""
    import numpy as np

    height, width = gray.shape
    x0, y0, x1, y1 = rect
    h = max(1.0, y1 - y0)
    top, bottom = max(0, int(y0)), min(height, int(math.ceil(y1)))
    if bottom <= top or width == 0:
        return rect
    reach = _REACH_RATIO * h
    left_lim = max(0, int(math.floor(x0 - reach)))
    right_lim = min(width - 1, int(math.ceil(x1 + reach)))
    band = gray[top:bottom, left_lim:right_lim + 1].astype(np.int16)
    if band.size == 0:
        return rect
    # Fond pris sur toute la largeur de la ligne : autour d'un seul mot gras,
    # l'encre peut dominer et passer pour le fond.
    background = float(np.median(gray[top:bottom]))
    ink = (np.abs(band - background) > _INK_DELTA).any(axis=0)
    gap = max(2, round(_GAP_RATIO * h))

    def edge(start: int, stop: int, step: int, beyond: int) -> int | None:
        """Parcourt les colonnes depuis le bord de la boîte vers l'extérieur.
        Rend la dernière colonne d'encre avant un blanc de `gap` colonnes
        (None : la boîte touchait déjà un blanc), ou `beyond` si aucun blanc
        n'apparaît avant la limite."""
        last, run = None, 0
        for x in range(start, stop, step):
            if ink[x - left_lim]:
                last, run = x, 0
            else:
                run += 1
                if run >= gap:
                    return last
        return beyond

    new_x0, new_x1 = x0, x1
    left = edge(int(math.floor(x0)) - 1, left_lim - 1, -1, left_lim)
    if left is not None:
        new_x0 = min(x0, left)
    right = edge(int(math.ceil(x1)), right_lim + 1, 1, right_lim)
    if right is not None:
        new_x1 = max(x1, right + 1)
    pad = _PAD_Y_RATIO * h
    return (float(new_x0), max(0.0, y0 - pad),
            float(new_x1), min(float(height), y1 + pad))


class RapidOcrEngine:
    """Adaptateur autour de RapidOCR (ONNX). Importé paresseusement."""

    def __init__(self, text_score: float = 0.5):
        params = _bundled_model_paths()
        params["Global.text_score"] = text_score
        # Sans classifieur d'orientation : quand il retourne une ligne lue à
        # l'envers, le moteur rend un texte juste mais des boîtes de mots en
        # miroir, et le caviardage tombe à côté. Sans lui, une image à
        # l'envers se lit mal (confiance basse) : `orientation.read_upright`
        # le voit et la relit retournée, boîtes comprises.
        params["Global.use_cls"] = False
        self._engine = _load_rapidocr()(params=params)

    def read(self, image) -> list[OcrBox]:
        import numpy as np

        img = image.convert("RGB")
        scale = 1.0
        longest = max(img.size)
        if longest > MAX_SIDE:
            scale = longest / MAX_SIDE
            img = img.resize((max(1, round(img.width / scale)),
                              max(1, round(img.height / scale))))
        # return_word_box : sans lui, le moteur rend UNE boîte par ligne. Prise
        # pour un mot, elle fait caviarder la phrase entière — masquer un nom
        # effaçait « Pour toute question, notre comptable … reste ». La
        # granularité du rectangle, c'est la granularité du caviardage.
        result = self._engine(np.array(img), return_word_box=True)
        quads = result.boxes if result.boxes is not None else []
        txts = result.txts or ()
        scores = result.scores or ()
        lignes = list(zip(quads, txts, scores))
        boxes = _split_into_words(lignes, getattr(result, "word_results", None))
        # Recalage sur les seules lignes couchées : une ligne debout garde sa
        # boîte telle quelle — sa hauteur n'est pas celle d'une ligne de texte,
        # l'élargir d'autant la ferait passer pour couchée.
        gray = np.asarray(img.convert("L"))
        debout = {i for i, (quad, _t, _s) in enumerate(lignes) if _is_upright(quad)}
        boxes = [b if b.line in debout else
                 OcrBox(b.text, _snap_to_ink(gray, b.rect), b.confidence, b.line)
                 for b in boxes]
        if scale == 1.0:
            return boxes
        return [OcrBox(b.text,
                       tuple(v * scale for v in b.rect),
                       b.confidence, b.line)
                for b in boxes]
