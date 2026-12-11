"""Shared contract for promotion links (written by promotion, read back by registration).

Promotion builds one registration link per post. The channel name travels as
``utm_source``; registration's ``normalize_source`` turns it back into the
``source`` column, so sign-ups can be counted per channel (and per post via
``utm_content``).

Google Forms drop unknown query parameters. To make the UTM values reach the
sheet, the link pre-fills a (hidden-ish) short-answer question with the whole
UTM query: set ``prefill_field`` to that question's ``entry.<id>``.
"""

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Channel names promotion publishes to; registration must map each to itself.
PROMOTION_SOURCES: tuple[str, ...] = ("instagram", "linkedin", "telegram", "whatsapp", "email")


def utm_query(source: str, campaign: str, content: str, medium: str = "social") -> str:
    return urlencode(
        {
            "utm_source": source,
            "utm_medium": medium,
            "utm_campaign": campaign,
            "utm_content": content,
        }
    )


def registration_link(
    form_url: str,
    *,
    source: str,
    campaign: str,
    content: str,
    medium: str = "social",
    prefill_field: str = "",
) -> str:
    """``form_url`` plus UTM tags; with ``prefill_field`` (``entry.123``) the UTM query
    is also pre-filled into that form question (``usp=pp_url``)."""
    parts = urlsplit(form_url)
    query = parse_qsl(parts.query, keep_blank_values=True)
    utm = utm_query(source, campaign, content, medium)
    if prefill_field:
        query += [("usp", "pp_url"), (prefill_field, utm)]
    else:
        query += parse_qsl(utm)
    return urlunsplit(parts._replace(query=urlencode(query)))
