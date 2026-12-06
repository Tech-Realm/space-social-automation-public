#!/bin/sh
# Offline proof of the client against a local stand-in for the scenario: dry run sends nothing, live run posts due rows,
# writes ids back, skips done/future rows, flags invalid rows, wrong token gets Make's "Accepted", credit ledger counts.
set -e
here="$(cd "$(dirname "$0")" && pwd)"
work="$(mktemp -d)"
cp "$here/../outcome/fixtures/queue.csv" "$work/queue.csv"
export MAKE_SOCIAL_LEDGER="$work/ledger.json"
python3 "$here/social_post.py" mock --port 18765 --token t0k >"$work/mock.log" 2>&1 &
pid=$!
trap 'kill $pid 2>/dev/null; wait $pid 2>/dev/null; rm -rf "$work"' EXIT
sleep 1
cd "$work"
# 1. dry run: nothing sent, file untouched, invalid row reported
python3 "$here/social_post.py" queue queue.csv > dry.txt || true
grep -q "DRY RUN: 4 would post, 1 failed/invalid, 1 not due yet" dry.txt || { cat dry.txt; exit 1; }
cmp -s queue.csv "$here/../outcome/fixtures/queue.csv" || exit 1
# 2. live against the mock
export MAKE_SOCIAL_HOOK="http://127.0.0.1:18765/hook" MAKE_SOCIAL_TOKEN=t0k
python3 "$here/social_post.py" queue queue.csv --live --gap 0 > live.txt || true
grep -q "LIVE: 4 posted, 1 failed/invalid, 1 not due yet" live.txt || { cat live.txt; exit 1; }
python3 - <<PY
import csv, json
r = {x["id"]: x for x in csv.DictReader(open("queue.csv"))}
assert r["q1"]["status"] == "posted" and r["q1"]["post_id"] == "mock-0001", r["q1"]
assert r["q3"]["post_id"].startswith("mock-") and r["q5"]["status"].startswith("invalid") and r["q6"]["status"] == ""
assert r["q7"]["post_id"] == "urn:li:share:1"
assert json.load(open("ledger.json")) and list(json.load(open("ledger.json")).values()) == [12]
PY
# 3. second run posts nothing new (idempotent)
python3 "$here/social_post.py" queue queue.csv --live --gap 0 | grep -q "LIVE: 0 posted" || exit 1
# 4. wrong token: Make answers "Accepted" and the tool says why
if MAKE_SOCIAL_TOKEN=wrong python3 "$here/social_post.py" post linkedin.text --text hi --live > bad.txt; then exit 1; fi
grep -q "no route answered" bad.txt || exit 1
# 5. credit cap is respected
if MAKE_SOCIAL_MONTHLY_CREDITS=15 python3 "$here/social_post.py" post linkedin.text --text hi --live > cap.txt; then :; fi
MAKE_SOCIAL_MONTHLY_CREDITS=16 python3 "$here/social_post.py" post linkedin.text --text hi --live > cap2.txt && exit 1
grep -q "would pass 16 Make credits" cap2.txt || { cat cap.txt cap2.txt; exit 1; }
echo "client ok: dry run, live queue, ids written back, idempotent, wrong token, credit cap"
