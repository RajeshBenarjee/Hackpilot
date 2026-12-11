"""PDF output with fpdf2: certificates and the final report.

The built-in PDF fonts cover Latin-1 only; other characters are replaced (a Unicode
TTF can be configured later for names in Indic scripts)."""

from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF

from hackpilot.postevent.domain import Recipient
from hackpilot.postevent.ports import CertificateRenderer, ReportRenderer

# Fixed PDF metadata date: the same input gives byte-identical files.
PDF_DATE = datetime(2026, 1, 1, tzinfo=UTC)


def latin1(text: str) -> str:
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2019": "'",
        "\u2018": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2026": "...",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    return text.encode("latin-1", "replace").decode("latin-1")


class FpdfCertificate(CertificateRenderer):
    def __init__(self, event: str, dates: str, signatory: str) -> None:
        self._event = event
        self._dates = dates
        self._signatory = signatory

    def render(self, recipient: Recipient, path: Path) -> Path:
        pdf = FPDF(orientation="L", format="A4")
        pdf.set_auto_page_break(False)
        pdf.add_page()
        pdf.set_creation_date(PDF_DATE)
        pdf.set_draw_color(31, 78, 121)
        pdf.set_line_width(2)
        pdf.rect(10, 10, 277, 190)
        pdf.set_line_width(0.5)
        pdf.rect(15, 15, 267, 180)
        title = (
            "Certificate of Achievement"
            if recipient.achievement
            else "Certificate of Participation"
        )
        pdf.set_y(40)
        pdf.set_font("Helvetica", "B", 30)
        pdf.set_text_color(31, 78, 121)
        pdf.cell(0, 14, latin1(title), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 14)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 14, "This certifies that", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "B", 26)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(
            0, 16, latin1(recipient.name or "Participant"), align="C", new_x="LMARGIN", new_y="NEXT"
        )
        pdf.set_font("Helvetica", "", 14)
        pdf.set_text_color(60, 60, 60)
        what = (
            f"was awarded {recipient.award} with team {recipient.team_name}"
            if recipient.achievement
            else f"took part with team {recipient.team_name} in the {recipient.track} track"
        )
        pdf.multi_cell(0, 9, latin1(f"{what}\nat {self._event}, {self._dates}."), align="C")
        pdf.set_y(160)
        pdf.set_font("Helvetica", "I", 12)
        pdf.cell(0, 8, latin1(self._signatory), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(0, 6, f"Certificate ID {recipient.participant_id}", align="C")
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf.output(str(path))
        return path


class FpdfReport(ReportRenderer):
    """Renders the report Markdown subset we write: headings, paragraphs, bullets, tables."""

    def render(self, markdown: str, path: Path) -> Path:
        pdf = FPDF(format="A4")
        pdf.set_creation_date(PDF_DATE)
        pdf.add_page()
        pdf.set_auto_page_break(True, margin=15)
        table: list[list[str]] = []
        for line in [*markdown.splitlines(), ""]:
            if line.startswith("|"):
                cells = [c.strip() for c in line.strip("|").split("|")]
                if not all(set(c) <= {"-", ":"} for c in cells):
                    table.append(cells)
                continue
            if table:
                self._table(pdf, table)
                table = []
            if line.startswith("# "):
                pdf.set_font("Helvetica", "B", 18)
                pdf.multi_cell(0, 10, latin1(line[2:]), new_x="LMARGIN", new_y="NEXT")
            elif line.startswith("## "):
                pdf.ln(3)
                pdf.set_font("Helvetica", "B", 14)
                pdf.multi_cell(0, 8, latin1(line[3:]), new_x="LMARGIN", new_y="NEXT")
            elif line.strip():
                pdf.set_font("Helvetica", "", 10)
                text = line.replace("_", "")
                pdf.multi_cell(0, 6, latin1(text), new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.ln(2)
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf.output(str(path))
        return path

    @staticmethod
    def _table(pdf: FPDF, rows: list[list[str]]) -> None:
        pdf.set_font("Helvetica", "", 8)
        with pdf.table(first_row_as_headings=True, line_height=5) as grid:
            for cells in rows:
                row = grid.row()
                for cell in cells:
                    row.cell(latin1(cell))
