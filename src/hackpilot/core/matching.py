"""Standardise free text against a canonical list (exact/alias first, then fuzzy)."""

import re
from collections.abc import Mapping
from dataclasses import dataclass

from rapidfuzz import fuzz, process

from hackpilot.core.catalog import CatalogEntry

_NON_WORD = re.compile(r"[^\w]+")
_INITIALISM = re.compile(r"\b(?:\w\.){2,}\w?\.?")  # C.B.I.T / B.I.T.S.

# Words that say *what kind* of place something is, not *which* one. Two names that
# differ only outside these words ("ABC Engineering College" / "XYZ Engineering
# College") are different places, however similar the whole strings look.
# Deliberately absent: indian, national, international, information ... (they tell
# "Indian Institute of Technology" apart from "Hyderabad Institute of Technology").
GENERIC_WORDS = frozenset(
    {
        "and",
        "at",
        "campus",
        "college",
        "engineering",
        "for",
        "in",
        "institute",
        "of",
        "school",
        "science",
        "sciences",
        "technological",
        "technology",
        "the",
        "university",
        "junction",
        "station",
        "railway",
        "bus",
        "stand",
        "terminal",
    }
)
_GENERIC_TYPO_SCORE = 85  # "colege" / "univercity" still count as generic words
_DISTINCTIVE_SCORE = 80  # the words that identify the place must agree this well


def match_key(text: str) -> str:
    """Lowercase, punctuation -> space, collapsed."""
    return " ".join(_NON_WORD.sub(" ", text.casefold()).split())


@dataclass(frozen=True, slots=True)
class Match:
    entry: CatalogEntry
    score: float
    exact: bool


def _is_generic(token: str) -> bool:
    if token in GENERIC_WORDS:
        return True
    return len(token) >= 5 and any(
        fuzz.ratio(token, word) >= _GENERIC_TYPO_SCORE for word in GENERIC_WORDS if len(word) >= 5
    )


def distinctive(key: str) -> str:
    """The words of ``key`` that identify the place (generic words and their typos removed)."""
    return " ".join(sorted(t for t in key.split() if not _is_generic(t)))


class CanonicalMatcher:
    """``match("Osmania Univ")`` -> the "Osmania University" entry, or ``None``.

    1. Abbreviations are expanded word by word (``univ`` -> ``university``, from
       ``data/catalogs/abbreviations.csv``) in the input and in every catalog
       spelling; then an exact name/alias match wins, also with spaces ignored
       ("IIT-H" -> alias "IITH").
    2. Otherwise rapidfuzz ``token_sort_ratio`` (word order ignored, typos
       tolerated) must reach ``threshold`` (0-100), **and** the distinctive words
       must agree too: "Stanford University" is not "Osmania University", and
       "Hyderabad Institute of Technology" is not IIT Hyderabad.

    ``fuzzy=False`` allows only exact name/alias matches (case and punctuation ignored).
    """

    def __init__(
        self,
        entries: tuple[CatalogEntry, ...],
        threshold: int = 85,
        *,
        fuzzy: bool = True,
        abbreviations: Mapping[str, str] | None = None,
    ) -> None:
        self._threshold = threshold
        self._fuzzy = fuzzy
        self._abbreviations = {
            match_key(short): match_key(full)
            for short, full in (abbreviations or {}).items()
            if match_key(short) and match_key(full)
        }
        self._by_key: dict[str, CatalogEntry] = {}
        for entry in entries:
            for spelling in (entry.name, *entry.aliases):
                key = self.key(spelling)
                if key:
                    self._by_key.setdefault(key, entry)
        self._keys = list(self._by_key)
        # Spaces removed: "IIT-H" (key "iit h") finds the alias "IITH". Only unambiguous
        # compact spellings are kept.
        compact: dict[str, set[str]] = {}
        for key, entry in self._by_key.items():
            compact.setdefault(key.replace(" ", ""), set()).add(entry.name)
        self._by_compact = {
            c: next(e for k, e in self._by_key.items() if k.replace(" ", "") == c)
            for c, names in compact.items()
            if len(names) == 1
        }

    def key(self, text: str) -> str:
        """``match_key`` with initialisms joined (C.B.I.T -> cbit) and abbreviations expanded."""
        joined = _INITIALISM.sub(lambda m: m.group(0).replace(".", ""), text)
        return " ".join(self._abbreviations.get(t, t) for t in match_key(joined).split())

    def match(self, text: str) -> Match | None:
        key = self.key(text)
        if not key:
            return None
        if key in self._by_key:
            return Match(self._by_key[key], 100.0, exact=True)
        if (entry := self._by_compact.get(key.replace(" ", ""))) is not None:
            return Match(entry, 100.0, exact=True)
        if not self._fuzzy or not self._keys:
            return None
        candidates = process.extract(
            key,
            self._keys,
            scorer=fuzz.token_sort_ratio,
            score_cutoff=self._threshold,
            limit=5,
        )
        mine = distinctive(key)
        for choice, score, _ in candidates:  # best first
            theirs = distinctive(choice)
            if mine == theirs or (
                mine and theirs and fuzz.token_sort_ratio(mine, theirs) >= _DISTINCTIVE_SCORE
            ):
                return Match(self._by_key[choice], float(score), exact=False)
        return None
