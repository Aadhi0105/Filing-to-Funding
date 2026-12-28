"""Keep a private, checked copy of the UK source files. Safe to run again: it fetches only what is missing.

python3 -m pipelines.archive_uk_evidence <private-folder> <uk_transcripts_private.tgz>
"""

import hashlib
import json
import subprocess
import sys
import tarfile
import time
from importlib.util import find_spec
from pathlib import Path

from pipelines.qualify_uk import CANDIDATE, MAX_SOURCE_BYTES, REVIEW, build_candidate


def wanted(review):
    """Return every reviewed file as name, fingerprint and address. Page transcripts have no address."""
    for report in review["reports"]:
        name = f"{review['issuers'][report['lei']]['ticker']}-{report['period_end'][:4]}"
        source = report["statutory"]
        yield f"{name}.{'zip' if source['format'] == 'tagged' else 'pdf'}", source["sha256"], source["url"]
        for page, sha256 in source.get("transcripts", {}).items():
            yield f"{name}-p{page}.txt", sha256, None
        if issuer := report.get("issuer_pdf"):
            yield f"{name}-issuer.pdf", issuer["sha256"], issuer["url"]


def matches(path, sha256):
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    folder, archive = Path(sys.argv[1]).expanduser(), Path(sys.argv[2]).expanduser()
    if not archive.is_file():
        sys.exit(f"STOPPED. The transcript file was not found: {archive}")
    folder.mkdir(parents=True, exist_ok=True)
    review, problems = json.loads(REVIEW.read_bytes()), []
    files = list(wanted(review))
    with tarfile.open(archive) as saved:
        transcripts = {Path(item.name).name: item for item in saved.getmembers() if item.isfile()}
        for name, sha256, url in files:
            path = folder / name
            if path.exists():
                if not matches(path, sha256):
                    problems.append(f"{name} already exists but differs. It was left alone.")
                continue
            partial = folder / (name + ".partial")
            if url is None:
                if name in transcripts:
                    partial.write_bytes(saved.extractfile(transcripts[name]).read())
            else:
                print("Downloading", name, flush=True)
                time.sleep(1)
                subprocess.run(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https", "--max-time", "180",
                                "--max-filesize", str(MAX_SOURCE_BYTES), "-o", str(partial), url], check=False)
            if matches(partial, sha256):
                partial.rename(path)
            else:
                partial.unlink(missing_ok=True)
                problems.append(f"{name} is missing or differs from the reviewed file.")
    for problem in problems:
        print("FAIL", problem)
    print(f"Files checked: {len(files) - len(problems)} of {len(files)} in {folder}")
    if not problems and find_spec("pypdfium2") is None:
        print("All files match. The rebuild was skipped because pypdfium2 is not installed here.")
    elif not problems:
        same = build_candidate(review, folder) == json.loads(CANDIDATE.read_bytes())
        print("The saved files rebuild the UK dataset exactly." if same else "FAIL The rebuilt dataset differs.")
        problems += [] if same else ["rebuild"]
    print("RESULT:", f"{len(problems)} FAILED" if problems else "ALL PASSED")
    sys.exit(bool(problems))


if __name__ == "__main__":
    main()
