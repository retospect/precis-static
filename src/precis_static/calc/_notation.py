"""Expand SymPy's repeating decimals and postfix factorials in linear passes."""

from __future__ import annotations

import tokenize
from collections import defaultdict
from typing import Any

from sympy.parsing import sympy_parser

_Token = tuple[int, str]


def _decimals(
    tokens: list[_Token], local: dict[str, Any], names: dict[str, Any]
) -> list[_Token]:
    # A repeated decimal ends at its first closing bracket. Within each
    # disjoint slice SymPy can copy the accumulated prefix at most once.
    result: list[_Token] = []
    start = 0
    for i, token in enumerate(tokens):
        if token == (tokenize.OP, "]"):
            result.extend(
                sympy_parser.repeated_decimals(tokens[start : i + 1], local, names)
            )
            start = i + 1
    result.extend(tokens[start:])
    return result


def _factorial_prefixes(tokens: list[_Token]) -> dict[int, list[str]]:
    prefixes: dict[int, list[str]] = defaultdict(list)
    starts: list[int] = []
    operand = -1
    i = 0
    while i < len(tokens):
        kind, word = tokens[i]
        if word == "!":
            if operand < 0:
                raise tokenize.TokenError("factorial needs an operand")
            double = i + 1 < len(tokens) and tokens[i + 1][1] == "!"
            prefixes[operand].append("factorial2" if double else "factorial")
            i += 2 if double else 1
            operand = -1
            continue
        if word == "(":
            starts.append(i - 1 if i and tokens[i - 1][0] == tokenize.NAME else i)
            operand = -1
        elif word == ")":
            operand = starts.pop() if starts else -1
        else:
            operand = i if kind in (tokenize.NAME, tokenize.NUMBER) else -1
        i += 1
    return prefixes


def _factorials(
    tokens: list[_Token], local: dict[str, Any], names: dict[str, Any]
) -> list[_Token]:
    # Record where wrappers open, then emit the result once. SymPy's
    # factorial_notation copies all preceding tokens at each exclamation.
    if not any(word == "!" for _, word in tokens):
        return tokens
    prefixes = _factorial_prefixes(tokens)
    result: list[_Token] = []
    for i, token in enumerate(tokens):
        for name in reversed(prefixes.get(i, [])):
            result.extend(((tokenize.NAME, name), (tokenize.OP, "(")))
        if token[1] == "!":
            if i == 0 or tokens[i - 1][1] != "!":
                result.append((tokenize.OP, ")"))
        else:
            result.append(token)
    return result


_TRANSFORMS = (
    sympy_parser.lambda_notation,
    sympy_parser.auto_symbol,
    _decimals,
    sympy_parser.auto_number,
    _factorials,
    sympy_parser.convert_xor,
)
