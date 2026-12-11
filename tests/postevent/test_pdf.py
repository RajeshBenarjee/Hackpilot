"""Certificates and the report render Indic names with the bundled Noto fonts."""

from pathlib import Path

from hackpilot.core.paths import FONTS_DIR
from hackpilot.postevent.adapters.pdf import FONTS, FpdfCertificate, FpdfReport, latin1
from hackpilot.postevent.domain import Recipient


def recipient(name: str, award: str = "") -> Recipient:
    return Recipient("P1", name, "p@example.org", "T1", "Null Crew", "AI/ML", "X", award)


def test_fonts_are_bundled_with_their_licence() -> None:
    for styles in FONTS.values():
        for file in styles.values():
            assert (FONTS_DIR / file).read_bytes()[:4] == b"\x00\x01\x00\x00", file
    assert "SIL Open Font License" in (FONTS_DIR / "OFL.txt").read_text(encoding="utf-8")


def test_indic_names_embed_their_script_fonts_and_render_reproducibly(tmp_path: Path) -> None:
    renderer = FpdfCertificate("HackPilot", "20-21 Dec 2026", "Organizers — HackPilot")
    telugu = renderer.render(recipient("రాజేష్ బెనర్జీ", "Winner"), tmp_path / "te.pdf")
    hindi = renderer.render(recipient("प्रिया शर्मा"), tmp_path / "hi.pdf")
    again = renderer.render(recipient("రాజేష్ బెనర్జీ", "Winner"), tmp_path / "te2.pdf")
    assert telugu.read_bytes() == again.read_bytes()
    # Subset fonts: the name is set in bold, so the bold script font carries its glyphs.
    assert b"+NotoSansTeluguBold" in telugu.read_bytes()
    assert b"+NotoSansDevanagariBold" in hindi.read_bytes()
    assert len(telugu.read_bytes()) < 100_000  # subsets, not whole fonts


def test_report_uses_unicode_fonts(tmp_path: Path) -> None:
    markdown = "# Report — final\n\n## Winners\n\n| Team | Lead |\n|---|---|\n| A | రాజేష్ |\n"
    path = FpdfReport().render(markdown, tmp_path / "r.pdf")
    assert b"NotoSansTelugu" in path.read_bytes()


def test_without_fonts_falls_back_to_latin1_helvetica(tmp_path: Path) -> None:
    empty = tmp_path / "no-fonts"
    cert = FpdfCertificate("E", "D", "S", fonts_dir=empty).render(
        recipient("प्रिया “Priya”"), tmp_path / "c.pdf"
    )
    report = FpdfReport(fonts_dir=empty).render(
        "# R\n\n| a |\n|---|\n| प्रिया |\n", tmp_path / "r.pdf"
    )
    for path in (cert, report):
        data = path.read_bytes()
        assert b"Helvetica" in data and b"Noto" not in data
    assert latin1("प्रिया “Priya” — ok…") == '?????? "Priya" - ok...'
