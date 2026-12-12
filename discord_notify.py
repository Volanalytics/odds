"""
discord_notify.py  --  post text to a Discord channel webhook
=============================================================
Stdlib only, so the workflow needs no extra install step.

Discord caps a message at 2000 characters, and a full alert body (up to
MAX_ALERTS=40 moves in alerts.py) runs well past that. The body is split on
line boundaries into several messages, each wrapped in a code block so the
columns from alerts.py stay aligned.

    python discord_notify.py --title "Line moves: ATL@MIL" --file data/alert_body.txt
    python discord_notify.py --text "Odds board is stale"

Reads the webhook URL from DISCORD_WEBHOOK. Missing URL means the secret isn't
set yet: print a note and exit 0, so a fresh clone or a fork doesn't fail.
"""

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

LIMIT = 1900          # under 2000 to leave room for the code fences


def post(content, webhook=None):
    """Send one message. Returns True on success. Never raises."""
    webhook = webhook or os.environ.get("DISCORD_WEBHOOK", "")
    if not webhook:
        print("DISCORD_WEBHOOK not set; skipping Discord post")
        return False

    data = json.dumps({"content": content,
                       "allowed_mentions": {"parse": []}}).encode()
    req = urllib.request.Request(
        webhook, data=data, method="POST",
        # Discord's edge rejects urllib's default User-Agent with a 403.
        headers={"Content-Type": "application/json",
                 "User-Agent": "odds-board (github actions, 1.0)"})

    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=15):
                return True
        except urllib.error.HTTPError as e:
            if e.code == 429:                     # rate limited: honour it
                wait = float(e.headers.get("Retry-After", "2"))
                time.sleep(min(wait, 10))
                continue
            print(f"Discord post failed: HTTP {e.code} {e.read()[:200]!r}")
            return False
        except urllib.error.URLError as e:
            print(f"Discord post failed: {e.reason}")
            time.sleep(2)
    return False


def chunks(text, limit=LIMIT):
    """Split on newlines so no alert is cut in half between messages."""
    out, cur = [], ""
    for line in text.splitlines(keepends=True):
        while len(line) > limit:                  # one absurd line: hard cut
            if cur:
                out.append(cur)
            cur = ""
            out.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) > limit:
            out.append(cur)
            cur = ""
        cur += line
    if cur.strip():
        out.append(cur)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", default="", help="bold first line")
    ap.add_argument("--file", help="body text file, sent as code blocks")
    ap.add_argument("--text", help="plain message")
    args = ap.parse_args()

    ok = True
    if args.text:
        msg = f"**{args.title}**\n{args.text}" if args.title else args.text
        ok = post(msg[:2000])

    if args.file:
        try:
            with open(args.file, encoding="utf-8") as f:
                body = f.read()
        except FileNotFoundError:
            print(f"{args.file} not found; nothing to send")
            return
        parts = chunks(body)
        for i, part in enumerate(parts):
            head = ""
            if i == 0 and args.title:
                head = f"**{args.title}**\n"
            elif len(parts) > 1:
                head = f"*({i + 1}/{len(parts)})*\n"
            ok = post(f"{head}```\n{part}```") and ok
            time.sleep(0.6)                       # stay clear of rate limits

    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
