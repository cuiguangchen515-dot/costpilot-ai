"""Read-only historical evidence. Never infer acceptance from a project title or a spec."""
import hashlib
import io
import json
from pathlib import Path
import zipfile

REGISTRY = Path(__file__).with_name("receipts34.json")
PIN = "02bd7882fe7679d4e3e6d9a9d9758e9234ed30ddc83a4e31dd482a73c86fe5e7"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def native(raw, name):
    pending = dict(status="PENDING", runNow=False, release=False)
    try:
        data = REGISTRY.read_bytes().replace(b"\r\n", b"\n")
        if sha(data) != PIN:
            return dict(pending, reason="REGISTRY_CHANGED")
        record = json.loads(data).get(name)
        if not record:
            return dict(pending, reason="NO_RECEIPT")
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            members = record["members"]
            if sorted(z.namelist()) != sorted(members) or any(
                i.file_size > 3000000 or sha(z.read(i)) != members[i.filename] for i in z.infolist()
            ):
                return dict(pending, reason="CONTENT_CHANGED")
        return dict(status="ARCHIVED_MATCH", runNow=False, release=False, evidence=record,
                    exactDownload=sha(raw) == record["workbenchSHA256"])
    except (OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile):
        return dict(pending, reason="UNREADABLE")
