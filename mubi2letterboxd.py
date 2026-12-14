#!/usr/bin/env python3
"""
mubi2letterboxd.py — copy your MUBI ratings & reviews to Letterboxd, oldest first.

Letterboxd has no public write API, so this builds a file in Letterboxd's own
import format. You upload it once at https://letterboxd.com/import/ and every
film gets the same star rating (and review text) it has on MUBI.

Usage
-----
  # Interactive: asks for your MUBI user ID (or profile URL)
  python3 mubi2letterboxd.py

  # Non-interactive:
  python3 mubi2letterboxd.py --user 1234567 --only-reviews

  # If the API call is blocked, save the JSON from your browser and use it:
  python3 mubi2letterboxd.py --json ratings.json

No third-party packages needed (standard library only).
"""

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime

API = "https://api.mubi.com/v4/users/{user_id}/ratings"


def ssl_contexts():
    """Yield SSL contexts to try, most standard first.

    macOS Pythons often lack root certificates, and VPNs/antivirus/network
    filters add their own root that only the system Keychain knows about.
    """
    import ssl, subprocess, tempfile, os
    yield ssl.create_default_context()
    try:
        import certifi
        yield ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    if sys.platform == "darwin":
        keychains = [
            "/System/Library/Keychains/SystemRootCertificates.keychain",
            "/Library/Keychains/System.keychain",
            os.path.expanduser("~/Library/Keychains/login.keychain-db"),
        ]
        pem = subprocess.run(
            ["security", "find-certificate", "-a", "-p", *[k for k in keychains if os.path.exists(k)]],
            capture_output=True, text=True,
        ).stdout
        if pem:
            f = tempfile.NamedTemporaryFile("w", suffix=".pem", delete=False)
            f.write(pem)
            f.close()
            yield ssl.create_default_context(cafile=f.name)


_CTX = None


def open_url(req):
    """urlopen that falls back to other certificate stores on verify errors."""
    global _CTX
    if _CTX is not None:
        return urllib.request.urlopen(req, timeout=30, context=_CTX)
    last = None
    for ctx in ssl_contexts():
        try:
            r = urllib.request.urlopen(req, timeout=30, context=ctx)
            _CTX = ctx
            return r
        except urllib.error.URLError as e:
            if "CERTIFICATE_VERIFY_FAILED" not in str(e):
                raise
            last = e
    raise last


# ---------- fetching ----------

def fetch_ratings(user_id, country="DE", per_page=100):
    """Page through every MUBI rating for a user (cursor-based paging)."""
    headers = {
        "CLIENT": "web",
        "CLIENT_COUNTRY": country,
        "Accept": "application/json",
        "User-Agent": "Mozilla/5.0 (mubi2letterboxd)",
    }
    out, cursor, page = [], None, 0
    while True:
        params = {"per_page": per_page}
        if cursor:
            params["before"] = cursor
        url = API.format(user_id=user_id) + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers=headers)
        with open_url(req) as r:
            data = json.load(r)
        batch = data.get("ratings", [])
        out.extend(batch)
        page += 1
        total = (data.get("meta") or {}).get("total_count", "?")
        print(f"  page {page}: {len(out)}/{total} ratings", file=sys.stderr)
        cursor = (data.get("meta") or {}).get("next_cursor")
        if not cursor or not batch:
            break
        time.sleep(0.5)  # be polite
    return out


def load_json(path):
    """Accept one saved API response, or a list of responses/ratings."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data.get("ratings", [])
    items = []
    for d in data:
        items.extend(d.get("ratings", []) if isinstance(d, dict) and "ratings" in d else [d])
    return items


# ---------- transforming ----------

def parse_date(s):
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def rating_date(r):
    # Prefer the original creation date; updated_at also changes when you
    # edit a rating or someone likes your review.
    return parse_date(r.get("created_at")) or parse_date(r.get("updated_at"))


def to_rows(ratings, only_reviews=False, with_dates=True):
    rows = []
    for r in ratings:
        film = r.get("film") or {}
        body = (r.get("body") or "").strip()
        stars = r.get("overall")
        if only_reviews and not body:
            continue
        if stars in (None, 0, "0") and not body:
            continue
        d = rating_date(r)
        directors = ", ".join(
            x.get("name", "") for x in (film.get("directors") or []) if isinstance(x, dict)
        )
        rows.append({
            "_sort": d or datetime.max,
            "Title": film.get("title", ""),
            "Year": film.get("year") or "",
            "Directors": directors,
            "Rating": f"{float(stars):g}" if stars not in (None, 0, "0") else "",
            "WatchedDate": d.strftime("%Y-%m-%d") if (d and with_dates) else "",
            "Review": body.replace("\r\n", "\n").replace("\n", "<br>"),
        })
    rows.sort(key=lambda x: x["_sort"])  # oldest -> newest
    return rows


def write_csv(rows, path, chunk=0):
    cols = ["Title", "Year", "Directors", "Rating", "WatchedDate", "Review"]
    chunks = [rows[i:i + chunk] for i in range(0, len(rows), chunk)] if chunk else [rows]
    paths = []
    for i, part in enumerate(chunks, 1):
        p = path if len(chunks) == 1 else path.replace(".csv", f"_part{i}.csv")
        with open(p, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(part)
        paths.append(p)
    return paths


# ---------- interactive input ----------

def extract_user_id(text):
    """Accept '1234567' or 'https://mubi.com/en/users/1234567/ratings' etc."""
    import re
    text = text.strip()
    m = re.search(r"users/(\d+)", text) or re.fullmatch(r"(\d+)", text)
    return m.group(1) if m else None


def ask_user_id():
    print("Find your MUBI user ID: open your MUBI profile in a browser.")
    print("The number in the address bar is your ID, e.g. mubi.com/users/1234567\n")
    while True:
        uid = extract_user_id(input("Paste your MUBI user ID or profile URL: "))
        if uid:
            return uid
        print("  That doesn't contain a numeric user ID. Try again.")


# ---------- main ----------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--user", help="MUBI user ID or profile URL (asked interactively if omitted)")
    src.add_argument("--json", help="saved MUBI ratings JSON instead of calling the API")
    ap.add_argument("--country", default="DE", help="CLIENT_COUNTRY header (default DE)")
    ap.add_argument("--only-reviews", action="store_true", help="skip ratings with no review text")
    ap.add_argument("--no-dates", action="store_true",
                    help="don't create diary entries (rating/review only, no watched date)")
    ap.add_argument("--chunk", type=int, default=0, help="split output into files of N rows")
    ap.add_argument("-o", "--out", default="letterboxd_import.csv")
    ap.add_argument("--save-raw", help="also save the raw MUBI data to this JSON file")
    a = ap.parse_args()

    if not a.json:
        if not a.user:
            a.user = ask_user_id()
        else:
            a.user = extract_user_id(a.user)
            if not a.user:
                sys.exit("Couldn't find a numeric MUBI user ID in --user.")
        print(f"Fetching MUBI ratings for user {a.user} ...", file=sys.stderr)
        ratings = fetch_ratings(a.user, a.country)
    else:
        ratings = load_json(a.json)

    if a.save_raw:
        with open(a.save_raw, "w", encoding="utf-8") as f:
            json.dump({"ratings": ratings}, f, ensure_ascii=False, indent=1)

    rows = to_rows(ratings, a.only_reviews, not a.no_dates)
    paths = write_csv(rows, a.out, a.chunk)
    n_rev = sum(1 for r in rows if r["Review"])
    print(f"\n{len(rows)} films ({n_rev} with review text), oldest -> newest.", file=sys.stderr)
    if rows:
        print(f"First: {rows[0]['Title']} ({rows[0]['WatchedDate'] or 'no date'})", file=sys.stderr)
        print(f"Last:  {rows[-1]['Title']} ({rows[-1]['WatchedDate'] or 'no date'})", file=sys.stderr)
    print("Wrote: " + ", ".join(paths), file=sys.stderr)
    print("Now upload at https://letterboxd.com/import/ and check the matches before confirming.",
          file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nError: {e}", file=sys.stderr)
    sys.stderr.flush()
    if len(sys.argv) == 1:  # launched by double-click: keep the window open
        input("\nPress Enter to close...")
