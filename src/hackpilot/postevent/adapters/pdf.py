"""PDF output with fpdf2: certificates and the final report.

Text is set in Noto Sans with Noto Sans Telugu and Noto Sans Devanagari as fallback
fonts (``data/fonts``, SIL Open Font License), shaped by HarfBuzz (``uharfbuzz``), so
names such as "రాజేష్" or "प्रिया" render with correct conjuncts and vowel signs. If the
font folder is missing, the built-in Helvetica is used and text outside Latin-1 is
replaced."""

from datetime import UTC, datetime
from pathlib import Path

from fpdf import FPDF

from hackpilot.core.paths import FONTS_DIR
from hackpilot.postevent.domain import Recipient
from hackpilot.postevent.ports import CertificateRenderer, ReportRenderer

# Fixed PDF metadata date: the same input gives byte-identical files.
PDF_DATE = datetime(2026, 1, 1, tzinfo=UTC)

MAIN_FONT = "NotoSans"
# family -> {style: file}; the first is the main font, the others are fallbacks.
FONTS = {
    MAIN_FONT: {"": "NotoSans-Regular.ttf", "B": "NotoSans-Bold.ttf", "I": "NotoSans-Italic.ttf"},
    "NotoSansTelugu": {"": "NotoSansTelugu-Regular.ttf", "B": "NotoSansTelugu-Bold.ttf"},
    "NotoSansDevanagari": {
        "": "NotoSansDevanagari-Regular.ttf",
        "B": "NotoSansDevanagari-Bold.ttf",
    },
}
# Unicode block of each fallback font: it is loaded only when the text needs it
# (parsing a font is the slow part of rendering).
SCRIPTS = {"NotoSansTelugu": (0x0C00, 0x0C7F), "NotoSansDevanagari": (0x0900, 0x097F)}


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


class _Typesetter:
    """Sets up a document's fonts; ``text()`` prepares a string for it."""

    def __init__(self, fonts_dir: Path) -> None:
        self._dir = fonts_dir
        self.unicode = all(
            (fonts_dir / file).is_file() for styles in FONTS.values() for file in styles.values()
        )

    @property
    def family(self) -> str:
        return MAIN_FONT if self.unicode else "Helvetica"

    def new(self, text: str, *, landscape: bool = False) -> FPDF:
        """A document whose fonts cover ``text`` (all the text it will hold)."""
        pdf = FPDF(orientation="L" if landscape else "P", format="A4")
        pdf.set_creation_date(PDF_DATE)
        if self.unicode:
            used = {ord(c) for c in text}
            fallbacks = [
                family
                for family, (low, high) in SCRIPTS.items()
                if any(low <= code <= high for code in used)
            ]
            for family in [MAIN_FONT, *fallbacks]:
                for style, file in FONTS[family].items():
                    pdf.add_font(family, style, str(self._dir / file))
            if fallbacks:
                pdf.set_fallback_fonts(fallbacks, exact_match=False)
            pdf.set_text_shaping(True)
        return pdf

    def text(self, value: str) -> str:
        return value if self.unicode else latin1(value)


class FpdfCertificate(CertificateRenderer):
    def __init__(
        self, event: str, dates: str, signatory: str, *, fonts_dir: Path = FONTS_DIR
    ) -> None:
        self._event = event
        self._dates = dates
        self._signatory = signatory
        self._type = _Typesetter(fonts_dir)

    def render(self, recipient: Recipient, path: Path) -> Path:
        t = self._type
        pdf = t.new(
            " ".join(
                (
                    recipient.name,
                    recipient.team_name,
                    recipient.track,
                    self._event,
                    self._dates,
                    self._signatory,
                )
            ),
            landscape=True,
        )
        pdf.set_auto_page_break(False)
        pdf.add_page()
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
        pdf.set_font(t.family, "B", 30)
        pdf.set_text_color(31, 78, 121)
        pdf.cell(0, 14, t.text(title), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(t.family, "", 14)
        pdf.set_text_color(60, 60, 60)
        pdf.cell(0, 14, "This certifies that", align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(t.family, "B", 26)
        pdf.set_text_color(20, 20, 20)
        pdf.cell(
            0, 16, t.text(recipient.name or "Participant"), align="C", new_x="LMARGIN", new_y="NEXT"
        )
        pdf.set_font(t.family, "", 14)
        pdf.set_text_color(60, 60, 60)
        what = (
            f"was awarded {recipient.award} with team {recipient.team_name}"
            if recipient.achievement
            else f"took part with team {recipient.team_name} in the {recipient.track} track"
        )
        pdf.multi_cell(0, 9, t.text(f"{what}\nat {self._event}, {self._dates}."), align="C")
        pdf.set_y(160)
        pdf.set_font(t.family, "I", 12)
        pdf.cell(0, 8, t.text(self._signatory), align="C", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font(t.family, "", 9)
        pdf.cell(0, 6, f"Certificate ID {recipient.participant_id}", align="C")
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf.output(str(path))
        return path


class FpdfReport(ReportRenderer):
    """Renders the report Markdown subset we write: headings, paragraphs, bullets, tables."""

    def __init__(self, *, fonts_dir: Path = FONTS_DIR) -> None:
        self._type = _Typesetter(fonts_dir)

    def render(self, markdown: str, path: Path) -> Path:
        t = self._type
        pdf = t.new(markdown)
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
                self._table(pdf, table, t)
                table = []
            if line.startswith("# "):
                pdf.set_font(t.family, "B", 18)
                pdf.multi_cell(0, 10, t.text(line[2:]), new_x="LMARGIN", new_y="NEXT")
            elif line.startswith("## "):
                pdf.ln(3)
                pdf.set_font(t.family, "B", 14)
                pdf.multi_cell(0, 8, t.text(line[3:]), new_x="LMARGIN", new_y="NEXT")
            elif line.strip():
                pdf.set_font(t.family, "", 10)
                text = line.replace("_", "")
                pdf.multi_cell(0, 6, t.text(text), new_x="LMARGIN", new_y="NEXT")
            else:
                pdf.ln(2)
        path.parent.mkdir(parents=True, exist_ok=True)
        pdf.output(str(path))
        return path

    @staticmethod
    def _table(pdf: FPDF, rows: list[list[str]], t: _Typesetter) -> None:
        pdf.set_font(t.family, "", 8)
        with pdf.table(first_row_as_headings=True, line_height=5) as grid:
            for cells in rows:
                row = grid.row()
                for cell in cells:
                    row.cell(t.text(cell))
