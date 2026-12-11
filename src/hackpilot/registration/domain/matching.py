"""Standardise free text against a canonical list (exact/alias first, then fuzzy)."""

import re
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from hackpilot.registration.domain.entities import CatalogEntry

_NON_WORD = re.compile(r"[^\w]+")


def match_key(text: str) -> str:
    """Lowercase, punctuation -> space, collapsed."""
    return " ".join(_NON_WORD.sub(" ", text.casefold()).split())


@dataclass(frozen=True, slots=True)
class Match:
    entry: CatalogEntry
    score: float
    exact: bool


class CanonicalMatcher:
    """``match("Osmania Univ")`` -> the "Osmania University" entry, or ``None``.

    ``threshold`` is a rapidfuzz ``ratio`` score (0-100): plain edit similarity,
    so typos match but unrelated names sharing a word ("... University") do not
    (WRatio's partial matching mapped "Stanford University" to a catalog college).
    Abbreviations belong in the catalog's aliases. ``fuzzy=False`` allows only
    exact name/alias matches (case and punctuation ignored).
    """

    def __init__(
        self, entries: tuple[CatalogEntry, ...], threshold: int = 85, *, fuzzy: bool = True
    ) -> None:
        self._threshold = threshold
        self._fuzzy = fuzzy
        self._by_key: dict[str, CatalogEntry] = {}
        for entry in entries:
            for spelling in (entry.name, *entry.aliases):
                self._by_key.setdefault(match_key(spelling), entry)
        self._keys = list(self._by_key)

    def match(self, text: str) -> Match | None:
        key = match_key(text)
        if not key:
            return None
        if key in self._by_key:
            return Match(self._by_key[key], 100.0, exact=True)
        if not self._fuzzy or not self._keys:
            return None
        best = process.extractOne(key, self._keys, scorer=fuzz.ratio, score_cutoff=self._threshold)
        if best is None:
            return None
        choice, score, _ = best
        return Match(self._by_key[choice], float(score), exact=False)
