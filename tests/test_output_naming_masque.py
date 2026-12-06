"""Nom du fichier produit masqué comme son contenu (option de Réglages)."""
from datetime import datetime
from anonymator.output_naming import anonymize_stem, rename_output
from anonymator.referential import Referential
from anonymator.report.audit import AuditReport
from anonymator.ner import FakeNer
from anonymator.ui.model_loader import ModelLoader
from anonymator.ui.preferences import Preferences
from anonymator.ui.file_screen import FileScreen
from anonymator.pseudonyms import PseudonymTable

REF = Referential.load_default()


def test_une_valeur_masquee_dans_le_contenu_l_est_dans_le_nom():
    stem = "FS_ITP-MERLUZE_20261119_Gestion des parcelles"
    assert anonymize_stem(stem, [("Merluze", "[ORG]")], REF) == \
        "FS_ITP-[ORG]_20261119_Gestion des parcelles"


def test_les_espaces_du_contenu_valent_les_separateurs_du_nom():
    assert anonymize_stem("Contrat_claire-martin_2026", [("Claire Martin", "[PERSONNE_1]")],
                          REF) == "Contrat_[PERSONNE_1]_2026"


def test_une_valeur_ne_prend_pas_au_milieu_d_un_mot():
    assert anonymize_stem("Lucasfilm_bilan", [("Lucas", "[PERSONNE]")], REF) == "Lucasfilm_bilan"


def test_les_regles_sures_s_appliquent_au_nom_meme_absentes_du_contenu():
    report = AuditReport()
    out = anonymize_stem("releve_FR7630006000011234567890189_contact@exemple.fr",
                         [], REF, report)
    assert out == "releve_[IBAN]_[EMAIL]"
    lieux = {r["type"]: r["locations"] for r in report.to_rows()}
    assert lieux == {"IBAN": "nom du fichier", "EMAIL": "nom du fichier"}


def test_les_lignes_sans_etiquette_du_rapport_ne_touchent_pas_au_nom(tmp_path):
    out = tmp_path / "Image_ano_20260102030405.pdf"; out.write_text("x")
    report = AuditReport()
    report.add("IMAGE", "Image", "", "page 1")
    assert rename_output(out, tmp_path / "Image.pdf", report, REF) == out


def test_rename_output_renomme_sans_ecraser(tmp_path):
    src = tmp_path / "Claire Martin.txt"
    report = AuditReport(); report.add("PERSON", "Claire Martin", "[PERSONNE]", "texte")
    (tmp_path / "[PERSONNE]_ano_20260102030405.txt").write_text("déjà là")
    out = tmp_path / "Claire Martin_ano_20260102030405.txt"; out.write_text("neuf")
    final = rename_output(out, src, report, REF)
    assert final.name == "[PERSONNE]_ano_20260102030405_2.txt"
    assert final.read_text() == "neuf" and not out.exists()


def test_preference_active_par_defaut_et_persistee(tmp_path):
    assert Preferences().anonymize_filename is True
    p = tmp_path / "prefs.json"
    Preferences(anonymize_filename=False).save(p)
    assert Preferences.load(p).anonymize_filename is False


def _run_csv(qtbot, tmp_path, anonymize_filename):
    src = tmp_path / "Clients Claire Martin.csv"
    src.write_bytes("Nom;Montant\nClaire Martin;100,00\n".encode("cp1252"))
    out_dir = tmp_path / "out"; out_dir.mkdir()
    prefs = Preferences(output_dir=str(out_dir), anonymize_filename=anonymize_filename)
    s = FileScreen(REF, ModelLoader(FakeNer({"Claire Martin": "PERSON"})), prefs,
                   on_back=lambda: None, table=PseudonymTable(REF))
    qtbot.addWidget(s)
    s.load_path(str(src)); s.analyze()
    qtbot.waitUntil(lambda: s.session is not None, timeout=5000)
    return s.run(when=datetime(2026, 1, 2, 3, 4, 5)).output_path


def test_ecran_fichier_masque_le_nom_avec_le_pseudonyme_du_contenu(qtbot, tmp_path):
    out = _run_csv(qtbot, tmp_path, True)
    assert out.name == "Clients [PERSONNE_1]_ano_20260102030405.csv"
    assert "[PERSONNE_1]" in out.read_bytes().decode("cp1252")


def test_ecran_fichier_option_coupee_garde_le_nom(qtbot, tmp_path):
    out = _run_csv(qtbot, tmp_path, False)
    assert out.name == "Clients Claire Martin_ano_20260102030405.csv"


def test_ecran_pdf_masque_le_nom_en_caviardage_et_en_texte(qtbot, tmp_path):
    import fitz
    from tests.pdf_fixtures import make_native_pdf
    from anonymator.ui.pdf_screen import PdfScreen
    src = make_native_pdf(tmp_path / "Dossier Claire Martin.pdf", "Contact Claire Martin ici")
    out_dir = tmp_path / "out"; out_dir.mkdir()
    s = PdfScreen(REF, ModelLoader(FakeNer({"Claire Martin": "PERSON"})),
                  Preferences(output_dir=str(out_dir)), on_back=lambda: None)
    qtbot.addWidget(s)
    s.load_path(str(src)); s.analyze()
    qtbot.waitUntil(lambda: s.session is not None, timeout=5000)
    pdf = s.run_redact(when=datetime(2026, 1, 2, 3, 4, 5)).output_path
    txt = s.run_text(when=datetime(2026, 1, 2, 3, 4, 6)).output_path
    assert pdf.name == "Dossier [PERSONNE]_ano_20260102030405.pdf"
    assert txt.name == "Dossier [PERSONNE]_ano_20260102030406.txt"
    doc = fitz.open(str(pdf)); assert "Claire Martin" not in doc[0].get_text(); doc.close()


def test_ecran_image_masque_le_nom(qtbot, tmp_path):
    from PIL import Image
    from anonymator.files.image.ocr import FakeOcr, OcrBox
    from anonymator.ui.image_screen import ImageScreen
    src = tmp_path / "capture jean@exemple.fr.png"
    Image.new("RGB", (200, 100), (255, 255, 255)).save(src)
    s = ImageScreen(REF, ModelLoader(FakeNer({})), Preferences(), on_back=lambda: None)
    s.ocr_provider = lambda: FakeOcr([OcrBox("jean@exemple.fr", (0.0, 0.0, 120.0, 20.0), 0.9)])
    qtbot.addWidget(s)
    s.load_path(str(src)); s.analyze()
    qtbot.waitUntil(lambda: s.session is not None, timeout=10000)
    out = s.run_redact(tmp_path / "sortie", datetime(2026, 9, 28, 14, 0, 0))
    assert out.name == "capture [EMAIL]_ano_20260928140000.png"


def test_un_nom_de_personne_est_trouve_a_l_envers():
    from anonymator.output_naming import report_replacements
    report = AuditReport(); report.add("PERSON", "Damien LACROIX", "[PERSONNE_1]", "texte")
    assert anonymize_stem("Bulletin_de_paie_2025-06_LACROIX_Damien",
                          report_replacements(report), REF) == \
        "Bulletin_de_paie_2025-06_[PERSONNE_1]"


def test_un_numero_colle_a_des_lettres_est_masque():
    assert anonymize_stem("997465075FEC20251231", [("997465075", "[SIREN]")], REF) == \
        "[SIREN]FEC20251231"
    # mais pas un morceau d'un nombre plus long
    assert anonymize_stem("19974650751", [("997465075", "[SIREN]")], REF) == "19974650751"


def test_le_siren_d_un_siret_masque_l_est_dans_le_nom_du_fec():
    from anonymator.output_naming import report_replacements
    report = AuditReport(); report.add("SIRET", "99746507500023", "[SIRET_1]", "texte")
    assert anonymize_stem("997465075FEC20251231", report_replacements(report), REF) == \
        "[SIRET_1]FEC20251231"
