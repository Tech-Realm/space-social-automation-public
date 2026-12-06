#!/usr/bin/env python3
"""validate_blueprint.py: check a Make.com blueprint before you import it.

usage: validate_blueprint.py blueprints/all-in-one.json [--online] [--strict]

Offline: valid JSON, one webhook trigger, unique module ids, every route has an action filter and ends in a webhook
response, every {{N.field}} points at a module that exists, no account-specific ids left in (hook, connection, page,
organisation), and which REPLACE_ placeholders still need a value. Prints one line per route with its status.
--online: also asks Make's public app catalogue whether every module name exists (no login needed).
--strict: placeholders left in count as errors (use on the copy you are about to import).
Exit 0 = importable as far as can be checked without a Make account.
"""
import json
import re
import sys
import urllib.parse
import urllib.request

CATALOGUE = "https://us2.make.com/api/v2/public/apps/themes?names="


def modules(flow):
    for m in flow:
        yield m
        for r in m.get("routes") or []:
            yield from modules(r["flow"])


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    online, strict = "--online" in sys.argv, "--strict" in sys.argv
    if len(args) != 1:
        sys.exit(__doc__)
    raw = open(args[0]).read()
    bp = json.loads(raw)
    errs, warns = [], []
    flow = bp.get("flow") or []
    mods = list(modules(flow))
    ids = [m.get("id") for m in mods]
    if len(ids) != len(set(ids)):
        errs.append("duplicate module ids")
    if not flow or flow[0].get("module") != "gateway:CustomWebHook":
        errs.append("first module must be the custom webhook trigger")
    for m in mods:
        p = m.get("parameters") or {}
        if "__IMTCONN__" in p or "hook" in p:
            errs.append("module %s carries someone's connection/hook id: remove it" % m.get("id"))
        for ref in re.findall(r"\{\{[^}]*?\b(\d+)\.", json.dumps(m.get("mapper"))):
            if int(ref) not in ids:
                errs.append("module %s refers to missing module %s" % (m.get("id"), ref))
    if re.search(r"hook\.[a-z0-9]+\.make\.com/[a-z0-9]{8,}", raw):
        errs.append("a webhook URL is baked in: never keep it in a blueprint file")
    if not strict and re.search(r"\b\d{12,}\b", raw):
        errs.append("a long numeric id is baked into a template (use --strict for your own filled copy)")
    routers = [m for m in mods if m.get("module") == "builtin:BasicRouter"]
    n = 0
    for r in routers:
        for br in r.get("routes") or []:
            f = br["flow"]
            n += 1
            head, tail = f[0], f[-1]
            conds = [c for group in (head.get("filter") or {}).get("conditions") or [] for c in group]
            action = next((c["b"] for c in conds if c.get("a", "").endswith(".action}}")), None)
            token = any(c.get("a", "").endswith(".token}}") for c in conds)
            status = re.search(r"\[(proven|draft)\]", (head.get("metadata") or {}).get("designer", {}).get("name", "") or "")
            if not action:
                errs.append("route %d has no action filter" % n)
            if tail.get("module") != "gateway:WebhookRespond":
                errs.append("route %s does not end in a webhook response" % action)
            if not token:
                warns.append("route %s has no token check: anyone with the URL can post" % action)
            print("route %-18s %-42s v%s  %s" % (action, head.get("module"), head.get("version"), status.group(1) if status else "-"))
    left = sorted(set(re.findall(r"REPLACE_[A-Z_]+", raw)))
    if left:
        (errs if strict else warns).append("placeholders to fill (here or in Make after import): " + ", ".join(left))
    if online:
        names = sorted({m["module"] for m in mods})
        url = CATALOGUE + urllib.parse.quote(",".join(names), safe=",")
        d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=30))
        known = {"%s:%s" % (a["name"], k) for a in d.get("apps", []) for k in (a.get("modules") or {})}
        for nme in names:
            if nme not in known:
                errs.append("Make's catalogue does not know module %s" % nme)
        print("catalogue: %d of %d module names exist" % (len([x for x in names if x in known]), len(names)))
    for w in warns:
        print("WARN", w)
    for e in errs:
        print("ERROR", e)
    print("%s: %d routes, %d modules, %d error(s), %d warning(s)" % ("FAIL" if errs else "OK", n, len(mods), len(errs), len(warns)))
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
