"""Targeted, offline release guard. Not a comprehensive secret scanner."""
import pathlib
import re
import subprocess
import sys

PATTERNS = {
    "private-key block": rb"-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED |PGP )?PRIVATE KEY(?: BLOCK)?-----",
    "GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b",
    "AWS access key ID": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
    "Slack token": rb"\bxox[baprs]-[A-Za-z0-9-]{15,}\b",
    "Google API key": rb"\bAIza[A-Za-z0-9_-]{35}\b",
}
FORBIDDEN_SUFFIXES = {".jks", ".keystore", ".p12", ".pfx", ".key", ".pem", ".gpg", ".sqlite", ".sqlite3", ".db", ".apk", ".aab", ".zip", ".rar", ".7z", ".tar", ".gz"}


def content_findings(data):
    result = [name for name, pattern in PATTERNS.items() if re.search(pattern, data)]
    if data.startswith(b"SQLite format 3\x00"):
        result.append("SQLite database")
    if data.startswith(b"\xfe\xed\xfe\xed"):
        result.append("Java keystore")
    return result


def path_findings(path):
    name = pathlib.PurePosixPath(path).name.lower()
    if name.startswith(".env") and name != ".env.example":
        return ["environment file"]
    if pathlib.PurePosixPath(name).suffix in FORBIDDEN_SUFFIXES:
        return ["private or distribution artifact extension"]
    if name in {"id_rsa", "id_ed25519", "id_ecdsa", "id_dsa"}:
        return ["SSH private key filename"]
    return []


def git(*args):
    return subprocess.check_output(["git", *args])


def scan():
    if git("rev-parse", "--is-shallow-repository").strip() != b"false":
        raise RuntimeError("Full history checkout required")
    revisions = git("rev-list", "HEAD").splitlines()
    objects = set(git("rev-list", "--objects", "--no-object-names", "HEAD").splitlines())
    findings = set()
    # Enumerate every reachable tree snapshot to detect renamed copies as well.
    for revision in revisions:
        for record in git("ls-tree", "-r", "-z", revision.decode()).split(b"\0"):
            if not record:
                continue
            metadata, path = record.split(b"\t", 1)
            _, kind, oid = metadata.split()
            for reason in path_findings(path.decode("utf-8", "surrogateescape")):
                findings.add((oid.decode(), reason))
            if kind == b"commit":
                findings.add((oid.decode(), "submodule requires separate review"))
    scanned = 0
    for oid in sorted(objects):
        sha = oid.decode()
        kind = git("cat-file", "-t", sha).strip()
        if kind not in {b"blob", b"commit", b"tag"}:
            continue
        size = int(git("cat-file", "-s", sha))
        if size > 20 * 1024 * 1024:
            findings.add((sha, "object too large for targeted scan"))
            continue
        data = git("cat-file", "-p", sha)
        for reason in content_findings(data):
            findings.add((sha, reason))
        scanned += 1
    print(f"Scanned {len(revisions)} reachable commits and {scanned} content objects.")
    for sha, reason in sorted(findings):
        print(f"Review required: {sha[:12]} — {reason}")
    print(f"Targeted history findings: {len(findings)}")
    return bool(findings)


if __name__ == "__main__":
    try:
        sys.exit(int(scan()))
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        print("History audit could not complete; release guard fails closed.", file=sys.stderr)
        sys.exit(1)
