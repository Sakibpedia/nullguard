"""AST checks for null values slipping through ``dict.get`` defaults."""

from __future__ import annotations

import ast
from dataclasses import dataclass


@dataclass(frozen=True)
class Finding:
    """A single suspicious use of a possibly-null ``dict.get`` result."""

    path: str
    line: int
    column: int
    code: str
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}:{self.column}: {self.code}: {self.message}"


# Calling these on None is an immediate TypeError/AttributeError.
_UNSAFE_CALLS = frozenset({"dict", "len", "list", "set", "tuple", "sorted", "sum"})
_UNSAFE_METHODS = frozenset(
    {
        "get",
        "items",
        "keys",
        "values",
        "append",
        "extend",
        "update",
        "strip",
        "lstrip",
        "rstrip",
        "split",
        "lower",
        "upper",
        "startswith",
        "endswith",
        "format",
        "encode",
    }
)


class _ParentVisitor(ast.NodeVisitor):
    """Record the parent of every node so uses can be classified."""

    def __init__(self) -> None:
        self.parents: dict[ast.AST, ast.AST] = {}

    def visit(self, node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            self.parents[child] = node
            self.visit(child)


def _guarded_get(node: ast.expr) -> ast.Call | None:
    """Return a ``dict.get(key, literal_default)`` call, if ``node`` is one.

    A value wrapped in ``or ...`` or a conditional is deliberately normalized
    by the author and is not reported.
    """
    if not isinstance(node, ast.Call):
        return None
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "get":
        return None
    if len(node.args) != 2:
        return None
    default = node.args[1]
    if isinstance(default, ast.Constant) and default.value is None:
        return None
    if not isinstance(default, (ast.Dict, ast.List, ast.Tuple, ast.Set, ast.Constant)):
        return None
    return node


def _usage(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> str | None:
    """Describe what is done to ``node``, or None if the use looks safe."""
    parent = parents.get(node)
    if isinstance(parent, ast.Attribute) and parent.value is node:
        if parent.attr in _UNSAFE_METHODS:
            return f".{parent.attr}()"
        return None
    if isinstance(parent, ast.Call):
        if isinstance(parent.func, ast.Name) and parent.func.id in _UNSAFE_CALLS:
            if node in parent.args:
                return f"{parent.func.id}()"
        return None
    if isinstance(parent, ast.Subscript) and parent.value is node:
        return "subscript"
    if isinstance(parent, (ast.For, ast.comprehension)) and parent.iter is node:
        return "iteration"
    return None


def _guarded_names(tree: ast.AST) -> set[str]:
    """Names whose None-ness is already checked in the tree.

    An ``isinstance(name, dict)`` test or a truthiness/``is not None`` check
    before the use makes the pattern safe, so those names are skipped.
    """
    guarded: set[str] = set()
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "isinstance"
            and node.args
            and isinstance(node.args[0], ast.Name)
        ):
            guarded.add(node.args[0].id)
        if not isinstance(node, (ast.If, ast.IfExp)):
            continue
        test = node.test
        if isinstance(test, ast.Name):
            guarded.add(test.id)
        elif isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
            if isinstance(test.operand, ast.Name):
                guarded.add(test.operand.id)
        elif isinstance(test, ast.Compare) and isinstance(test.left, ast.Name):
            for op, comparator in zip(test.ops, test.comparators):
                if (
                    isinstance(op, (ast.IsNot, ast.NotEq))
                    and isinstance(comparator, ast.Constant)
                    and comparator.value is None
                ):
                    guarded.add(test.left.id)
    return guarded


def check_source(source: str, path: str = "<string>") -> list[Finding]:
    """Return the suspicious ``.get`` uses in ``source``.

    The check is intentionally heuristic: ``dict.get(key, default)`` returns
    None when the key is present with a null value, so a literal default does
    not guarantee a usable value. It does not try to prove whether the input
    can actually contain nulls.
    """
    tree = ast.parse(source)
    visitor = _ParentVisitor()
    visitor.visit(tree)
    parents = visitor.parents
    guarded = _guarded_names(tree)

    bindings: dict[str, list[ast.Call]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            value = _guarded_get(node.value)
            for target in node.targets:
                if isinstance(target, ast.Name) and value is not None:
                    bindings.setdefault(target.id, []).append(value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            value = _guarded_get(node.value) if node.value is not None else None
            if value is not None:
                bindings.setdefault(node.target.id, []).append(value)

    findings: list[Finding] = []
    seen: set[tuple[int, int, str]] = set()

    def add(node: ast.AST, code: str, message: str) -> None:
        key = (node.lineno, node.col_offset, code)
        if key not in seen:
            seen.add(key)
            findings.append(Finding(path, node.lineno, node.col_offset, code, message))

    # Direct chained calls: obj.get("key", {}).get("other") / dict(obj.get(...)).
    for node in ast.walk(tree):
        call = _guarded_get(node)
        if call is None:
            continue
        receiver = call.func.value
        if isinstance(receiver, ast.Name) and receiver.id in guarded:
            continue
        usage = _usage(call, parents)
        if usage is not None:
            add(
                call,
                "NG002",
                f"chained {usage} on .get(key, literal) - an explicit null value makes it None",
            )

    # Bound values used later in the same module/function.
    for node in ast.walk(tree):
        if not isinstance(node, ast.Name) or not isinstance(node.ctx, ast.Load):
            continue
        if node.id not in bindings or node.id in guarded:
            continue
        usage = _usage(node, parents)
        if usage is not None:
            add(
                node,
                "NG001",
                f"{node.id!r} may be None if the key has a null value; {usage} would fail",
            )

    return sorted(findings, key=lambda f: (f.line, f.column, f.code))
