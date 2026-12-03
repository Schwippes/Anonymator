"""Pseudonymes numérotés dans les fichiers : une copie du référentiel munie de
l'étiqueteur suffit, chaque écrivain passe par `ref.tag_entity`."""
from datetime import datetime

import openpyxl
from docx import Document

from anonymator.files.anonymize_file import anonymize_file
from anonymator.ner import FakeNer
from anonymator.pseudonyms import PseudonymTable, PseudonymTagger
from anonymator.referential import Referential

WHEN = datetime(2026, 12, 3, 21, 0, 0)
NER = FakeNer({"Claire Martin": "PERSON", "Hugo Dupont": "PERSON"})


def _ref():
    base = Referential.load_default()
    table = PseudonymTable(base)
    return base.with_tagger(PseudonymTagger(table)), table


def test_sans_etiqueteur_rien_ne_change():
    ref = Referential.load_default()
    assert ref.tagger is None
    assert ref.with_user_rules(ref.user_rules).tagger is None


def test_txt_numerote_dans_l_ordre_du_texte(tmp_path):
    src = tmp_path / "note.txt"
    src.write_text("Claire Martin écrit à Hugo Dupont. Hugo Dupont répond à Claire Martin.",
                   encoding="utf-8")
    ref, table = _ref()
    res = anonymize_file(src, NER, ref, tmp_path, WHEN)
    assert res.output_path.read_text(encoding="utf-8") == (
        "[PERSONNE_1] écrit à [PERSONNE_2]. [PERSONNE_2] répond à [PERSONNE_1].")
    assert table.restore("[PERSONNE_2]").text == "Hugo Dupont"


def test_csv_meme_numero_d_une_cellule_a_l_autre(tmp_path):
    src = tmp_path / "contacts.csv"
    src.write_text("nom;note\nClaire Martin;voir Hugo Dupont\nHugo Dupont;voir Claire Martin\n",
                   encoding="utf-8")
    ref, _ = _ref()
    res = anonymize_file(src, NER, ref, tmp_path, WHEN)
    out = res.output_path.read_text(encoding="utf-8")
    assert "[PERSONNE_1];voir [PERSONNE_2]" in out
    assert "[PERSONNE_2];voir [PERSONNE_1]" in out


def test_docx_numerote_et_garde_la_mise_en_forme(tmp_path):
    src = tmp_path / "cr.docx"
    d = Document()
    p = d.add_paragraph()
    run = p.add_run("Claire Martin"); run.bold = True
    p.add_run(" rencontre Hugo Dupont puis Claire Martin.")
    d.save(src)
    ref, _ = _ref()
    res = anonymize_file(src, NER, ref, tmp_path, WHEN)
    out = Document(str(res.output_path)).paragraphs[0]
    assert out.text == "[PERSONNE_1] rencontre [PERSONNE_2] puis [PERSONNE_1]."
    assert out.runs[0].bold


def test_xlsx_numerote(tmp_path):
    src = tmp_path / "suivi.xlsx"
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["Commentaire"])
    ws.append(["Hugo Dupont relance Claire Martin"])
    ws.append(["Claire Martin a répondu"])
    wb.save(src)
    ref, _ = _ref()
    res = anonymize_file(src, NER, ref, tmp_path, WHEN)
    ws = openpyxl.load_workbook(res.output_path).active
    assert ws["A2"].value == "[PERSONNE_1] relance [PERSONNE_2]"
    assert ws["A3"].value == "[PERSONNE_2] a répondu"


def test_rapport_d_audit_montre_le_pseudonyme(tmp_path):
    src = tmp_path / "note.txt"
    src.write_text("Claire Martin", encoding="utf-8")
    ref, _ = _ref()
    res = anonymize_file(src, NER, ref, tmp_path, WHEN)
    assert res.report._entries[("PERSON", "Claire Martin")]["tag"] == "[PERSONNE_1]"
