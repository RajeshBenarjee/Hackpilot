"""Parse an uploaded CSV of registrations into raw rows (kept untouched)."""

import csv
import hashlib
import io
import json
from collections import Counter
from collections.abc import Iterable, Mapping

from hackpilot.registration.domain.entities import RawRegistration
from hackpilot.registration.domain.exceptions import RegistrationDomainError


class UploadError(RegistrationDomainError, ValueError):
    """The upload is not a CSV with a header row."""


def content_ids(prefix: str, records: Iterable[Mapping[str, str]]) -> list[str]:
    """Raw ids from row *content* (non-empty cells), not position.

    Re-reading a re-sorted form tab or re-uploading a file gives the same ids, so
    nothing is stored twice. Identical rows get ``#2``, ``#3``... in the hash.
    """
    seen: Counter[str] = Counter()
    ids: list[str] = []
    for data in records:
        cells = {k.strip(): v.strip() for k, v in data.items() if k.strip() and v.strip()}
        body = json.dumps(cells, sort_keys=True, ensure_ascii=False)
        seen[body] += 1
        ids.append(f"{prefix}-" + hashlib.sha1(f"{body}#{seen[body]}".encode()).hexdigest()[:12])
    return ids


def parse_upload(text: str, received_at: str) -> list[RawRegistration]:
    """Each row's id is a hash of its content (plus its repeat count), so uploading
    the same file twice adds nothing."""
    content = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames or not any(h and h.strip() for h in reader.fieldnames):
        raise UploadError("The CSV has no header row")
    datas: list[dict[str, str]] = []
    for record in reader:
        data = {
            (k or "").strip(): (v or "").strip()
            for k, v in record.items()
            if k is not None and (k or "").strip() and isinstance(v, str)
        }
        if not any(data.values()):
            continue
        datas.append(data)
    ids = content_ids("U", datas)
    return [RawRegistration(i, "upload", received_at, d) for i, d in zip(ids, datas, strict=True)]
