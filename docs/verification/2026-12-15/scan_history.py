"""Scan all local Git blobs without printing credential values."""

import json
import re
import subprocess
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[3]


def git(*arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=ROOT)


def main() -> None:
    known: dict[str, bytes] = {}
    for path in (ROOT / "infra").glob(".env*"):
        if path.name.endswith(".example"):
            continue
        for name, value in dotenv_values(path).items():
            if value and len(value) >= 12 and any(
                marker in name for marker in ("SECRET", "TOKEN", "API_KEY", "CLIENT_ID", "PASSWORD")
            ) and not value.lower().startswith(("change-me", "synthetic", "replace")):
                known[name] = value.encode()
    patterns = {
        "GitHub token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,})\b",
        "OpenAI-style token": rb"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{40,}\b",
        "AWS access key": rb"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b",
        "private key": rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----\s+[A-Za-z0-9+/=\r\n]{64,}",
        "JWT literal": rb"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{20,}\b",
    }
    paths = {}
    for line in git("rev-list", "--objects", "--all", "--reflog").decode().splitlines():
        oid, _, path = line.partition(" ")
        if path:
            paths[oid] = path
    inventory = git("cat-file", "--batch-all-objects", "--batch-check=%(objectname) %(objecttype) %(objectsize)")
    blobs = [line.split()[0] for line in inventory.decode().splitlines() if line.split()[1] == "blob"]
    findings = []
    size = 0
    for oid in blobs:
        content = git("cat-file", "blob", oid)
        size += len(content)
        kinds = [f"local credential {name}" for name, value in known.items() if value in content]
        kinds += [name for name, pattern in patterns.items() if re.search(pattern, content)]
        if kinds:
            findings.append({"blob": oid, "path": paths.get(oid, "unreachable/unmapped"), "types": kinds})
    tracked_env = [line for line in git("ls-files").decode().splitlines()
                   if Path(line).name.startswith(".env") and not line.endswith(".env.example")]
    result = {
        "scope": "Every local Git blob, including unreachable objects; bytes scanned, no OCR or remote-only deleted refs",
        "blobs_scanned": len(blobs), "bytes_scanned": size,
        "known_private_values_checked": len(known),
        "token_patterns": list(patterns), "findings": findings,
        "tracked_private_env_files": tracked_env,
        "infra_env_ignore_rule": git("check-ignore", "-v", "infra/.env").decode().strip(),
        "history_env_paths": git("log", "--all", "--format=", "--name-only", "--", "infra/.env").decode().strip(),
        "limitation": "Pattern/known-value scan cannot prove absence of every possible unknown secret format.",
    }
    output = Path(__file__).with_name("task6-history-scan.json")
    output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if findings or tracked_env:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
