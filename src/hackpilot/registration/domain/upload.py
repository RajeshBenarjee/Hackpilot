"""Parse an uploaded CSV of registrations into raw rows (kept untouched)."""

import csv
import hashlib
import io
import json
from collections import Counter

from hackpilot.registration.domain.entities import RawRegistration
from hackpilot.registration.domain.exceptions import RegistrationDomainError


class UploadError(RegistrationDomainError, ValueError):
    """The upload is not a CSV with a header row."""


def parse_upload(text: str, received_at: str) -> list[RawRegistration]:
    """Each row's id is a hash of its content (plus its repeat count), so uploading
    the same file twice adds nothing."""
    content = text.lstrip("\ufeff")
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames or not any(h and h.strip() for h in reader.fieldnames):
        raise UploadError("The CSV has no header row")
    seen: Counter[str] = Counter()
    rows: list[RawRegistration] = []
    for record in reader:
        data = {
            (k or "").strip(): (v or "").strip()
            for k, v in record.items()
            if k is not None and (k or "").strip() and isinstance(v, str)
        }
        if not any(data.values()):
            continue
        body = json.dumps(data, sort_keys=True, ensure_ascii=False)
        seen[body] += 1
        digest = hashlib.sha1(f"{body}#{seen[body]}".encode()).hexdigest()[:12]
        rows.append(RawRegistration(f"U-{digest}", "upload", received_at, data))
    return rows
