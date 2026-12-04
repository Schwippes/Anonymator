"""Fuites relevées par la revue de l'écran Fichier (décembre 2026).

Chaque test part d'un fichier piégé et vérifie que la donnée ne ressort plus
en clair, nulle part dans l'archive produite."""
import zipfile
from datetime import datetime

import openpyxl
import pytest
from docx import Document
from docx.oxml import parse_xml
from openpyxl.packaging.custom import StringProperty
from openpyxl.worksheet.table import Table
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

from anonymator.core.file_review_session import FileReviewSession
from anonymator.core.tabular_review_session import MASK
from anonymator.files.anonymize_file import (anonymize_file, csv_column_plans,
                                             scan_csv)
from anonymator.files.csv_io import CsvDocument
from anonymator.files.encoding import (UnreadableText, decode_text,
                                       detect_encoding)
from anonymator.files.ooxml import xml_parts
from anonymator.ner import FakeNer
from anonymator.referential import Referential
from anonymator.report.audit import AuditReport

WHEN = datetime(2026, 12, 4, 9, 0, 0)
MAIL = "claire.martin@exemple.fr"
NOM = "Claire Martin"


@pytest.fixture
def ref():
    return Referential.load_default()


@pytest.fixture
def ner():
    return FakeNer({NOM: "PERSON"})


def _leaks(path, *needles):
    """Parties de l'archive qui contiennent encore l'une des valeurs."""
    with zipfile.ZipFile(path) as z:
        return sorted(n for n in z.namelist()
                      if any(x.encode() in z.read(n) for x in needles))


# --- encodage -----------------------------------------------------------

@pytest.mark.parametrize("codec", ["utf-16", "utf-16-le", "utf-16-be", "utf-32"])
def test_utf16_text_is_decoded(codec):
    data = f"Nom\tMail\n{NOM}\t{MAIL}\n".encode(codec)
    text, enc = decode_text(data)
    assert MAIL in text and "\x00" not in text
    assert text.encode(enc).decode(enc) == text


def test_cp1252_and_utf8_unchanged():
    assert detect_encoding("Société".encode("cp1252")) == "cp1252"
    assert detect_encoding("Société".encode("utf-8")) == "utf-8"


def test_nul_bytes_are_refused():
    with pytest.raises(UnreadableText):
        decode_text(b"PK\x03\x04\x00\x00binaire\x00\x01")


@pytest.mark.parametrize("name", ["export.txt", "export.csv"])
def test_utf16_export_is_anonymized(tmp_path, ref, ner, name):
    """Export Excel « Texte Unicode » : relu en cp1252, il ressortait intact
    avec « 0 détection »."""
    src = tmp_path / name
    src.write_bytes(f"Nom\tMail\tMontant\n{NOM}\t{MAIL}\t12\n"
                    f"Paul Durand\tpaul.durand@exemple.fr\t13\n".encode("utf-16"))
    result = anonymize_file(src, ner, ref, tmp_path, WHEN)
    out = result.output_path.read_bytes().decode("utf-16")
    assert MAIL not in out and "[EMAIL]" in out
    assert result.report.to_rows()


# --- docx ---------------------------------------------------------------

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def test_docx_table_row_inside_content_control(tmp_path, ref, ner):
    doc = Document()
    table = doc.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Intitulé"
    table._tbl.append(parse_xml(
        f'<w:sdt {_W}><w:sdtContent><w:tr><w:tc><w:p><w:r>'
        f'<w:t>{MAIL}</w:t></w:r></w:p></w:tc></w:tr></w:sdtContent></w:sdt>'))
    row = table._tbl.tr_lst[0]
    row.append(parse_xml(
        f'<w:sdt {_W}><w:sdtContent><w:tc><w:p><w:r>'
        f'<w:t>joindre {MAIL}</w:t></w:r></w:p></w:tc></w:sdtContent></w:sdt>'))
    doc.save(tmp_path / "f.docx")
    result = anonymize_file(tmp_path / "f.docx", ner, ref, tmp_path, WHEN)
    assert _leaks(result.output_path, MAIL) == []


def test_docx_alt_text_and_reviewer_user_id(tmp_path, ref, ner):
    doc = Document()
    doc.add_paragraph("Rien.")
    doc.save(tmp_path / "f.docx")
    # Texte alternatif d'image et identifiant du relecteur, posés dans l'archive.
    names, data = xml_parts._read_zip(tmp_path / "f.docx")
    data["word/document.xml"] = data["word/document.xml"].replace(
        b"<w:body>",
        b'<w:body><w:p><w:r><w:drawing><wp:inline xmlns:wp="http://schemas.'
        b'openxmlformats.org/drawingml/2006/wordprocessingDrawing"><wp:docPr '
        b'id="1" name="Image 1" descr="Photo de ' + NOM.encode() + b'"/>'
        b'</wp:inline></w:drawing></w:r></w:p>')
    names.append("word/people.xml")
    data["word/people.xml"] = (
        b'<w15:people xmlns:w15="http://schemas.microsoft.com/office/word/'
        b'2012/wordml"><w15:person w15:author="' + NOM.encode() + b'">'
        b'<w15:presenceInfo w15:providerId="AD" w15:userId="' + MAIL.encode()
        + b'"/></w15:person></w15:people>')
    xml_parts._write_zip(tmp_path / "f.docx", names, data)
    report = xml_parts.postprocess_docx(tmp_path / "f.docx", ner, ref,
                                        AuditReport())
    assert _leaks(tmp_path / "f.docx", MAIL, NOM) == []
    assert report.to_rows()


# --- métadonnées communes -------------------------------------------------

def _zip_with(path, parts):
    with zipfile.ZipFile(path, "w") as z:
        for name, text in parts.items():
            z.writestr(name, text)


_CUSTOM = (
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
    'custom-properties" xmlns:vt="http://schemas.openxmlformats.org/'
    'officeDocument/2006/docPropsVTypes"><property fmtid="{D5CDD505-2E9C-101B-'
    '9397-08002B2CF9AE}" pid="2" name="_AuthorEmail"><vt:lpwstr>' + MAIL +
    '</vt:lpwstr></property><property fmtid="{D5CDD505-2E9C-101B-9397-'
    '08002B2CF9AE}" pid="3" name="Version"><vt:i4>3</vt:i4></property>'
    '</Properties>')
_APP = (
    '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/'
    'extended-properties" xmlns:vt="http://schemas.openxmlformats.org/'
    'officeDocument/2006/docPropsVTypes"><TitlesOfParts><vt:vector size="1" '
    'baseType="lpstr"><vt:lpstr>Bilan ' + NOM + '</vt:lpstr></vt:vector>'
    '</TitlesOfParts></Properties>')


def test_custom_and_app_properties_are_purged(tmp_path, ref, ner):
    path = tmp_path / "f.pptx"
    _zip_with(path, {"docProps/custom.xml": _CUSTOM, "docProps/app.xml": _APP})
    xml_parts.postprocess_pptx(path, ner, ref, AuditReport())
    assert _leaks(path, MAIL, NOM) == []
    with zipfile.ZipFile(path) as z:
        assert b"<vt:i4>3</vt:i4>" in z.read("docProps/custom.xml")


# --- pptx ---------------------------------------------------------------

def test_pptx_comments_and_authors(tmp_path, ref, ner):
    path = tmp_path / "f.pptx"
    p = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
    _zip_with(path, {
        "ppt/commentAuthors.xml":
            f'<p:cmAuthorLst {p}><p:cmAuthor id="0" name="{NOM}" initials="CM"'
            f' lastIdx="1" clrIdx="0"/></p:cmAuthorLst>',
        "ppt/comments/comment1.xml":
            f'<p:cmLst {p}><p:cm authorId="0" idx="1"><p:pos x="0" y="0"/>'
            f'<p:text>Appeler {MAIL}</p:text></p:cm></p:cmLst>',
        "ppt/authors.xml":
            '<p188:authorLst xmlns:p188="http://schemas.microsoft.com/office/'
            f'powerpoint/2018/8/main"><p188:author id="{{1}}" name="{NOM}" '
            f'initials="CM" userId="{MAIL}" providerId="AD"/></p188:authorLst>',
    })
    xml_parts.postprocess_pptx(path, ner, ref, AuditReport())
    assert _leaks(path, MAIL, NOM) == []


def test_pptx_thumbnail_is_dropped(tmp_path, ref, ner):
    prs = Presentation()
    prs.slides.add_slide(prs.slide_layouts[0]).shapes.title.text = "Titre"
    prs.save(tmp_path / "f.pptx")
    with zipfile.ZipFile(tmp_path / "f.pptx") as z:
        assert any("thumbnail" in n for n in z.namelist())
    result = anonymize_file(tmp_path / "f.pptx", ner, ref, tmp_path, WHEN)
    with zipfile.ZipFile(result.output_path) as z:
        assert not any("thumbnail" in n for n in z.namelist())
        assert b"thumbnail" not in z.read("_rels/.rels")
    Presentation(str(result.output_path))      # toujours lisible


def test_pptx_chart_labels_and_workbook(tmp_path, ref, ner):
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    data = CategoryChartData()
    data.categories = [MAIL, "autre"]
    data.add_series("Heures", (3, 4))
    slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1),
                           Inches(4), Inches(3), data)
    prs.save(tmp_path / "f.pptx")
    result = anonymize_file(tmp_path / "f.pptx", ner, ref, tmp_path, WHEN)
    assert _leaks(result.output_path, MAIL) == []
    with zipfile.ZipFile(result.output_path) as z:
        assert not any(n.endswith(".xlsx") for n in z.namelist())
    reread = Presentation(str(result.output_path))
    assert reread.slides[0].shapes[0].has_chart


# --- xlsx ---------------------------------------------------------------

def test_xlsx_sheet_title_table_and_custom_props(tmp_path, ref, ner):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = NOM
    ws.append(["Commentaire", "Montant"])
    ws.append(["rien", 3])
    ws.append(["rien", 4])
    other = wb.create_sheet("Synthèse")
    other["A1"] = f"='{NOM}'!B2+1"
    t = wb.create_sheet("T")
    t.append([MAIL, "Montant"])
    t.append(["a", 1])
    t.append(["b", 2])
    t.add_table(Table(displayName="T1", ref="A1:B3"))
    wb.custom_doc_props.append(StringProperty(name="_AuthorEmail", value=MAIL))
    wb.save(tmp_path / "f.xlsx")
    result = anonymize_file(tmp_path / "f.xlsx", ner, ref, tmp_path, WHEN)
    assert _leaks(result.output_path, MAIL, NOM) == []
    out = openpyxl.load_workbook(result.output_path)
    renamed = out.worksheets[0].title
    assert renamed != NOM
    assert out["Synthèse"]["A1"].value == f"='{renamed}'!B2+1"
    table = out["T"].tables["T1"]
    assert table.tableColumns[0].name == out["T"]["A1"].value


def test_xlsx_review_keeps_original_titles_between_saves(tmp_path, ref, ner):
    from anonymator.core.xlsx_review_session import XlsxReviewSession
    from anonymator.files import xlsx_io
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = NOM
    ws.append(["Commentaire", "Montant"])
    ws.append([MAIL, 3])
    wb.save(tmp_path / "f.xlsx")
    session = XlsxReviewSession(
        xlsx_io.scan_workbook(tmp_path / "f.xlsx", ner, ref), ref)
    session.apply_and_save(tmp_path / "a.xlsx")
    assert session.result.workbook.worksheets[0].title == NOM
    session.apply_and_save(tmp_path / "b.xlsx")
    for name in ("a.xlsx", "b.xlsx"):
        assert _leaks(tmp_path / name, MAIL, NOM) == []


# --- arbitrage de colonne ----------------------------------------------------

def test_forced_column_keeps_header_masked(ref, ner):
    rows = [["Compte", NOM, "Montant"]] + [[str(i), "8", "10"] for i in range(3)]
    doc = CsvDocument(rows, ";", "utf-8", True, "\n")
    plans = csv_column_plans(doc)
    session = FileReviewSession(doc, scan_csv(doc, ner, ref, plans), ref,
                                set(plans), plans)
    assert session.masked_document().rows[0][1] == "[PERSONNE]"
    session.set_column_override(1, MASK, "PERSON")
    assert session.masked_document().rows[0][1] == "[PERSONNE]"
    assert session.masked_document().rows[1][1] == "[PERSONNE]"


def test_xlsx_chart_cache_is_masked(tmp_path, ref, ner):
    """Excel recopie le texte des catégories dans le cache du graphique
    (<c:strCache>) : openpyxl le conserve, il sortait en clair."""
    from openpyxl.chart import BarChart, Reference
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in (["Commentaire", "Montant"], [MAIL, 1], ["autre", 2]):
        ws.append(row)
    chart = BarChart()
    chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=3),
                   titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=3))
    ws.add_chart(chart, "D2")
    wb.save(tmp_path / "f.xlsx")
    # Cache tel qu'Excel l'écrit, absent d'un fichier produit par openpyxl.
    names, data = xml_parts._read_zip(tmp_path / "f.xlsx")
    xml = data["xl/charts/chart1.xml"].decode()
    for prefix in ("c:", ""):
        xml = xml.replace(
            f"</{prefix}f></{prefix}strRef>",
            f"</{prefix}f><{prefix}strCache><{prefix}ptCount val=\"2\"/>"
            f"<{prefix}pt idx=\"0\"><{prefix}v>{MAIL}</{prefix}v></{prefix}pt>"
            f"</{prefix}strCache></{prefix}strRef>", 1)
    assert MAIL in xml
    data["xl/charts/chart1.xml"] = xml.encode()
    xml_parts._write_zip(tmp_path / "f.xlsx", names, data)
    result = anonymize_file(tmp_path / "f.xlsx", ner, ref, tmp_path, WHEN)
    assert _leaks(result.output_path, MAIL) == []
    openpyxl.load_workbook(result.output_path)
