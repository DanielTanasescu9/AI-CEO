# Declarative event conditions

`aiceo/event_rules.py` evaluates bounded JSON predicates. It has no database,
clock, network, template expansion, code evaluation or execution authority. A
matching result is input to the existing event admission controls; it is never
an approval, tool grant or permission to contact an external recipient.

## Public Python interface

```python
normalize(condition) -> dict
evaluate(condition, envelope) -> {"matched": bool, "checks": int}
normalize_data(value) -> detached_bounded_JSON_value
validate_envelope(envelope) -> detached_bounded_dict
```

Invalid definitions or data raise `RuleError`, a `ValueError` subclass. Public
operations reject custom Python objects, container/scalar subclasses, non-finite
numbers, invalid UTF-8 text and values outside the documented bounds. They do
not mutate the caller's objects. There is no shared mutable evaluation state.

`validate_envelope` requires a JSON object and applies the generic byte/tree
bounds. The event ingestion layer is responsible for its exact required fields,
source identity, provenance, expiry, authorization and classification. Generic
JSON validation alone does not authenticate an event. The HTTP parser remains
responsible for rejecting duplicate JSON keys before creating a dictionary.

## Condition language

A leaf predicate has exactly three fields:

```json
{
  "path": ["data", "status"],
  "op": "eq",
  "value": "paid"
}
```

A condition group has exactly one field: `all`, `any` or `not`.

```json
{
  "all": [
    {"path": ["event_type"], "op": "eq", "value": "application.callback"},
    {"path": ["data", "status"], "op": "eq", "value": "paid"},
    {"path": ["data", "amount"], "op": "gte", "value": 100}
  ]
}
```

`all` and `any` require one to sixteen child conditions. `not` requires one
condition object. Empty groups, mixed group/leaf fields, multiple group keys
and unknown fields are rejected. Evaluation preserves the written order and
short-circuits when the logical result is known. Both complete inputs are
validated before evaluation, so an invalid later branch cannot hide behind an
earlier matching branch.

### Paths

Paths are explicit arrays of one to eight nonempty strings. The first segment
must be `event_type`, `source_kind`, `source_id`, `subject` or `data`. Every
segment is at most 64 UTF-8 bytes.

Traversal uses dictionary keys only. A dot is an ordinary character in a key;
it is not a dotted expression. The string `"0"` is an ordinary dictionary key;
it does not index an array. There are no attributes, wildcards, recursive paths,
JSONPath expressions, regular expressions, functions or executable statements.
Looking up a key named `__class__` reads only that literal key if it is present
in the data; it cannot access a Python class or object property.

### Operators

| Operator | Required condition value | Behavior |
|---|---|---|
| `eq` | JSON scalar | JSON scalar type and value equality. |
| `ne` | JSON scalar | JSON scalar type/value inequality, only when a scalar is present. |
| `in` | List of 1–16 JSON scalars | Exact typed equality against any listed choice. |
| `exists` | Boolean | Tests whether the complete dictionary path is present. |
| `gt` / `gte` | Finite integer or float | Numeric greater-than / greater-than-or-equal. |
| `lt` / `lte` | Finite integer or float | Numeric less-than / less-than-or-equal. |
| `contains` | JSON scalar | Literal case-sensitive substring for strings, or typed scalar membership for arrays. |

JSON scalars are strings, integers, finite floats, booleans and `null`. Equality
uses JSON types: `true`, numeric `1` and string `"1"` are distinct values.
Integer `1` and float `1.0` are both JSON numbers and compare equal, including
after a browser JSON round trip. Numeric inequalities also accept integer/float
combinations; booleans and numeric strings are not numbers for any comparison.
Case and Unicode representation are preserved.
No case folding, whitespace normalization or numeric/string conversion occurs.

`contains` with a string source requires a string needle. Empty strings follow
ordinary literal substring semantics and match every present string. With an
array source, `contains` checks its scalar entries; it does not recursively
search nested arrays or objects. Object/array equality is outside this language.

### Missing values and negation

Missing dictionary paths and inappropriate source types yield an internal
**unknown** result for ordinary predicates. `not unknown` remains unknown, and
an unknown final result does not match. Consequently, an absent `data.status`
does not satisfy either `status != "paid"` or `not(status == "paid")`.

Existence checks deliberately distinguish absence from a present value. A
present `null` satisfies `exists: true`; only an absent path satisfies
`exists: false`. The logical negation of an existence test has the equivalent
explicit absence/presence meaning.

| Expression | Result |
|---|---|
| `all(true, unknown)` | Unknown; no match. |
| `all(false, unknown)` | False. |
| `any(false, unknown)` | Unknown; no match. |
| `any(true, unknown)` | True. |
| `not(unknown)` | Unknown; no match. |

An explicitly false branch can establish the result of `all` even if another
branch is unknown. Its surrounding `not` can therefore be true. This is ordinary
three-valued logical evaluation, not an implicit substitution for missing data.

## Bounds

| Component | Maximum |
|---|---:|
| Canonically serialized condition | 8,192 UTF-8 bytes |
| Condition depth, including the root and leaf | 5 |
| Total condition nodes, including groups | 64 |
| Predicate leaves | 32 |
| Children in an `all`/`any` group | 16 |
| Choices in `in` | 16 |
| String literal in a predicate | 512 UTF-8 bytes |
| Path segments / bytes per segment | 8 / 64 |
| Canonically serialized event JSON | 16,384 UTF-8 bytes |
| Event key/index edges below its root | 8 |
| Event JSON value nodes | 1,024 |
| Members/items in an event object/array | 64 |
| Event string / object key | 8,192 / 128 UTF-8 bytes |
| Integer precision guard | 4,096 bits |

The event byte budget includes JSON string escaping, object keys, punctuation
and separators. The validator counts while copying and stops at the first
exceeded bound. It does not recursively walk an unbounded input before checking
its size. Cycles fail the depth bound. The independent integer precision guard
prevents pathological Python integers from causing expensive decimal conversion.

`checks` reports the number of predicate leaves actually evaluated, from one
through thirty-two for a valid condition. It does not count source validation,
individual membership choices or group nodes. This is a deterministic local
evaluation receipt, not a CPU quota or proof of source truth.

## Verification scope

`tests/test_milestone31_rules.py` covers typed equality, numeric comparisons,
membership, literal containment, presence/null/missing behavior, three-valued
groups, short-circuit counts, maximum depth/leaves/nodes/bytes, oversized and
cyclic input, Unicode and non-finite rejection, dictionary-only paths, hostile
strings treated as data, rejected custom Python methods, detached copies and
repeatable concurrent evaluation.

The focused module has **144 passing cases**. These are pure deterministic
predicate tests. They do not claim callback authentication, persisted event
delivery, budget admission, provider execution or browser qualification; those
belong to the source, API, delivery and integration tests recorded in
the root master handover.
