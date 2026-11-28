"""Tests for the AST checker."""

from nullguard import check_source


def test_flags_assignment_then_method_call() -> None:
    source = """def f(record):
    creds = record.get("credentials", {})
    return creds.get("token")
"""
    findings = check_source(source)
    assert len(findings) == 1
    assert findings[0].code == "NG001"
    assert findings[0].line == 3
    assert "creds" in findings[0].message


def test_flags_dict_call_on_get_result() -> None:
    source = """def f(entry):
    return dict(entry.get("credentials", {}))
"""
    findings = check_source(source)
    assert [f.code for f in findings] == ["NG002"]
    assert "dict()" in findings[0].message


def test_flags_chained_get() -> None:
    source = """def f(event):
    return event.get("attributes", {}).get("pod")
"""
    findings = check_source(source)
    assert [f.code for f in findings] == ["NG002"]


def test_flags_iteration_of_get_result() -> None:
    source = """def f(data):
    for row in data.get("rows", []):
        print(row)
"""
    findings = check_source(source)
    assert [f.code for f in findings] == ["NG002"]
    assert "iteration" in findings[0].message


def test_flags_string_method_on_get_result() -> None:
    source = """def f(payload):
    name = payload.get("name", "")
    return name.strip()
"""
    findings = check_source(source)
    assert [f.code for f in findings] == ["NG001"]
    assert ".strip()" in findings[0].message


def test_flags_subscript_of_get_result() -> None:
    source = """def f(payload):
    config = payload.get("config", {})
    return config["key"]
"""
    findings = check_source(source)
    assert [f.code for f in findings] == ["NG001"]
    assert "subscript" in findings[0].message


def test_ignores_or_normalized_value() -> None:
    source = """def f(event):
    attrs = event.get("attributes", {}) or {}
    return attrs.get("pod")
"""
    assert check_source(source) == []


def test_ignores_conditional_normalized_value() -> None:
    source = """def f(event):
    attrs = event.get("attributes", {}) if event else {}
    return attrs.get("pod")
"""
    assert check_source(source) == []


def test_ignores_explicit_none_default() -> None:
    source = """def f(event):
    attrs = event.get("attributes", None)
    return attrs.get("pod")
"""
    assert check_source(source) == []


def test_ignores_non_literal_default() -> None:
    source = """def f(event, fallback):
    attrs = event.get("attributes", fallback)
    return attrs.get("pod")
"""
    assert check_source(source) == []


def test_ignores_safe_use_of_bound_value() -> None:
    source = """def f(event):
    attrs = event.get("attributes", {})
    return str(attrs)
"""
    assert check_source(source) == []


def test_ignores_isinstance_guarded_value() -> None:
    source = """def f(stored):
    credentials = stored.get("credentials", {})
    if isinstance(credentials, dict):
        return credentials.get("port")
    return None
"""
    assert check_source(source) == []


def test_ignores_truthiness_guarded_value() -> None:
    source = """def f(payload):
    attrs = payload.get("attributes", {})
    if attrs:
        return attrs.get("pod")
    return None
"""
    assert check_source(source) == []


def test_ignores_is_not_none_guarded_chain() -> None:
    source = """def f(result):
    status = result.get("status", {})
    return status.get("cluster") if status is not None else "ok"
"""
    assert check_source(source) == []


def test_reports_given_path_and_column() -> None:
    source = """def f(record):
    creds = record.get("credentials", {})
    return creds.get("token")
"""
    (finding,) = check_source(source, "app.py")
    assert finding.path == "app.py"
    assert finding.column == 11


def test_no_duplicate_findings_for_repeated_use() -> None:
    source = """def f(record):
    creds = record.get("credentials", {})
    return creds.get("a"), creds.get("b")
"""
    findings = check_source(source)
    assert len(findings) == 2


def test_multiple_bindings_are_reported() -> None:
    source = """def f(a, b):
    first = a.get("x", {})
    second = b.get("y", [])
    return first.get("k"), len(second)
"""
    assert [f.line for f in check_source(source)] == [4, 4]
