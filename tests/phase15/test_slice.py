"""Mock: nothing (phase-15.md). Slicing runs against real source strings and long fixture
files in tmp_path — no monkeypatched ast, no stubbed parsing.
"""
import ast

from vibe import slice as slice_mod

MODULE = '''"""A sample module."""
import os
import json as j
from . import helper


CONST = 1


def foo(a, b):
    return os.path.join(a, b)


def bar():
    return j.dumps({})


class Widget:
    """A widget."""

    def __init__(self, name):
        self.name = name

    def render(self):
        return helper.fmt(self.name)

    def other(self):
        return 42
'''


def test_slice_python_extracts_only_the_requested_function():
    sliced, ok = slice_mod.slice_python(MODULE, {"foo"})

    assert ok
    assert "def foo(a, b):" in sliced
    assert "def bar" not in sliced
    assert "class Widget" not in sliced
    ast.parse(sliced)  # still valid Python, nothing else


def test_slice_python_includes_only_the_import_actually_used():
    sliced, ok = slice_mod.slice_python(MODULE, {"foo"})

    assert ok
    assert "import os" in sliced
    assert "import json as j" not in sliced
    assert "from . import helper" not in sliced


def test_slice_python_method_includes_enclosing_class_header_only():
    sliced, ok = slice_mod.slice_python(MODULE, {"Widget.render"})

    assert ok
    assert "class Widget:" in sliced
    assert "def render(self):" in sliced
    assert "def __init__" not in sliced
    assert "def other" not in sliced
    assert "from . import helper" in sliced  # render() uses helper.fmt
    ast.parse(sliced)


def test_slice_python_bare_class_name_includes_whole_class():
    sliced, ok = slice_mod.slice_python(MODULE, {"Widget"})

    assert ok
    assert "def __init__" in sliced
    assert "def render" in sliced
    assert "def other" in sliced


def test_slice_python_multiple_methods_of_same_class_share_one_header():
    sliced, ok = slice_mod.slice_python(MODULE, {"Widget.render", "Widget.other"})

    assert ok
    assert sliced.count("class Widget:") == 1
    assert "def render(self):" in sliced
    assert "def other(self):" in sliced
    ast.parse(sliced)


def test_slice_python_no_symbols_requested_is_not_ok():
    sliced, ok = slice_mod.slice_python(MODULE, set())

    assert sliced is None
    assert ok is False


def test_slice_python_unknown_symbol_is_not_ok():
    sliced, ok = slice_mod.slice_python(MODULE, {"nope"})

    assert sliced is None
    assert ok is False


def test_slice_python_syntax_error_is_not_ok():
    sliced, ok = slice_mod.slice_python("def broken(:\n", {"broken"})

    assert sliced is None
    assert ok is False


def test_slice_a_1200_line_file_for_one_function_stays_under_60_lines(tmp_path):
    lines = ['"""Big module."""', "import os", ""]
    for i in range(400):
        lines += [f"def func_{i}(x):", f"    return os.path.join(str(x), '{i}')", ""]
    lines += ["def target(x):", "    return os.path.join(x, 'target')", ""]
    big_file = tmp_path / "big.py"
    text = "\n".join(lines)
    big_file.write_text(text, encoding="utf-8")
    assert len(text.splitlines()) > 1200

    sliced, ok = slice_mod.slice_python(text, {"target"})

    assert ok
    assert len(sliced.splitlines()) < 60
    ast.parse(sliced)
    assert "func_0" not in sliced


def test_python_signatures_lists_top_level_and_method_qualified_names():
    sigs = slice_mod.python_signatures(MODULE)

    names = dict(sigs)
    assert "def foo(a, b):" in names["foo"]
    assert "class Widget:" in names["Widget"]
    assert "def render(self):" in names["Widget.render"]


def test_python_signatures_syntax_error_returns_none():
    assert slice_mod.python_signatures("def broken(:\n") is None


def test_symbols_at_lines_maps_changed_lines_to_enclosing_function():
    foo_start = MODULE.index("def foo")
    foo_line = MODULE[:foo_start].count("\n") + 1

    symbols = slice_mod.symbols_at_lines(MODULE, [(foo_line + 1, foo_line + 1)])

    assert symbols == {"foo"}


def test_symbols_at_lines_maps_changed_lines_to_enclosing_method():
    render_start = MODULE.index("def render")
    render_line = MODULE[:render_start].count("\n") + 1

    symbols = slice_mod.symbols_at_lines(MODULE, [(render_line + 1, render_line + 1)])

    assert symbols == {"Widget.render"}


def test_symbols_at_lines_empty_ranges_returns_empty_set():
    assert slice_mod.symbols_at_lines(MODULE, []) == set()


JS_MODULE = """export function greet(name) {
  return `hi ${name}`;
}

function helper(x) {
  return x + 1;
}

const arrow = (a, b) => a + b;
"""


def test_slice_non_python_js_extracts_signature_line_only():
    sliced, ok, reason = slice_mod.slice_non_python(JS_MODULE, {"greet"}, ".js")

    assert ok
    assert reason is None
    assert "function greet(name)" in sliced
    assert "return `hi ${name}`" not in sliced  # signature only, no body
    assert "helper" not in sliced


def test_slice_non_python_no_confident_match_falls_back():
    sliced, ok, reason = slice_mod.slice_non_python(JS_MODULE, {"missing_symbol"}, ".js")

    assert sliced is None
    assert ok is False
    assert reason


def test_slice_non_python_unsupported_extension_falls_back():
    sliced, ok, reason = slice_mod.slice_non_python("puts 'hi'", {"anything"}, ".rb")

    assert sliced is None
    assert ok is False
    assert "unsupported" in reason


def test_slice_file_dispatches_python_via_ast():
    sliced, ok, reason = slice_mod.slice_file("mod.py", MODULE, {"foo"})

    assert ok and reason is None
    assert "def foo" in sliced


def test_slice_file_dispatches_non_python_via_regex():
    sliced, ok, reason = slice_mod.slice_file("app.js", JS_MODULE, {"greet"})

    assert ok
    assert "function greet" in sliced


def test_slice_file_labels_fallback_reason_for_python():
    sliced, ok, reason = slice_mod.slice_file("mod.py", MODULE, {"nope"})

    assert sliced is None
    assert ok is False
    assert reason
