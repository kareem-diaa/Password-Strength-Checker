"""Load a public password list into breached_hashes as SHA-256 hashes.

Usage:  python seed_breached.py data/10k-most-common.txt

Only hashes are stored. The list is public (SecLists), so this is not user data.
Safe to run again: existing hashes are skipped (ON CONFLICT DO NOTHING).
"""

import hashlib
import sys

import db


def main(path: str) -> None:
    with open(path, encoding="utf-8", errors="ignore") as f:
        words = {line.strip() for line in f if line.strip()}
    hashes = [(hashlib.sha256(w.encode("utf-8")).hexdigest(),) for w in words]
    with open("schema.sql", encoding="utf-8") as f:
        schema = f.read()
    with db._connect() as conn:
        conn.execute(schema)  # make sure the tables exist
        with conn.cursor() as cur:
            cur.executemany(
                "INSERT INTO breached_hashes (sha256) VALUES (%s) ON CONFLICT DO NOTHING",
                hashes,
            )
        total = conn.execute("SELECT count(*) FROM breached_hashes").fetchone()[0]
    print(f"Read {len(hashes)} passwords; breached_hashes now holds {total} hashes.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python seed_breached.py <password-list.txt>")
    main(sys.argv[1])