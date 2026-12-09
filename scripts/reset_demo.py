#!/usr/bin/env python3
"""Internal demo reset worker. Invoke through reset_demo.sh, with --yes."""

import argparse
import imaplib
import json
import os
import re
import time
from urllib.request import urlopen

from app.audit import audit
from app.db import SessionLocal
from seed import seed
from sqlalchemy import text


def purge_mailboxes() -> int:
    # REST purge resets UIDs, breaking n8n's last-UID checkpoint. Delete messages
    # via IMAP instead; keep mailbox identities and monotonically increasing UIDs.
    with urlopen("http://greenmail:8080/api/user", timeout=3) as response:
        users = json.load(response)
    for user in users:
        with imaplib.IMAP4("greenmail", 3143, timeout=3) as client:
            client.login(
                user["login"], os.environ.get("GREENMAIL_PASSWORD") or "unused"
            )
            status, folders = client.list()
            if status != "OK":
                raise RuntimeError("Cannot list GreenMail folders")
            for folder in folders:
                if not folder or b"\\noselect" in folder.lower():
                    continue
                match = re.match(rb'\([^)]*\) (?:"[^"]*"|NIL) (.+)$', folder)
                if not match:
                    raise RuntimeError("Unrecognized GreenMail folder response")
                status, _ = client.select(match[1].decode("ascii"))
                if status != "OK":
                    raise RuntimeError("Cannot select GreenMail folder")
                status, messages = client.search(None, "ALL")
                if status != "OK":
                    raise RuntimeError("Cannot inspect GreenMail folder")
                if not messages[0]:
                    continue
                status, _ = client.store("1:*", "+FLAGS.SILENT", "(\\Deleted)")
                if status != "OK":
                    raise RuntimeError("Cannot delete GreenMail messages")
                status, _ = client.expunge()
                if status != "OK":
                    raise RuntimeError("Cannot expunge GreenMail messages")
    return len(users)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--yes", action="store_true", required=True)
    parser.parse_args()
    started = time.perf_counter()
    # Lock before purging mail; fail rather than wait behind a busy pipeline.
    # Keep seed tables and migration history; list tables explicitly, no CASCADE.
    with SessionLocal.begin() as session:
        session.execute(text("SET LOCAL lock_timeout = '2s'"))
        session.execute(
            text(
                "LOCK TABLE followups, drafts, tasks, classifications, emails, jobs, "
                "reference_counters, audit_log IN ACCESS EXCLUSIVE MODE"
            )
        )
        mailboxes = purge_mailboxes()
        session.execute(
            text(
                "TRUNCATE followups, drafts, tasks, classifications, emails, jobs, "
                "reference_counters, audit_log RESTART IDENTITY"
            )
        )
        audit(
            "system",
            "demo.reset",
            "demo",
            "all",
            {"seed_tables_preserved": True, "mailboxes_purged": mailboxes},
            session=session,
        )
    seed()
    print(f"Demo reset complete in {time.perf_counter() - started:.2f}s.")


if __name__ == "__main__":
    main()
