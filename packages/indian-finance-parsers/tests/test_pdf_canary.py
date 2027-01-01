"""Canary for pdfplumber drift: build a real PDF with the SBI Card layout (synthetic values, generated at test time, so
no PDF is committed) and parse it end to end. Catches a pdfplumber change in how words and positions are extracted;
it can't catch layout changes in real bank PDFs."""
import json
from pathlib import Path

from fpdf import FPDF
from indian_finance_parsers.importers import sbi_card

WORDS = json.loads((Path(__file__).parent / "fixtures" / "sbi_card_words.json").read_text())


def test_sbi_card_pdf_parses_like_its_extracted_words(tmp_path):
    pdf = FPDF(unit="pt", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    for w in WORDS:
        pdf.text(w["x0"], w["top"] + 7, w["text"].replace("₹", "Rs"))  # baseline sits below the word's top
    path = tmp_path / "Transaction_history.pdf"
    pdf.output(str(path))
    expected = sorted(sbi_card.rows_from_words(WORDS), key=lambda t: t.date)
    assert sbi_card.parse(path) == expected and expected
    report = sbi_card.parse_with_report(path)
    assert report.coverage == "page_text_checked" and list(report.records) == expected


def test_coverage_detects_extra_unreadable_page(tmp_path):
    pdf = FPDF(unit="pt", format="A4")
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    for word in WORDS:
        pdf.text(word["x0"], word["top"] + 7, word["text"].replace("₹", "Rs"))
    path = tmp_path / "example.pdf"
    pdf.add_page()
    pdf.output(str(path))
    result = sbi_card.parse_with_report(path)
    assert not result.records and result.pages == 2
    assert result.issues[0].page == 2 and result.issues[0].code == "unreadable_page"


def test_dated_money_lines_in_excess_block_publication(tmp_path):
    from indian_finance_parsers._coverage import statement_pdf

    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    pdf.text(10, 10, "01/01/2026 Test 10.00")
    pdf.text(10, 20, "02/01/2026 Example 40.00")
    path = tmp_path / "test.pdf"
    pdf.output(str(path))
    result = statement_pdf(lambda _: [object()], path)
    assert result.coverage == "failed" and not result.records
    assert result.expected == 2 and result.issues[0].code == "excess_dated_lines"
