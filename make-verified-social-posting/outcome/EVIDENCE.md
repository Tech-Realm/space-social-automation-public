# Evidence: make-verified-social-posting

Recorded by `lp pack check` on the author machine (lp 1.0.7). Re-run it yourself: `logicpacks pack check make-verified-social-posting`.

## Checks

```yaml
checks:
  - name: blueprints-valid
    run: "for f in all-in-one linkedin-facebook instagram.draft youtube.draft; do python3 code/validate_blueprint.py blueprints/$f.json | tail -1; done | tr '\\n' ' '"
    expect_stdout: "OK: 11 routes, 24 modules, 0 error(s), 1 warning(s) OK: 9 routes, 20 modules, 0 error(s), 1 warning(s) OK: 2 routes, 6 modules, 0 error(s), 1 warning(s) OK: 1 routes, 4 modules, 0 error(s), 1 warning(s)"
    expect_exit: 0
    timeout: 120
    network: false
  - name: blueprints-rebuild-with-ids
    run: "d=$(mktemp -d) && python3 code/make_blueprints.py --token abcdefghijklmnop --linkedin-org 12345678 --facebook-page 1234567890 --instagram-account 17841400000 --out $d >/dev/null && python3 code/validate_blueprint.py $d/linkedin-facebook.json --strict | tail -1; rm -rf $d"
    expect_stdout: "OK: 9 routes, 20 modules, 0 error(s), 0 warning(s)"
    expect_exit: 0
    timeout: 120
    network: false
  - name: client-queue-against-stand-in
    run: "sh code/check_client.sh 2>/dev/null | tail -1"
    expect_stdout: "client ok: dry run, live queue, ids written back, idempotent, wrong token, credit cap"
    expect_exit: 0
    timeout: 120
    network: false
  - name: module-names-in-make-catalogue
    run: "python3 code/validate_blueprint.py blueprints/all-in-one.json --online | grep catalogue"
    expect_stdout: "catalogue: 13 of 13 module names exist"
    expect_exit: 0
    timeout: 120
    network: true
rubric:
  - "After import into a Make account and connecting your pages, a --live post appears on the page and the JSON answer carries its id."
  - "A wrong token never posts."
```

## Version 1.0.0: 3 of 3 recorded runs passed

| when | route | inputs | env | result | secs |
|---|---|---|---|---|---|
| 2026-12-06T15:09:02 | make-free | default | darwin-a8f040c2 | PASS | 2.21 |
| 2026-12-06T15:09:04 | make-free | default | darwin-a8f040c2 | PASS | 2.24 |
| 2026-12-06T15:09:06 | make-free | default | darwin-a8f040c2 | PASS | 2.3 |

## Inputs (fixtures)

- `outcome/fixtures/queue.csv`

