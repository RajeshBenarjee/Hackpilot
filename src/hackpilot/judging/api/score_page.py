"""The judge's scoring page (plain HTML form; the link's token is the credential)."""

from html import escape

from hackpilot.judging.domain import CRITERIA, SCORE_MAX, SCORE_MIN

STYLE = (
    "body{font-family:system-ui,sans-serif;max-width:32rem;margin:2rem auto;padding:0 1rem}"
    "label{display:block;margin:.8rem 0 .2rem}input,textarea{width:100%;padding:.4rem}"
    "button{margin-top:1rem;padding:.6rem 1.2rem}"
)


def score_form(token: str, judge: str, team: str, track: str) -> str:
    fields = "".join(
        f'<label for="{c}">{c.title()} ({SCORE_MIN}-{SCORE_MAX})</label>'
        f'<input id="{c}" name="{c}" type="number" min="{SCORE_MIN}" max="{SCORE_MAX}" required>'
        for c in CRITERIA
    )
    return (
        f"<!doctype html><html><head><meta charset='utf-8'><title>Score {escape(team)}</title>"
        f"<meta name='viewport' content='width=device-width'><style>{STYLE}</style></head><body>"
        f"<h1>{escape(team)}</h1><p>{escape(track)} · judged by {escape(judge)}</p>"
        f"<form method='post' action='/judging/score/{escape(token)}'>{fields}"
        "<label for='comment'>Comment (optional)</label>"
        "<textarea id='comment' name='comment' rows='3' maxlength='500'></textarea>"
        "<button type='submit'>Submit score</button></form>"
        "<p><small>This link works once.</small></p></body></html>"
    )


def message(title: str, text: str) -> str:
    return (
        f"<!doctype html><html><head><meta charset='utf-8'><title>{escape(title)}</title>"
        f"<style>{STYLE}</style></head><body><h1>{escape(title)}</h1>"
        f"<p>{escape(text)}</p></body></html>"
    )
