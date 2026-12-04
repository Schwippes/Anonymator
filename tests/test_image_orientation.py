"""Relecture redressée d'une image couchée, à l'envers ou penchée (écran Image
et images posées dans un PDF)."""
from PIL import Image

from anonymator.files.image import image_io, orientation
from anonymator.files.image.layout import page_from_boxes
from anonymator.files.image.ocr import FakeOcr, OcrBox
from anonymator.files.textlayer import PageText, rects_for_entity
from anonymator.model import Entity
from anonymator.ner import FakeNer
from anonymator.referential import Referential


class _OcrSelonSens:
    """Lit bien l'image seulement dans le bon sens. Dans les autres, il rend
    une lecture brouillée à confiance basse, comme le moteur réel sans son
    classifieur d'orientation."""
    def __init__(self, bon_sens: tuple[int, int], boxes):
        self.bon_sens = bon_sens
        self.boxes = boxes
        self.tailles = []

    def read(self, image):
        self.tailles.append(image.size)
        if image.size == self.bon_sens and len(self.tailles) > 1:
            return list(self.boxes)
        return [OcrBox("x0 1B", (5, 5, 60, 20), 0.6)]


def test_une_image_droite_n_est_lue_qu_une_fois():
    ocr = FakeOcr([OcrBox("Bonjour", (0, 0, 50, 20), 0.99)])
    boxes, angle = orientation.read_upright(ocr, Image.new("RGB", (100, 40)))
    assert angle == 0 and [b.text for b in boxes] == ["Bonjour"]


def test_une_image_a_l_envers_est_relue_retournee():
    """Lue telle quelle à l'envers, la page rendait un texte juste avec des
    boîtes de mots en miroir : le caviardage tombait à côté."""
    image = Image.new("RGB", (200, 60))
    ocr = _OcrSelonSens((200, 60), [OcrBox("Claire", (10, 10, 60, 30), 0.98)])
    boxes, angle = orientation.read_upright(ocr, image)
    assert angle == 180
    assert [b.text for b in boxes] == ["Claire"]


def test_unrotate_180_et_quarts_de_tour():
    w, h = 200, 60
    box = OcrBox("x", (10, 10, 60, 30), 1.0)
    assert orientation.unrotate(box, 180, (w, h)).rect == (140, 30, 190, 50)
    # Aller-retour cohérent avec Image.rotate(expand=True) sur un pixel marqué.
    img = Image.new("L", (w, h), 0)
    img.putpixel((15, 20), 255)
    for angle in (90, 180, 270):
        tournee = img.rotate(angle, expand=True)
        x, y = next((x, y) for x in range(tournee.width)
                    for y in range(tournee.height) if tournee.getpixel((x, y)))
        r = orientation.unrotate(OcrBox("p", (x, y, x + 1, y + 1), 1.0),
                                 angle, (w, h)).rect
        assert r[0] <= 15 <= r[2] and r[1] <= 20 <= r[3], angle


def test_page_upright_rend_les_boites_dans_l_image_d_origine():
    image = Image.new("RGB", (200, 60))
    ocr = _OcrSelonSens((200, 60), [OcrBox("Claire", (10, 10, 60, 30), 0.98),
                                    OcrBox("Martin", (70, 10, 120, 30), 0.98)])
    page = orientation.page_upright(ocr, image)
    assert page.text == "Claire Martin"
    assert page.words[0].rect == (140, 30, 190, 50)
    assert page.words[1].rect == (80, 30, 130, 50)


def test_les_mots_d_une_ligne_qui_penche_restent_ensemble():
    """Photo penchée : la fin d'une ligne remonte à la hauteur du début de la
    précédente. Regroupés par hauteur, les mots se mélangeaient et le
    téléphone, coupé, n'était plus détecté."""
    boxes = [
        OcrBox("Client", (0, 60, 60, 80), 0.9, line=0),
        OcrBox("Claire", (70, 50, 130, 70), 0.9, line=0),
        OcrBox("Martin", (140, 40, 200, 60), 0.9, line=0),
        OcrBox("Tel", (0, 120, 40, 140), 0.9, line=1),
        OcrBox("06", (50, 110, 80, 130), 0.9, line=1),
        OcrBox("12", (90, 100, 120, 120), 0.9, line=1),
        OcrBox("34", (130, 90, 160, 110), 0.9, line=1),
        OcrBox("56", (170, 80, 200, 100), 0.9, line=1),
        OcrBox("78", (210, 70, 240, 90), 0.9, line=1),
    ]
    assert page_from_boxes(boxes).text == "Client Claire Martin\nTel 06 12 34 56 78"


def test_deux_lignes_du_moteur_a_la_meme_hauteur_forment_une_rangee():
    boxes = [OcrBox("Martin", (100, 0, 160, 20), 0.9, line=1),
             OcrBox("Client", (0, 0, 60, 20), 0.9, line=0),
             OcrBox("suite", (0, 40, 60, 60), 0.9, line=2)]
    assert page_from_boxes(boxes).text == "Client Martin\nsuite"


def test_une_valeur_reconnue_une_fois_est_caviardee_partout(tmp_path):
    """GLiNER ne voit pas toujours un nom à chacune de ses apparitions : la
    seconde restait en clair dans l'image."""
    class _NerPremiere:
        def detect(self, text, labels):
            i = text.find("Claire Martin")
            return [Entity("PERSON", "Claire Martin", i, i + 13, "ner", 0.9)]

    p = tmp_path / "deux.png"
    Image.new("RGB", (300, 100), "white").save(p)
    ocr = FakeOcr([OcrBox("Claire", (0, 0, 50, 20), 0.99),
                   OcrBox("Martin", (55, 0, 110, 20), 0.99),
                   OcrBox("signé", (0, 50, 50, 70), 0.99),
                   OcrBox("Claire", (60, 50, 110, 70), 0.99),
                   OcrBox("Martin", (115, 50, 170, 70), 0.99)])
    page = image_io.scan_image(p, ocr, _NerPremiere(), Referential.load_default())[0]
    pt = PageText(0, page.text, page.words)
    rects = [r for e in page.entities for r in rects_for_entity(pt, e)]
    assert (60, 50, 110, 70) in rects and (115, 50, 170, 70) in rects


def test_une_image_a_l_envers_est_caviardee_au_bon_endroit(tmp_path):
    p = tmp_path / "envers.png"
    Image.new("RGB", (200, 60), "white").save(p)
    ocr = _OcrSelonSens((200, 60), [OcrBox("jean@exemple.fr", (10, 10, 150, 30), 0.98)])
    page = image_io.scan_image(p, ocr, FakeNer({}), Referential.load_default())[0]
    assert [e.type for e in page.entities] == ["EMAIL"]
    assert page.words[0].rect == (50, 30, 190, 50)
