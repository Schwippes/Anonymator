"""Les fichiers d'exemple du mémo de contrôle se comportent comme le mémo
l'annonce. Ils sont recréés par scripts/make_demo_controles.py et
scripts/make_demo_image_pieges.py : si un test tombe, soit l'application a
changé, soit l'exemple ne tend plus le piège prévu."""
import zipfile
from datetime import datetime
from pathlib import Path

import fitz
import openpyxl
import pytest

from anonymator.files.anonymize_file import anonymize_file
from anonymator.files.encoding import UnreadableText
from anonymator.files.image import image_io
from anonymator.files.pdf import extract
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from anonymator.ui.error_message import ENDOMMAGE, worker_error_message

EX = Path(__file__).resolve().parent.parent / "exemples"
WHEN = datetime(2026, 12, 4)
NOMS = {n: "PERSON" for n in ("Anne Kerbrat", "Delphine Salvatore", "Mehdi Ohayon",
                              "Sophie Delaunay", "Pascal Marchand")}


def _ref():
    return Referential.load_default()


def _restes(path, mots):
    with zipfile.ZipFile(path) as z:
        return {n: [m for m in mots if m.encode() in z.read(n)]
                for n in z.namelist() if any(m.encode() in z.read(n) for m in mots)}


# --- Texte ---

def test_les_textes_d_exemple_existent():
    suite = (EX / "texte_suite_demo.txt").read_text(encoding="utf-8")
    assert suite.startswith((EX / "texte_demo.txt").read_text(encoding="utf-8").rstrip())
    assert "Julie Martin" in suite and "Martin signera" in suite
    assert "[Personne_1]" in (EX / "reponse_ia_demo.txt").read_text(encoding="utf-8")
    assert "[PERSONNE_1]" in (EX / "texte_balises_demo.txt").read_text(encoding="utf-8")
    assert "M. Martin" in (EX / "texte_nom_seul_demo.txt").read_text(encoding="utf-8")
    assert "SWIFT" in (EX / "texte_bic_demo.txt").read_text(encoding="utf-8")


def _pseudonymise(nom, mapping, ref=None):
    """Le chemin de l'écran Texte : détection puis pseudonymes numérotés."""
    from anonymator.anonymize import apply_masking
    from anonymator.core.chunking import detect_long
    from anonymator.pseudonyms import PseudonymTable, PseudonymTagger
    ref = ref or _ref()
    texte = (EX / nom).read_text(encoding="utf-8")
    ents = [e for e in detect_long(texte, FakeNer(mapping), ref) if e.confirmed]
    table = PseudonymTable(ref)
    table.bind(ents)
    return apply_masking(texte, ents, ref, PseudonymTagger(table)), table


def test_le_nom_seul_prend_le_numero_de_la_personne():
    sortie, _ = _pseudonymise("texte_nom_seul_demo.txt", {"Claire Martin": "PERSON"})
    assert "Martin" not in sortie and "MARTIN" not in sortie
    assert sortie.count("[PERSONNE_1]") == 5
    assert "M. [PERSONNE_1]" in sortie
    assert "martin-pêcheur" in sortie


def test_martin_seul_entre_deux_homonymes_est_a_verifier():
    sortie, table = _pseudonymise("texte_suite_demo.txt", {
        "Claire Martin": "PERSON", "Julie Martin": "PERSON", "Hugo Dupont": "PERSON"})
    assert "Martin signera" not in sortie
    martin = [e for e in table.entries() if e.canonical == "Martin"]
    assert len(martin) == 1 and martin[0].ambiguous
    assert {c.canonical for c in martin[0].candidates} == {"Claire Martin", "Julie Martin"}


def test_le_bic_est_masque_et_les_mots_en_capitales_restent():
    sortie, _ = _pseudonymise("texte_bic_demo.txt", {})
    for bic in ("EXEMFRPPXXX", "DEMOFRPP123", "\nEXEMFRPP\n"):
        assert bic not in sortie
    assert "[BIC_1]" in sortie and "[BIC_3]" in sortie
    assert "OBJET : VIREMENT EN ATTENTE DE PAIEMENT" in sortie
    assert "Le VIREMENT sera fait dès réception du PAIEMENT." in sortie


def test_les_villes_du_texte_d_exemple_deviennent_des_pseudonymes():
    villes = {"Lyon": "CITY", "Toulouse": "CITY"}
    sortie, _ = _pseudonymise("texte_demo.txt", villes)
    assert "à [VILLE_1]" in sortie and "à [VILLE_2]" in sortie
    assert "Lyon" not in sortie and "basé à Toulouse" not in sortie
    coupe = Referential.load_default(overrides={"CITY": False})
    sortie, _ = _pseudonymise("texte_demo.txt", villes, coupe)
    assert "à Lyon" in sortie and "basé à Toulouse" in sortie


# --- Fichier ---

def test_l_export_texte_unicode_est_lu(tmp_path):
    assert (EX / "clients_unicode_demo.txt").read_bytes()[:2] == b"\xff\xfe"
    res = anonymize_file(EX / "clients_unicode_demo.txt", FakeNer({}), _ref(),
                         tmp_path, WHEN)
    types = {r["type"] for r in res.report.to_rows()}
    assert {"EMAIL", "PHONE"} <= types


def test_un_classeur_renomme_en_csv_est_refuse(tmp_path):
    with pytest.raises(UnreadableText, match="octets nuls"):
        anonymize_file(EX / "clients_binaire_demo.csv", FakeNer({}), _ref(),
                       tmp_path, WHEN)


def test_un_classeur_tronque_est_refuse_en_francais(tmp_path):
    with pytest.raises(zipfile.BadZipFile) as exc:
        anonymize_file(EX / "suivi_heures_endommage_demo.xlsx", FakeNer({}), _ref(),
                       tmp_path, WHEN)
    assert worker_error_message(exc.value) == ENDOMMAGE


def test_le_document_word_perd_revisions_commentaire_et_auteurs(tmp_path):
    res = anonymize_file(EX / "compte_rendu_revisions_demo.docx", FakeNer(NOMS),
                         _ref(), tmp_path, WHEN)
    assert _restes(res.output_path, ["Kerbrat", "Salvatore", "Delaunay", "Marchand",
                                     "Ohayon", "05 32 14"]) == {}


def test_le_cache_du_tableau_croise_est_retire(tmp_path):
    wb = openpyxl.load_workbook(EX / "synthese_tcd_demo.xlsx")
    assert sum(len(ws._pivots) for ws in wb.worksheets) == 1
    res = anonymize_file(EX / "synthese_tcd_demo.xlsx", FakeNer(NOMS), _ref(),
                         tmp_path, WHEN)
    with zipfile.ZipFile(res.output_path) as z:
        assert not [n for n in z.namelist() if "pivot" in n.lower()]
    assert _restes(res.output_path, ["Kerbrat", "Salvatore", "Ohayon"]) == {}


# --- PDF ---

@pytest.mark.parametrize("nom, erreur", [
    ("pdf_scan_interrogeable_demo.pdf", extract.ScannedPdfNotSupported),
    ("pdf_texte_vectorise_demo.pdf", extract.ScannedPdfNotSupported),
    ("pdf_mixte_demo.pdf", extract.ScannedPdfNotSupported),
    ("pdf_protege_demo.pdf", extract.EncryptedPdfError),
    ("pdf_endommage_demo.pdf", extract.CorruptPdfError),
])
def test_les_pdf_a_refuser_sont_refuses(nom, erreur):
    with pytest.raises(erreur):
        extract.ensure_native(extract.open_document(EX / nom))


def test_le_pdf_aux_elements_caches_les_contient_bien():
    """Le piège doit être tendu : sans cela, le contrôle du mémo passerait
    sans rien prouver. Le caviardage qui les retire est testé ailleurs
    (test_pdf_revue_fuites)."""
    doc = fitz.open(str(EX / "pdf_elements_caches_demo.pdf"))
    assert doc.embfile_count() == 1
    assert {a.type[1] for a in doc[0].annots()} == {"FileAttachment", "Stamp"}
    assert "JavaScript" in doc.xref_get_key(doc.pdf_catalog(), "Names")[1]
    assert doc.xref_get_key(doc.pdf_catalog(), "StructTreeRoot")[0] != "null"
    assert doc.xref_get_key(doc[0].xref, "Thumb")[0] == "xref"
    assert not all(info["on"] for info in doc.get_ocgs().values())


# --- Image ---

@pytest.mark.parametrize("nom, erreur", [
    ("image_geante_demo.png", image_io.CorruptImageError),
    ("capture_mail_demo.gif", image_io.UnsupportedImageFormat),
    ("image_endommagee_demo.png", image_io.CorruptImageError),
    ("scan_2pages_demo.tif", image_io.UnsupportedImageFormat),
])
def test_les_images_a_refuser_sont_refusees(nom, erreur):
    with pytest.raises(erreur):
        image_io.load_image(EX / nom)


def test_la_photo_d_exemple_porte_ses_metadonnees_et_la_gomme_sa_ligne():
    from PIL import Image
    photo = Image.open(EX / "photo_ecran_demo.jpg")
    exif = photo.getexif()
    assert exif.get(0x013B) == "Delphine Salvatore" and exif.get_ifd(0x8825)
    assert Image.open(EX / "capture_gommee_demo.png").mode == "RGBA"


def test_un_message_d_erreur_ordinaire_passe_tel_quel():
    assert worker_error_message(ValueError("autre")) == "autre"


# --- Réglages ---

def test_facture_tva_masquee_et_type_reglable(tmp_path):
    from anonymator.ui.settings_screen import _TYPES
    assert "VAT" in _TYPES
    res = anonymize_file(EX / "facture_tva_demo.txt", FakeNer({}), _ref(),
                         tmp_path, WHEN)
    out = res.output_path.read_text(encoding="utf-8")
    assert "987 654 324" not in out and "[TVA]" in out


@pytest.mark.parametrize("nom", ["preferences_abimees_demo.json",
                                 "regles_abimees_demo.json"])
def test_reglages_abimes_mis_de_cote(tmp_path, nom):
    import json
    from anonymator.ui.preferences import Preferences
    from anonymator.user_rules import UserRules
    with pytest.raises(json.JSONDecodeError):
        json.loads((EX / nom).read_text(encoding="utf-8"))
    cible = tmp_path / nom
    cible.write_bytes((EX / nom).read_bytes())
    if nom.startswith("preferences"):
        assert Preferences.load(cible).set_aside is not None
    else:
        assert UserRules.load(cible).set_aside is not None


# --- Faux positifs (spécification fonctionnelle) ---

# Ce que le modèle réel prenait à tort pour une personne ou une organisation
# dans le document d'origine, plus les vraies données de l'exemple.
_FAUX = {"Il": "PERSON", "Le chef de plaine": "PERSON", "chef de plaine": "PERSON",
         "adhérent": "PERSON", "Rédacteur": "PERSON", "Utilisateur": "PERSON",
         "Table des matières": "ORG"}
_VRAIS = {"Delphine Salvatore": "PERSON", "Ateliers Tanguy EURL": "ORG",
          "Pierre\nMarchand": "PERSON"}
_SPEC = EX / "FS_Ateliers_Tanguy_EURL_plan_de_recolte_demo.docx"


def test_la_specification_ne_signale_que_les_vraies_donnees(tmp_path):
    res = anonymize_file(_SPEC, FakeNer({**_FAUX, **_VRAIS}), _ref(), tmp_path, WHEN)
    trouves = {(r["type"], r["original"]) for r in res.report.to_rows()
               if r["type"] != "META"}
    assert trouves == {
        ("PERSON", "Delphine Salvatore"), ("ORG", "Ateliers Tanguy EURL"),
        ("PERSON", "Pierre\nMarchand"), ("LOGIN", "d.salvatore44"),
        ("PASSWORD", "Rec0lte!2026"), ("PHONE", "05 32 14 79 60"),
        ("EMAIL", "delphine.salvatore@ateliers-tanguy-demo.fr")}
    restes = _restes(res.output_path, ["Salvatore", "Marchand", "Rec0lte"])
    assert restes == {}
    # Le sommaire garde ses liens vers les titres.
    assert _restes(res.output_path, ["_Toc195523710"])

