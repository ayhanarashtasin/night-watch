# Deterministic rule engine

**Official basis:** RL §§1.1–1.6, 1.7, 2; PS §§8.2,10.2. Policy on combining several matching rules is unresolved in the supplied PDFs; see DECISIONS.md D-01 and D-02. Keep the policy separate from condition evaluation.

## 1. Input, output and state boundary

Inputs: immutable CompiledRuleset and a FactReader bound to current event and pre-event BankState. Output: RuleResult with final pre-capacity MoneyDecision, ordered reason codes, ordered matched CompiledRule tuple, recognized built-in/feature facts. No ledger mutations, hold reservations or freeze inside the evaluator. The processor applies capacity/freeze and ledger effects after the rule result. `facts` must represent pre-event available balance, not balance_after.

## 2. Evaluation algorithm

```python
def evaluate_rules(ruleset, reader):
    enabled = sorted((r for r in ruleset.rules if r.enabled),
                     key=lambda r: (r.priority, r.id))
    # Read ALL enabled referenced facts, independent of short circuit/stop.
    echo = reader.echo(ruleset.referenced_facts)
    matched = []
    for rule in enabled:
        if eval_condition(rule.when, reader):
            matched.append(rule)
            if rule.stop:
                break
    decision, reasons = combine_matches(tuple(matched), ruleset)
    return RuleResult(decision, reasons, tuple(matched), echo)
```

Lower priority first; ties use ascending code-point order of exact rule IDs, not locale/case-fold order or source list order. Disabled rules skipped completely. A nonmatching stop rule does not stop evaluation. Empty matches use default decision and reason. Default is not an extra matching rule. Preserve matched IDs in evaluation order, no sorting after match. `combine_matches` is an isolated policy; freeze is applied by the ledger pipeline if final decision DECLINE and any matched DECLINE rule requests freeze. Facts still include features from enabled later rules even if a stop prevented evaluating them.

## 3. Boolean groups

`all`: all children true; empty all true. `any`: at least one child true; empty any false. `not`: logical complement of child. Leaf evaluation must always return bool, no third value and no exception. Logical short-circuit is allowed only after fact collection requirements are met. Invalid AST structure is compiler failure, not an excuse to crash during money processing.

## 4. Operators (strict JSON semantics)

| Operator | Required input | Result |
|---|---|---|
| eq | present fact and same JSON type value | Exact equality; strings case-sensitive, no trim |
| neq | present fact and same JSON type value | Exact inequality |
| gt/gte/lt/lte | number fact, integer literal; bool not number | Numeric comparison, arbitrary integer precision |
| in | array literal | Fact equals at least one element by strict type equality |
| not_in | array literal | Fact equals none of elements by strict type equality |
| contains_any | present string fact, array of strings | NFC then lowercase both sides, substring match |
| is_missing | any, literal ignored | True exactly when missing/null |

For all except is_missing: missing/null or incompatible fact/value type -> false (including neq and not_in). For membership, differently typed individual elements never equal the fact; mixed-type list is allowed. Empty in false; empty not_in true for present valid fact. Empty contains_any false; empty string element matches every present string. Non-string contains_any fact false. No trimming, accent folding, regex or whole-word matching. `unicodedata.normalize('NFC', s).lower()`; do not use casefold in place of lower. Strict booleans `type(v) is bool`, integers `type(v) is int`, strings `type(v) is str`; use type tags for distinct counts/equality. Number values may exceed 32-bit. A numeric-looking string remains string.

Example pseudocode:

```python
def leaf(fact, op, value):
    if op == 'is_missing': return fact is MISSING or fact is None
    if fact is MISSING or fact is None: return False
    if op in ('eq', 'neq'):
        if not same_json_type(fact, value): return False
        equal = strict_equal(fact, value)
        return equal if op == 'eq' else not equal
    if op in ('gt','gte','lt','lte'):
        if type(fact) is not int or type(value) is not int: return False
        return exact_numeric_compare(op, fact, value)
    if op in ('in','not_in'):
        if type(value) is not list: return False
        found = any(strict_equal(fact, x) for x in value)
        return found if op == 'in' else not found
    if op == 'contains_any':
        if type(fact) is not str or type(value) is not list: return False
        if any(type(x) is not str for x in value): return False
        return any(nfc_lower(x) in nfc_lower(fact) for x in value)
    return False
```

This is a design sketch, not executable code. Use strict comparisons for feature filters too. Preserve MISSING internally or use None consistently (operator semantics equate absent/null; use explicit key presence for validation). Do not call Python eval on any rule.

## 5. Truth table and regression cases

| Fact | Condition | Expected |
|---|---|---|
| null | neq "BD" | false |
| absent | not_in ["BD"] | false |
| null | is_missing | true |
| null | not(eq "BD") | true |
| true | eq 1 | false |
| true | neq 1 | false |
| true | gt 0 | false |
| "7000" | eq 7000 | false |
| "Dhaka " | eq "Dhaka" | false |
| "DHAKA" | eq "Dhaka" | false |
| "DHAKA" | contains_any ["dhaka"] | true |
| "" | is_missing | false |
| "" | contains_any [""] | true |
| 7 | in ["7",7] | true |
| 7 | not_in ["7"] | true |
| 7 | in [] | false |
| 7 | not_in [] | true |
| 50000 | gte 50000 | true |
| 50000 | gt 50000 | false |

Test Unicode canonical equivalence (e.g. precomposed and decomposed characters) only for contains_any, not equality. Test all four group forms and multiple levels. Unknown keywords resolve missing; `not` and `is_missing` can intentionally match unknown facts. Do not fail compilation simply because keyword unknown.

## 6. Match combination — RESOLVED by organizer clarification (10 Dec 2026)

**Official:** strictest matched decision wins (DECLINE > HOLD > APPROVE); `reason_codes` contains reasons only from matched rules whose decision is the winning decision. Implemented in `app/rules.py::combine`. The text below is the earlier provisional analysis, kept for history.


The PDFs explicitly specify order, stop, default and freeze condition, but do not explicitly define multi-match decision precedence or reason deduplication/NONE handling. The integrator should verify with official Night 0 or organizer. Proposed temporary policy, until verified: strongest matched decision DECLINE > HOLD > APPROVE; collect reason codes from all matched rules in first-seen evaluation order (deduplicate exact codes; omit NONE when any actual fraud reason exists; if none use [NONE]). Use default only if zero matches. This is **not an official fact**. Put in `app/rule_policy.py` with tests labeled provisional; change one helper if official clarification differs. Do not use default to override matches or use reason to infer severity. Preserve matched_rules regardless of chosen final decision. No freeze except processor step 6. Capacity override replaces reason_codes only, preserves matched_rules and facts.

## 7. Acceptance

All operator truth cases, group recursion, unknown facts, strict types, sorting, stop/nonstop, disabled rules, empty ruleset/default and enabled fact echo are tested. Include known single-match and multi-match tests separately; mark policy-dependent results until resolved. No exceptions on valid rules. No mutation of ledger, event, history or compiled rule objects. Replaying same event/facts/rules yields same deterministic result.
