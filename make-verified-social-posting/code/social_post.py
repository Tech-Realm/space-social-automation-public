#!/usr/bin/env python3
"""social_post.py: post to your social accounts through YOUR Make.com scenario (the all-in-one blueprint of this pack).

  social_post.py post linkedin.text --text "Hello"                       # dry run: prints what would be sent
  social_post.py post instagram.photo --text "Caption" --image-url https://.../a.jpg --live
  social_post.py queue queue.csv                                          # dry run of every due row
  social_post.py queue queue.csv --live                                   # send due rows, write status + post id back
  social_post.py budget                                                   # Make credits used this month by this tool
  social_post.py mock --port 8765                                         # local stand-in for the scenario (practice/tests)

Reads the scenario's webhook URL and token from the environment (never from arguments, never printed):
  MAKE_SOCIAL_HOOK   the webhook URL Make shows on the trigger module
  MAKE_SOCIAL_TOKEN  the token you put in the blueprint (REPLACE_WITH_A_LONG_RANDOM_TOKEN)

queue.csv columns: id, action, text, image_url, video_url, title, link, scheduled_at (ISO, local time; empty = now),
status, post_id, posted_at. A row is due when status is empty and scheduled_at is not in the future.
Nothing is sent without --live. Media must be public https URLs: Make fetches them, it does not take file uploads here.
Stdlib only.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

ACTIONS = {  # action: (required fields, optional fields)
    "linkedin.text": (["text"], []),
    "linkedin.article": (["text", "link"], ["link_title", "link_description"]),
    "linkedin.image": (["text", "image_url"], ["title", "alt_text"]),
    "linkedin.video": (["text", "video_url"], ["title"]),
    "linkedin.delete": (["post_id"], []),
    "facebook.text": (["text"], []),
    "facebook.photos": (["text", "image_url"], []),
    "facebook.video": (["video_url"], ["text"]),
    "facebook.reel": (["video_url"], ["text", "title"]),
    "instagram.photo": (["image_url"], ["text"]),
    "instagram.reel": (["video_url"], ["text"]),
    "youtube.video": (["video_url", "title"], ["text", "privacy"]),
}
LIMITS = {"linkedin": 3000, "facebook": 63206, "instagram": 2200, "youtube": 5000}   # caption/body characters
CREDITS_PER_CALL = 3            # webhook trigger + app module + webhook response (the router and filters are not billed)
FREE_MONTHLY_CREDITS = 1000
LEDGER = os.path.expanduser(os.environ.get("MAKE_SOCIAL_LEDGER", "~/.make-social-ledger.json"))


def payload(action, f):
    if action not in ACTIONS:
        raise ValueError("unknown action %r; one of: %s" % (action, ", ".join(sorted(ACTIONS))))
    need, opt = ACTIONS[action]
    miss = [k for k in need if not (f.get(k) or "").strip()]
    if miss:
        raise ValueError("%s needs %s" % (action, ", ".join(miss)))
    text = f.get("text") or ""
    lim = LIMITS[action.split(".")[0]]
    if len(text) > lim:
        raise ValueError("%s text is %d characters, limit %d" % (action, len(text), lim))
    for k in ("image_url", "video_url", "link"):
        if f.get(k) and not f[k].startswith("https://"):
            raise ValueError("%s must be a public https URL" % k)
    p = {"action": action}
    p.update({k: f[k] for k in need + opt if (f.get(k) or "").strip()})
    if action == "facebook.photos":
        p["photos"] = [{"type": "url", "url": u.strip()} for u in p.pop("image_url").split("|") if u.strip()]
    return p


def ledger():
    try:
        return json.load(open(LEDGER))
    except (OSError, ValueError):
        return {}


def spend(n):
    led, m = ledger(), time.strftime("%Y-%m")
    led[m] = led.get(m, 0) + n
    json.dump(led, open(LEDGER, "w"))
    return led[m]


def send(p, live):
    """Returns (ok, result dict). Dry run sends nothing."""
    if not live:
        return True, {"dry_run": True, "would_send": p}
    hook, token = os.environ.get("MAKE_SOCIAL_HOOK"), os.environ.get("MAKE_SOCIAL_TOKEN")
    if not hook or not token:
        return False, {"error": "set MAKE_SOCIAL_HOOK and MAKE_SOCIAL_TOKEN in the environment"}
    used = ledger().get(time.strftime("%Y-%m"), 0)
    cap = int(os.environ.get("MAKE_SOCIAL_MONTHLY_CREDITS", FREE_MONTHLY_CREDITS))
    if used + CREDITS_PER_CALL > cap:
        return False, {"error": "this would pass %d Make credits this month (used %d); raise MAKE_SOCIAL_MONTHLY_CREDITS if your plan has more" % (cap, used)}
    req = urllib.request.Request(hook, data=json.dumps(dict(p, token=token)).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            body, code = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        body, code = e.read().decode("utf-8", "replace"), e.code
    except OSError as e:
        return False, {"error": "could not reach the webhook: %s" % e}
    spend(CREDITS_PER_CALL)
    if body.strip() == "Accepted":
        return False, {"error": "Make queued the call but no route answered: the scenario is off, or the token/action matched no route", "http": code}
    try:
        js = json.loads(body, strict=False)
    except ValueError:
        return False, {"error": "unexpected answer", "http": code, "body": body[:300]}
    return bool(js.get("ok")) and code == 200, js


def cmd_post(a):
    try:
        p = payload(a.action, {k: getattr(a, k) for k in ("text", "image_url", "video_url", "title", "link", "link_title",
                                                         "link_description", "alt_text", "post_id", "privacy")})
    except ValueError as e:
        sys.exit("error: %s" % e)
    ok, res = send(p, a.live)
    print(json.dumps(res, indent=1))
    sys.exit(0 if ok else 1)


def cmd_queue(a):
    rows = list(csv.DictReader(open(a.file, newline="", encoding="utf-8")))
    if not rows:
        sys.exit("empty queue")
    cols = list(rows[0].keys())
    for c in ("status", "post_id", "posted_at"):
        if c not in cols:
            cols.append(c)
    now, sent, bad, waiting = dt.datetime.now(), 0, 0, 0
    for r in rows:
        if (r.get("status") or "").strip():
            continue
        when = (r.get("scheduled_at") or "").strip()
        if when and dt.datetime.fromisoformat(when) > now:
            waiting += 1
            continue
        if a.max and sent >= a.max:
            waiting += 1
            continue
        try:
            p = payload((r.get("action") or "").strip(), r)
        except ValueError as e:
            r["status"] = "invalid: %s" % e
            bad += 1
            print("%-8s %s" % (r.get("id"), r["status"]))
            continue
        ok, res = send(p, a.live)
        if not a.live:
            print("%-8s would send %s" % (r.get("id"), json.dumps(res["would_send"])[:160]))
            sent += 1
            continue
        r["status"] = "posted" if ok else "failed: %s" % (res.get("error") or json.dumps(res)[:120])
        r["post_id"] = str(res.get("post_id") or res.get("video_id") or "")
        r["posted_at"] = now.isoformat(timespec="seconds") if ok else ""
        sent += ok
        bad += not ok
        print("%-8s %s %s" % (r.get("id"), r["status"], r["post_id"]))
        time.sleep(a.gap)
    if a.live:
        with open(a.file, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)
    print("%s: %d %s, %d failed/invalid, %d not due yet" % ("LIVE" if a.live else "DRY RUN", sent, "posted" if a.live else "would post", bad, waiting))
    sys.exit(1 if bad else 0)


def cmd_budget(a):
    used = ledger().get(time.strftime("%Y-%m"), 0)
    print(json.dumps({"month": time.strftime("%Y-%m"), "credits_used_by_this_tool": used, "free_plan_credits": FREE_MONTHLY_CREDITS,
                      "credits_per_post": CREDITS_PER_CALL, "posts_left_on_free_plan": max(0, (FREE_MONTHLY_CREDITS - used) // CREDITS_PER_CALL)}))


class Mock(BaseHTTPRequestHandler):
    """Behaves like the imported scenario: checks the token, routes on action, answers like the webhook response."""
    token = "mock-token"
    log = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if body.get("token") != self.token or body.get("action") not in ACTIONS:
            out, ctype = b"Accepted", "text/plain"        # what Make returns when no route matches
        else:
            Mock.log.append(body)
            key = "video_id" if "video" in body["action"] or "reel" in body["action"] else "post_id"
            out = json.dumps({"ok": True, "action": body["action"], key: "mock-%04d" % len(Mock.log)}).encode()
            ctype = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def cmd_mock(a):
    Mock.token = a.token
    srv = HTTPServer(("127.0.0.1", a.port), Mock)
    print("mock scenario on http://127.0.0.1:%d (token %s)" % (srv.server_port, a.token), flush=True)
    srv.serve_forever()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("post")
    x.add_argument("action", help=", ".join(sorted(ACTIONS)))
    for k in ("text", "image-url", "video-url", "title", "link", "link-title", "link-description", "alt-text", "post-id", "privacy"):
        x.add_argument("--" + k, default="")
    x.add_argument("--live", action="store_true", help="really send (default: dry run)")
    x.set_defaults(fn=cmd_post)
    x = sub.add_parser("queue")
    x.add_argument("file")
    x.add_argument("--live", action="store_true")
    x.add_argument("--max", type=int, default=0, help="send at most N rows this run")
    x.add_argument("--gap", type=float, default=2.0, help="seconds between posts")
    x.set_defaults(fn=cmd_queue)
    x = sub.add_parser("budget")
    x.set_defaults(fn=cmd_budget)
    x = sub.add_parser("mock")
    x.add_argument("--port", type=int, default=8765)
    x.add_argument("--token", default="mock-token")
    x.set_defaults(fn=cmd_mock)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
