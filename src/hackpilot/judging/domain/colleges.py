"""One spelling per college before conflict-of-interest checks.

Judges type their college freely ("IIT-H", "Indian Inst of Tech Hyderabad"); teams
carry the name registration cleaned. Both go through the same catalog matcher as
registration (aliases, abbreviations, ``token_sort_ratio`` with the distinctive-words
guard), so "IIT-H" and "IIT Hyderabad" are the same college, while "IIIT Hyderabad"
stays a different one. Names the catalog does not know are compared by their
normalised key (case and punctuation ignored).
"""

from hackpilot.core.matching import CanonicalMatcher, match_key


class CollegeNames:
    def __init__(self, matcher: CanonicalMatcher | None = None) -> None:
        self._matcher = matcher

    def canonical(self, text: str) -> str:
        if not text.strip():
            return ""
        found = self._matcher.match(text) if self._matcher else None
        return found.entry.name if found else match_key(text)

    def same(self, a: str, b: str) -> bool:
        first = self.canonical(a)
        return bool(first) and first.casefold() == self.canonical(b).casefold()
