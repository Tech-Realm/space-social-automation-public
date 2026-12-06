#!/usr/bin/env python3
"""make_blueprints.py: build the importable Make.com blueprints of this pack, optionally with your own ids filled in.

usage:
  make_blueprints.py                       # rebuild blueprints/all-in-one.json and the drafts with REPLACE_ placeholders
  make_blueprints.py --token "$(python3 -c 'import secrets;print(secrets.token_urlsafe(24))')" \
        --linkedin-org 12345678 --facebook-page 1234567890 --out my-blueprints/

One scenario, one webhook, one router: every platform is a route chosen by the `action` field of the JSON you POST,
and every route ends in a webhook response. That is why the whole thing fits Make's free plan (it counts active
scenarios, and a webhook trigger does not wait for the 15-minute schedule).

LinkedIn and Facebook routes are copied module-for-module from blueprints/*.proven.json (scenarios that ran in
production); only the incoming field names are unified. Instagram and YouTube routes are DRAFTS: the module names
are checked against Make's public catalogue, the field names come from Make's documentation, and nobody on our side
has imported them yet. validate_blueprint.py reports exactly which routes are which.
"""
import argparse
import copy
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
BP = os.path.join(os.path.dirname(HERE), "blueprints")
TOKEN = "REPLACE_WITH_A_LONG_RANDOM_TOKEN"

RESPOND_META = {"expect": [{"name": "status", "type": "uinteger", "label": "Status", "required": True, "validate": {"min": 100}},
                           {"name": "body", "type": "any", "label": "Body"},
                           {"name": "headers", "type": "array", "label": "Custom headers", "validate": {"maxItems": 16},
                            "spec": [{"name": "key", "type": "text", "label": "Key", "required": True, "validate": {"max": 256}},
                                     {"name": "value", "type": "text", "label": "Value", "required": True, "validate": {"max": 4096}}]}],
                "restore": {"expect": {"headers": {"mode": "chose"}}}}


def proven_modules(name):
    """{module name: [module dicts in route order]} from a proven per-platform blueprint."""
    bp = json.load(open(os.path.join(BP, name)))
    out = {}
    for r in bp["flow"][1]["routes"]:
        m = r["flow"][0]
        out.setdefault(m["module"], []).append(m)
    return out


def respond(mid, action, fields, src):
    body = {"ok": True, "action": action}
    body.update({k: "{{%d.%s}}" % (src, v) for k, v in fields.items()})
    return {"id": mid, "module": "gateway:WebhookRespond", "version": 1, "parameters": {},
            "mapper": {"status": "200", "body": json.dumps(body, indent=2),
                       "headers": [{"key": "Content-Type", "value": "application/json"}]},
            "metadata": dict(copy.deepcopy(RESPOND_META), designer={"x": 600, "y": 0})}


def route(n, action, module, mapper, out_fields, status):
    """One router branch: filter on token + action, the app module, then the HTTP response."""
    mid = 10 + n * 2
    m = copy.deepcopy(module)
    m["id"] = mid
    m["mapper"] = mapper
    m["filter"] = {"name": action, "conditions": [[{"a": "{{1.token}}", "b": TOKEN, "o": "text:equal"},
                                                   {"a": "{{1.action}}", "b": action, "o": "text:equal"}]]}
    m.setdefault("parameters", {})
    m.setdefault("metadata", {})["designer"] = {"x": 300, "y": n * 300, "name": "%s [%s]" % (action, status)}
    r = respond(mid + 1, action, out_fields, mid)
    r["metadata"]["designer"]["y"] = n * 300
    return {"flow": [m, r]}


def build(platforms):
    li, fb = proven_modules("linkedin-company.proven.json"), proven_modules("facebook-page.proven.json")
    org, page = "urn:li:organization:REPLACE_LINKEDIN_ORG_ID", "REPLACE_FACEBOOK_PAGE_ID"
    li_common = {"visibility": "PUBLIC", "organization": org, "feedDistribution": "MAIN_FEED", "isReshareDisabledByAuthor": False}
    draft = lambda name, version: {"module": name, "version": version, "parameters": {}, "metadata": {}}
    R = {
        "linkedin": [
            ("linkedin.text", li["linkedin:CreateTextShare"][0], dict(li_common, content="{{1.text}}"), {"post_id": "id", "urn": "urn"}, "proven"),
            ("linkedin.article", li["linkedin:CreateTextShare"][1],
             dict(li_common, type="ARTICLE", content="{{1.text}}",
                  media={"title": "{{1.link_title}}", "description": "{{1.link_description}}", "originalUrl": "{{1.link}}"}),
             {"post_id": "id", "urn": "urn"}, "proven"),
            ("linkedin.image", li["linkedin:CreateCompanyImagePost"][0],
             dict(li_common, method="link", url="{{1.image_url}}", title="{{1.title}}", altText="{{1.alt_text}}", content="{{1.text}}"),
             {"post_id": "id", "urn": "urn"}, "proven"),
            ("linkedin.video", li["linkedin:createOrganizationVideoPost"][0],
             dict(li_common, method="link", url="{{1.video_url}}", title="{{1.title}}", content="{{1.text}}"),
             {"post_id": "id", "urn": "urn"}, "proven"),
            ("linkedin.delete", li["linkedin:DeleteOrganizationPost"][0], {"id": "{{1.post_id}}"}, {}, "proven"),
        ],
        "facebook": [
            ("facebook.text", fb["facebook-pages:CreatePost"][0], {"page_id": page, "message": "{{1.text}}"}, {"post_id": "id"}, "proven"),
            ("facebook.photos", fb["facebook-pages:CreatePostWithPhotos"][0],
             {"page_id": page, "message": "{{1.text}}", "photos": "{{1.photos}}"}, {"post_id": "id"}, "proven"),
            ("facebook.video", fb["facebook-pages:UploadVideo"][0],
             {"page_id": page, "type": "url", "url": "{{1.video_url}}", "description": "{{1.text}}"}, {"video_id": "id"}, "proven"),
            ("facebook.reel", fb["facebook-pages:uploadAReel"][0],
             {"page_id": page, "uploadMethod": "url", "url": "{{1.video_url}}", "title": "{{1.title}}", "description": "{{1.text}}"},
             {"video_id": "id"}, "proven"),
        ],
        "instagram": [
            ("instagram.photo", draft("instagram-business:CreatePostPhoto", 1),
             {"accountId": "REPLACE_INSTAGRAM_ACCOUNT_ID", "image_url": "{{1.image_url}}", "caption": "{{1.text}}"}, {"post_id": "id"}, "draft"),
            ("instagram.reel", draft("instagram-business:CreateAReelPost", 1),
             {"accountId": "REPLACE_INSTAGRAM_ACCOUNT_ID", "video_url": "{{1.video_url}}", "caption": "{{1.text}}"}, {"post_id": "id"}, "draft"),
        ],
        "youtube": [
            ("youtube.video", draft("youtube:uploadVideo", 4),
             {"title": "{{1.title}}", "description": "{{1.text}}", "privacyStatus": "{{ifempty(1.privacy; \"private\")}}",
              "url": "{{1.video_url}}"}, {"video_id": "id"}, "draft"),
        ],
    }
    routes, n = [], 0
    for p in platforms:
        for action, module, mapper, out_fields, status in R[p]:
            routes.append(route(n, action, module, mapper, out_fields, status))
            n += 1
    hook = {"id": 1, "module": "gateway:CustomWebHook", "version": 1, "parameters": {"maxResults": 1}, "mapper": {},
            "metadata": {"designer": {"x": -600, "y": 0}, "restore": {"parameters": {"hook": {}}},
                         "parameters": [{"name": "hook", "type": "hook:gateway-webhook", "label": "Webhook", "required": True},
                                        {"name": "maxResults", "type": "number", "label": "Maximum number of results"}]}}
    router = {"id": 2, "module": "builtin:BasicRouter", "version": 1, "mapper": None, "metadata": {"designer": {"x": -300, "y": 0}},
              "routes": routes}
    return {"name": "Social posting API: " + " + ".join(platforms), "flow": [hook, router],
            "metadata": {"instant": True, "version": 1, "designer": {"orphans": []},
                         "scenario": {"dlq": False, "slots": None, "dataloss": False, "maxErrors": 3, "autoCommit": True,
                                      "roundtrips": 1, "sequential": False, "confidential": False, "freshVariables": False,
                                      "autoCommitTriggerLast": True}}}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=BP)
    ap.add_argument("--token", default=None, help="shared secret the scenario checks on every call")
    ap.add_argument("--linkedin-org", default=None, help="numeric LinkedIn organisation id")
    ap.add_argument("--facebook-page", default=None, help="numeric Facebook Page id")
    ap.add_argument("--instagram-account", default=None, help="Instagram business account id (or pick it in Make after import)")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    files = {"all-in-one.json": ["linkedin", "facebook", "instagram"], "linkedin-facebook.json": ["linkedin", "facebook"],
             "instagram.draft.json": ["instagram"], "youtube.draft.json": ["youtube"]}
    for fn, plats in files.items():
        s = json.dumps(build(plats), indent=1, ensure_ascii=False)
        for val, ph in ((a.token, TOKEN), (a.linkedin_org, "REPLACE_LINKEDIN_ORG_ID"), (a.facebook_page, "REPLACE_FACEBOOK_PAGE_ID"),
                        (a.instagram_account, "REPLACE_INSTAGRAM_ACCOUNT_ID")):
            if val:
                if not re.fullmatch(r"[\w\-]{6,}", val):
                    raise SystemExit("unexpected characters in %r" % val)
                s = s.replace(ph, val)
        open(os.path.join(a.out, fn), "w").write(s + "\n")
        print("wrote %s (%d routes)" % (os.path.join(a.out, fn), s.count('"gateway:WebhookRespond"')))


if __name__ == "__main__":
    main()
