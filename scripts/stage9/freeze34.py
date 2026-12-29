"""Rebuild the two archived DRC receipts from the original S33 evidence. No uploaded scripts are run."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from replay_muse33 import run


def freeze(sent, returned):
    audit = run(sent, returned)
    records = {}
    with zipfile.ZipFile(sent) as delivery, zipfile.ZipFile(returned) as evidence:
        for name, case in audit["cases"].items():
            version = case["versions"][-1]
            def digest(member):
                return hashlib.sha256(evidence.read(name + "/" + member)).hexdigest()
            with delivery.open("cases/" + version["file"]) as raw, zipfile.ZipFile(raw) as project:
                members = {k: hashlib.sha256(project.read(k)).hexdigest() for k in project.namelist()}
            records[version["file"]] = dict(
                members=members, date="2026-12-24", eda="4.1.128", archiveSHA256=audit["returnedSHA256"],
                folder=name, workbenchSHA256=version["sha256"], afterSHA256=digest("after.epro2"),
                schematicIssues=case["schematicIssues"], schematicSHA256=digest("schematic-drc.pdf"),
                rounds=[dict(time=t, checks=case["pcbChecksPerRound"], issues=case["pcbIssues"][i],
                             airwires=case["airwires"][i], sha256=digest(f"drc{i+1}.pdf"))
                        for i,t in enumerate(case["times"])])
    return (json.dumps(records, sort_keys=True, indent=2) + "\n").encode()


if __name__ == "__main__":
    data = freeze(*map(Path, sys.argv[1:3]))
    out = Path(sys.argv[3])
    if out.exists() and data != out.read_bytes():
        raise SystemExit("Existing receipt differs. Refusing to overwrite.")
    if not out.exists():
        out.write_bytes(data)
    print(hashlib.sha256(data).hexdigest())
