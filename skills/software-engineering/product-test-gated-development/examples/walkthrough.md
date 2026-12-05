# Worked examples

Both examples use a small Python project with `python3 -m unittest discover -s tests -t . -q` as its test command. The commands are the same for any stack; only the test command changes.

## 1. Bug fix — reproduce first

**Report:** "A 10% discount on a 100 TL basket still charges 100 TL."

**Mode:** Reproduce first. The behaviour is specified by the bug report, so no acceptance tests need approval.

Write the reproduction test:

```python
# tests/test_pricing_discount.py
def test_ten_percent_discount_reduces_total(self):
    self.assertEqual(total([100], discount=0.1), 90)
```

Prove it is red, and red for the right reason:

```
$ python3 scripts/test_gate.py red --expect "100 != 90" -- python3 -m unittest tests.test_pricing_discount -q
RED confirmed (exit 1). Check that the failure below is the missing behaviour,
not an import, syntax or setup error:

AssertionError: 100 != 90
```

Had the output been `ImportError` or `NameError`, the test would be broken rather than red, and the command would exit 2.

Fix the code without touching the test, then run the gate:

```
$ python3 scripts/test_gate.py verify
Lock integrity OK. Tests passed: python3 -m unittest discover -s tests -t . -q
```

**Final report**

> **Mode:** reproduce first (bug fix).
> **Red proof:** `test_ten_percent_discount_reduces_total` failed with `AssertionError: 100 != 90` before the change.
> **Gate:** `test_gate.py verify` passed; full suite, 14 tests.
> **Not verified:** the checkout screen was not opened in a browser; this change is in the pricing module only.

## 2. Feature — locked acceptance tests

**Request:** "The market screen should list cities, sorted by name, and show an empty state when there are none."

**Mode:** Locked acceptance tests + real browser, because this is a UI feature with clear requirements.

**Step 1 — behaviours, confirmed with the user**

1. Cities are listed.
2. The list is sorted by name using Turkish collation (`Çanakkale` before `Denizli`, `İzmir` after `Isparta`).
3. With no cities, the text "Henüz şehir yok" is shown and the list is absent.

Behaviour 2 came out of a question ("Which sort order?"). Without it, the test would have encoded a guess.

**Step 2 — write the tests in `tests/acceptance/`, prove each red**

```
$ python3 scripts/test_gate.py red --expect "Henüz şehir yok" -- npx playwright test market-empty
RED confirmed (exit 1). ...
```

**Step 3 — the user locks them**

The agent shows the three behaviours and the test file names and asks the user to run, in their own terminal:

```
$ python3 scripts/test_gate.py lock "tests/acceptance/**"
Type LOCK to confirm: LOCK
Sealed .test-gate.json and locked 5 file(s). Commit .test-gate.lock.json.
```

If the agent tries this itself, the script answers `'lock' must be run by the user in an interactive terminal` and exits 2.

**Step 4 — impact map before editing**

```
$ python3 scripts/test_gate.py impact src/market/cityList.ts src/market/api.ts
src/market/cityList.ts
  -> tests/acceptance/market.spec.ts
  -> tests/unit/cityList.test.ts
src/market/api.ts
  -> NO TEST REFERENCES THIS FILE (coverage gap: say so in the final report)
```

Run the two listed test files to confirm a green baseline apart from the new red tests.

**Step 5 — a conflict**

While implementing, the agent finds the design system's shared `sortByName` helper uses plain code-point order, and a locked test expects Turkish collation. Editing the test is blocked:

```
BLOCKED: tests/acceptance/market.spec.ts is a locked acceptance test. Do not work around this. ...
```

The right move is not a workaround. The agent either implements the specified collation in the market module, or, if the spec and an existing convention truly conflict, stops:

> TEST-GATE-BLOCKED: The locked test expects Turkish collation, but the shared `sortByName` helper used by every other list sorts by code point. Options: (a) add a locale-aware sort for the market list only, (b) change the shared helper for all lists, (c) relax the acceptance test. I recommend (a). Which do you want?

The Stop hook lets this turn end and shows the user a warning that the gate is not green.

**Step 6 — verify, then look at the screen**

```
$ python3 scripts/test_gate.py verify
Lock integrity OK. Tests passed: npm test
```

Then open the screen in a real browser, in the populated and empty states, and check a screenshot of each.

**Final report**

> **Mode:** locked acceptance tests + real browser (UI feature).
> **Gate:** `test_gate.py verify` passed; 3 acceptance tests and 41 unit tests.
> **Red proof:** all three acceptance tests failed before implementation (list missing, wrong order, empty-state text missing).
> **Browser check:** populated and empty states opened in Chromium at 390 px and 1280 px; screenshots attached.
> **Not verified:** `src/market/api.ts` has no test that references it; the error state (API failure) was not part of the agreed behaviours and is untested.
