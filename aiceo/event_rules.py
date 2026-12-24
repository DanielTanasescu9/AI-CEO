"""Pure bounded event predicates; data never becomes code or execution authority.

Only parsed JSON built-ins are accepted. Paths traverse dictionary keys, never
attributes or expressions. Missing or unsuitable values remain unknown under
negation rather than accidentally satisfying a rule. This module has no clock,
database, network, execution, permission or template-expansion responsibility.
"""
from __future__ import annotations

import json
import math


MAX_CONDITION_BYTES = 8192
MAX_EVENT_BYTES = 16384
MAX_CONDITION_DEPTH = 5
MAX_CONDITION_NODES = 64
MAX_CONDITION_LEAVES = 32
MAX_GROUP_ITEMS = 16
MAX_LITERAL_ITEMS = 16
MAX_LITERAL_BYTES = 512
MAX_PATH_SEGMENTS = 8
MAX_PATH_SEGMENT_BYTES = 64
MAX_JSON_DEPTH = 8
MAX_JSON_NODES = 1024
MAX_JSON_ITEMS = 64
MAX_JSON_STRING_BYTES = 8192
MAX_JSON_KEY_BYTES = 128
PATH_ROOTS = frozenset(('event_type', 'source_kind', 'source_id', 'subject', 'data'))
OPERATORS = frozenset(('eq', 'ne', 'in', 'exists', 'gt', 'gte', 'lt', 'lte', 'contains'))
_GROUPS = frozenset(('all', 'any', 'not'))
_NUMERIC = frozenset(('gt', 'gte', 'lt', 'lte'))
_MISSING = object()
_UNKNOWN = object()


class RuleError(ValueError):
    """A rule or event exceeds the supported declarative JSON contract."""


def _bytes(text, limit, label):
    if type(text) is not str:
        raise RuleError(label + ' must be a string')
    # Character count is an inexpensive upper guard before UTF-8 allocation.
    if len(text) > limit:
        raise RuleError(label + ' exceeds its byte limit')
    try:
        raw = text.encode('utf-8')
    except UnicodeError:
        raise RuleError(label + ' must contain valid UTF-8 text') from None
    if len(raw) > limit:
        raise RuleError(label + ' exceeds its byte limit')
    return text


def _scalar(value, string_limit=MAX_LITERAL_BYTES):
    kind = type(value)
    if value is None or kind is bool:
        return value
    if kind is str:
        return _bytes(value, string_limit, 'JSON string')
    if kind is int:
        # Guard pathological Python integers before any decimal serialization.
        # Ordinary parsed JSON can never need this much precision for a trigger.
        if value.bit_length() > 4096:
            raise RuleError('JSON integer exceeds the supported precision bound')
        return value
    if kind is float and math.isfinite(value):
        return value
    raise RuleError('Expected a finite JSON scalar')


def _encoded(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False,
                          sort_keys=True, separators=(',', ':')).encode('utf-8')
    except (TypeError, ValueError, UnicodeError, OverflowError, RecursionError):
        raise RuleError('Invalid or oversized JSON value') from None


def normalize_data(value):
    """Return a detached JSON value within the event byte/tree/collection bounds.

    The root has depth zero; at most eight key/index edges are permitted below
    it. Shared values are copied, cycles fail the depth bound, and custom Python
    objects/subclasses are rejected before invoking their methods.
    """
    nodes = 0
    used = 0

    def add(size):
        nonlocal used
        used += size
        if used > MAX_EVENT_BYTES:
            raise RuleError('Event JSON exceeds the byte limit')

    def copy(item, depth):
        nonlocal nodes
        nodes += 1
        if nodes > MAX_JSON_NODES:
            raise RuleError('Event JSON exceeds the node limit')
        if depth > MAX_JSON_DEPTH:
            raise RuleError('Event JSON exceeds the depth limit')
        kind = type(item)
        if kind is dict:
            if len(item) > MAX_JSON_ITEMS:
                raise RuleError('Event object exceeds the member limit')
            add(2 + max(0, len(item) - 1))
            result = {}
            for key, child in item.items():
                _bytes(key, MAX_JSON_KEY_BYTES, 'Event object key')
                add(len(_encoded(key)) + 1)
                result[key] = copy(child, depth + 1)
            return result
        if kind is list:
            if len(item) > MAX_JSON_ITEMS:
                raise RuleError('Event array exceeds the item limit')
            add(2 + max(0, len(item) - 1))
            return [copy(child, depth + 1) for child in item]
        result = _scalar(item, MAX_JSON_STRING_BYTES)
        add(len(_encoded(result)))
        return result

    return copy(value, 0)


def validate_envelope(envelope):
    """Validate a bounded event object; source/authentication checks are separate.

    This intentionally does not invent a fixed source envelope schema. The
    event ingestion layer owns required fields, source provenance and authority.
    """
    if type(envelope) is not dict:
        raise RuleError('Event envelope must be a JSON object')
    return normalize_data(envelope)


def normalize(condition):
    """Normalize a strict bounded predicate tree without interpreting any data."""
    nodes = 0
    leaves = 0

    def visit(node, depth):
        nonlocal nodes, leaves
        nodes += 1
        if nodes > MAX_CONDITION_NODES:
            raise RuleError('Condition exceeds the node limit')
        if depth > MAX_CONDITION_DEPTH:
            raise RuleError('Condition exceeds the depth limit')
        if type(node) is not dict:
            raise RuleError('Each condition must be an object')
        if len(node) > 3:
            raise RuleError('Unknown condition fields')
        if any(type(key) is not str for key in node):
            raise RuleError('Condition keys must be strings')
        groups = _GROUPS.intersection(node)
        if groups:
            if len(node) != 1 or len(groups) != 1:
                raise RuleError('A condition group must have exactly one operator')
            group = next(iter(groups))
            children = node[group]
            if group == 'not':
                return {'not': visit(children, depth + 1)}
            if type(children) is not list or not 1 <= len(children) <= MAX_GROUP_ITEMS:
                raise RuleError('Condition groups require one to sixteen children')
            return {group: [visit(child, depth + 1) for child in children]}
        if set(node) != {'path', 'op', 'value'}:
            raise RuleError('A predicate requires exactly path, op and value')
        leaves += 1
        if leaves > MAX_CONDITION_LEAVES:
            raise RuleError('Condition exceeds the predicate limit')
        path = node['path']
        if type(path) is not list or not 1 <= len(path) <= MAX_PATH_SEGMENTS:
            raise RuleError('Predicate path must contain one to eight dictionary keys')
        path = [_bytes(key, MAX_PATH_SEGMENT_BYTES, 'Path segment') for key in path]
        if any(not key for key in path) or path[0] not in PATH_ROOTS:
            raise RuleError('Predicate path has an empty key or unsupported root')
        operator = node['op']
        if type(operator) is not str or operator not in OPERATORS:
            raise RuleError('Unsupported predicate operator')
        value = node['value']
        if operator == 'exists':
            if type(value) is not bool:
                raise RuleError('exists requires a Boolean value')
        elif operator == 'in':
            if type(value) is not list or not 1 <= len(value) <= MAX_LITERAL_ITEMS:
                raise RuleError('in requires one to sixteen scalar choices')
            value = [_scalar(item) for item in value]
        else:
            value = _scalar(value)
            if operator in _NUMERIC and type(value) not in (int, float):
                raise RuleError('Numeric comparison requires a finite number')
        return {'path': path, 'op': operator, 'value': value}

    normalized = visit(condition, 1)
    if len(_encoded(normalized)) > MAX_CONDITION_BYTES:
        raise RuleError('Condition JSON exceeds the byte limit')
    return normalized


def _lookup(envelope, path):
    value = envelope
    for key in path:
        if type(value) is not dict or key not in value:
            return _MISSING
        value = value[key]
    return value


def _is_scalar(value):
    return value is None or type(value) in (bool, int, float, str)


def _equal(left, right):
    # JSON has one number type. Integer 1 and float 1.0 compare as numbers,
    # including after a browser JSON round trip; Boolean True is never numeric.
    same_type = type(left) is type(right) or (type(left) in (int, float) and type(right) in (int, float))
    return same_type and left == right


def evaluate(condition, envelope):
    """Return whether a valid event matches and the count of evaluated leaves.

    Both inputs are fully validated before short-circuit evaluation. Missing or
    inappropriate types produce an unknown predicate; ``not unknown`` stays
    unknown. ``exists`` deliberately observes presence, including present null.
    """
    condition = normalize(condition)
    envelope = validate_envelope(envelope)
    checks = 0

    def predicate(node):
        nonlocal checks
        checks += 1
        actual = _lookup(envelope, node['path'])
        operator, expected = node['op'], node['value']
        if operator == 'exists':
            return (actual is not _MISSING) == expected
        if actual is _MISSING:
            return _UNKNOWN
        if operator in ('eq', 'ne', 'in'):
            if not _is_scalar(actual):
                return _UNKNOWN
            if operator == 'in':
                return any(_equal(actual, candidate) for candidate in expected)
            equal = _equal(actual, expected)
            return equal if operator == 'eq' else not equal
        if operator in _NUMERIC:
            if type(actual) not in (int, float):
                return _UNKNOWN
            if operator == 'gt':
                return actual > expected
            if operator == 'gte':
                return actual >= expected
            if operator == 'lt':
                return actual < expected
            return actual <= expected
        if operator == 'contains':
            if type(actual) is str and type(expected) is str:
                return expected in actual
            if type(actual) is list:
                return any(_is_scalar(item) and _equal(item, expected) for item in actual)
            return _UNKNOWN
        raise RuleError('Unsupported predicate operator')  # Defensive invariant.

    def visit(node):
        if 'not' in node:
            result = visit(node['not'])
            return _UNKNOWN if result is _UNKNOWN else not result
        for group in ('all', 'any'):
            if group not in node:
                continue
            unknown = False
            for child in node[group]:
                result = visit(child)
                if result is _UNKNOWN:
                    unknown = True
                elif group == 'all' and result is False:
                    return False
                elif group == 'any' and result is True:
                    return True
            return _UNKNOWN if unknown else group == 'all'
        return predicate(node)

    return {'matched': visit(condition) is True, 'checks': checks}
