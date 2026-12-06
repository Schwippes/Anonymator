"""Faux positifs relevés sur une spécification fonctionnelle Word réelle
(2026-12-05) : sommaire, noms de fichiers d'export, signets, pronoms et
fonctions. Chaque test garde aussi le cas voisin qui doit rester détecté."""
from datetime import datetime

from docx import Document
from lxml import etree
from pptx import Presentation
from pptx.util import Inches

from anonymator.files.ooxml import docx_io, pptx_io
from anonymator.files.ooxml.xml_parts import paragraph_runs
from anonymator.model import Entity
from anonymator.ner import FakeNer, NullNer
from anonymator.ner_filter import is_spurious
from anonymator.pipeline import detect
from anonymator.referential import Referential
from anonymator.secrets_detect import detect_secrets

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _types(text):
    return {(e.type, e.value) for e in detect_secrets(text)}


# --- secrets -----------------------------------------------------------------

def test_nom_de_fichier_n_est_pas_un_mot_de_passe():
    assert _types("Fichier Adh_PADE_26062.txt > Plan Andainage") == set()
    assert _types("voir « Export_Plan2026.xlsx ».") == set()


def test_mot_de_passe_fort_reste_detecte_a_cote_d_un_fichier():
    found = _types("Adh_PADE_26062.txt protégé par Vel0Rouge2026")
    assert found == {("PASSWORD", "Vel0Rouge2026")}


def test_mot_de_passe_finissant_par_point_reste_detecte():
    # Une extension inconnue n'est pas un nom de fichier.
    assert ("PASSWORD", "Azerty12.Bureau") in _types("clé Azerty12.Bureau")


def test_signets_word_ne_sont_pas_des_secrets():
    assert _types('HYPERLINK \\l "_Toc195523712" ') == set()
    assert _types("PAGEREF _Ref48211234 \\h") == set()
    assert _types("_Hlk170001234 _GoBack") == set()


def test_identifiant_ponctuation_seule_ignore():
    assert _types("L'utilisateur / chef de plaine choisit") == set()


def test_identifiant_reel_reste_detecte():
    assert ("LOGIN", "j.durand42") in _types("utilisateur : j.durand42")


# --- filtre du modèle -----------------------------------------------------------

def _ner(etype, value):
    return Entity(etype, value, 0, len(value), "ner", 0.9)


def test_pronoms_et_fonctions_ne_sont_pas_des_personnes():
    for value in ("Il", "Elle", "Rédacteur", "Utilisateur", "adhérent",
                  "chef", "Le chef de plaine", "chef de plaine",
                  "L'utilisateur", "les adhérents", "responsable d'atelier",
                  "Monsieur"):
        assert is_spurious(_ner("PERSON", value)), value


def test_un_nom_reste_une_personne():
    for value in ("Jean Dupont", "Le chef Martin", "Rédacteur Jean Dupont",
                  "Martin", "responsable de Dupont", "Chef Pierre",
                  "Monsieur Bernard", "Claire"):
        assert not is_spurious(_ner("PERSON", value)), value


def test_titres_de_structure_ne_sont_pas_des_organisations():
    assert is_spurious(_ner("ORG", "Table des matières"))
    assert is_spurious(_ner("ORG", "Sommaire"))
    assert not is_spurious(_ner("ORG", "CUMA de la Vallée"))
    assert not is_spurious(_ner("ORG", "Coopérative des fournisseurs"))


def test_filtre_ne_touche_pas_les_regles_deterministes():
    assert not is_spurious(Entity("PERSON", "Il", 0, 2, "rule", 1.0))


def test_pipeline_retire_les_fonctions_mais_garde_le_nom():
    ref = Referential.load_default()
    text = "Il valide. Le chef de plaine Jean Dupont signe."
    ner = FakeNer({"Il": "PERSON", "Le chef de plaine": "PERSON",
                   "Jean Dupont": "PERSON"})
    values = [e.value for e in detect(text, ner, ref)]
    assert values == ["Jean Dupont"]


# --- tabulations et sauts de ligne Word / PowerPoint --------------------------

def _p(xml_runs):
    return etree.fromstring(f'<w:p xmlns:w="{W}">{xml_runs}</w:p>')


def test_tabulation_word_separe_les_mots():
    p = _p("<w:r><w:t>Principe</w:t></w:r><w:r><w:tab/></w:r>"
           "<w:r><w:t>3</w:t></w:r>")
    assert "".join(r.text for r in paragraph_runs(p)) == "Principe\t3"


def test_saut_de_ligne_dans_un_run():
    p = _p("<w:r><w:t>Jean</w:t><w:br/><w:t>Dupont</w:t></w:r>")
    assert "".join(r.text for r in paragraph_runs(p)) == "Jean\nDupont"


def _docx_sommaire(path):
    doc = Document()
    p = doc.add_paragraph()
    p.add_run("Principe")
    p.add_run().add_tab()
    p.add_run("3")
    q = doc.add_paragraph()
    q.add_run("Contact : Jean")
    q.add_run().add_break()
    q.add_run("Dupont\tfin")
    doc.save(str(path))
    return path


def test_docx_sommaire_sans_faux_secret_et_masquage_autour_du_saut(tmp_path):
    src = _docx_sommaire(tmp_path / "s.docx")
    ref = Referential.load_default()
    ner = FakeNer({"Jean\nDupont": "PERSON"})
    out, report = docx_io.anonymize_document(
        src, ner, ref, tmp_path, when=datetime(2026, 12, 5, 9, 0, 0))
    doc = Document(str(out))
    assert doc.paragraphs[0].text == "Principe\t3"
    text = doc.paragraphs[1].text
    assert "Jean" not in text and "Dupont" not in text
    assert text.startswith("Contact : [PERSONNE]") and text.endswith("\tfin")
    assert not any("PASSWORD" in str(r.values()) for r in report.to_rows())


def test_masquage_qui_commence_sur_une_tabulation(tmp_path):
    p = _p("<w:r><w:t>a</w:t><w:tab/><w:t>b</w:t></w:r>")
    runs = paragraph_runs(p)
    from anonymator.files.ooxml import run_remap
    ref = Referential.load_default()
    run_remap.apply(runs, [Entity("PERSON", "\tb", 1, 3, "rule", 1.0)], ref)
    texts = [t.text for t in p.iter(f"{{{W}}}t")]
    assert "".join(texts) == "a[PERSONNE]"
    assert p.find(f".//{{{W}}}tab") is not None


def test_pptx_saut_de_ligne_separe_les_mots(tmp_path):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    tf = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(4), Inches(1)).text_frame
    tf.text = "Jean\vDupont"          # \v = saut de ligne <a:br/> en python-pptx
    src = tmp_path / "s.pptx"
    prs.save(str(src))
    ref = Referential.load_default()
    ner = FakeNer({"Jean\nDupont": "PERSON"})
    out, _ = pptx_io.anonymize_document(
        src, ner, ref, tmp_path, when=datetime(2026, 12, 5, 9, 0, 0))
    shapes = Presentation(str(out)).slides[0].shapes
    text = shapes[0].text_frame.text
    assert "Jean" not in text and "Dupont" not in text and "[PERSONNE]" in text
