import json
import re
import warnings
from pathlib import Path

import pytest

import gridwell

FIXTURES = Path(__file__).parent.parent / "fixtures"


def load_fixture(rel_path: str) -> str:
    return (FIXTURES / rel_path).read_text()


# ─── Parse tests ───


def test_parse_from_json():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    assert repr(table) == "<gridwell.Table: 1 column, 1 row>"


def test_parse_from_dict():
    json_str = load_fixture("minimal/minimal_1x1.json")
    d = json.loads(json_str)
    table = gridwell.Table.from_dict(d)
    assert repr(table) == "<gridwell.Table: 1 column, 1 row>"


def test_parse_ir_function():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.parse_ir(json_str)
    assert repr(table) == "<gridwell.Table: 1 column, 1 row>"


def test_parse_invalid_json():
    try:
        gridwell.Table.from_json("{ not valid }")
        assert False, "Should have raised"
    except ValueError as e:
        assert "parse" in str(e).lower() or "JSON" in str(e)


# ─── Validate tests ───


def test_validate_valid():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    errors = table.validate()
    assert errors == []


def test_validate_invalid():
    json_str = load_fixture("invalid/col_count_mismatch.json")
    table = gridwell.Table.from_json(json_str)
    errors = table.validate()
    assert len(errors) > 0


# ─── to_json round-trip ───


def test_to_json():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    output = table.to_json()
    # Should be valid JSON
    parsed = json.loads(output)
    assert parsed["ir_version"] == "1.0"


def test_to_json_keeps_a_node_of_an_unknown_type():
    d = json.loads(load_fixture("minimal/minimal_1x1.json"))
    future = {"type": "sparkline", "values": [1, 2.5, None], "options": {"a": [True]}}
    d["table"]["tbody"][0]["rows"][0]["cells"][0]["content"].append(future)
    table = gridwell.Table.from_dict(d)
    assert table.validate() == []
    back = json.loads(table.to_json())
    assert back["table"]["tbody"][0]["rows"][0]["cells"][0]["content"] == [
        {"type": "text", "value": "Hello"},
        future,
    ]


# ─── Text render tests ───


def test_render_html():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    html = table.render_html()
    assert "<table" in html


def test_render_latex():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    latex = table.render_latex()
    assert "\\begin{" in latex


def test_render_typst():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    typst = table.render_typst()
    assert "#table(" in typst or "table(" in typst


def test_render_rtf():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    rtf = table.render_rtf()
    assert rtf.startswith("{\\rtf1")


def test_render_svg():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    svg = table.render_svg()
    assert "<svg" in svg


def test_render_ansi():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    ansi = table.render_ansi()
    assert len(ansi) > 0


def test_render_pandoc():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    pandoc = table.render_pandoc()
    assert len(pandoc) > 0


def test_render_quarto():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    quarto = table.render_quarto()
    assert len(quarto) > 0


def test_render_by_name():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    html = table.render("html")
    assert "<table" in html


def test_render_unknown_format():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    try:
        table.render("nope")
        assert False, "Should have raised"
    except ValueError as e:
        assert "nope" in str(e)


# ─── Binary render tests ───


def test_render_docx():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    data = table.render_docx()
    assert isinstance(data, bytes)
    assert data[:4] == b"PK\x03\x04"  # ZIP magic


def test_render_xlsx():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    data = table.render_xlsx()
    assert isinstance(data, bytes)
    assert data[:4] == b"PK\x03\x04"
    # Without the default look's rules: a different workbook.
    bare = table.render_xlsx(base_styles=False)
    assert bare[:4] == b"PK\x03\x04" and bare != data


def test_render_pptx():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    data = table.render_pptx()
    assert isinstance(data, bytes)
    assert data[:4] == b"PK\x03\x04"
    # Without the default look's rules: a different slide.
    bare = table.render_pptx(base_styles=False)
    assert bare[:4] == b"PK\x03\x04" and bare != data


def test_render_png():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    data = table.render_png(system_fonts=False)
    assert isinstance(data, bytes)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    # Twice the zoom: twice the width (bytes 16-20 of the IHDR chunk).
    width = int.from_bytes(data[16:20], "big")
    larger = table.render_png(system_fonts=False, zoom=4)
    assert int.from_bytes(larger[16:20], "big") == 2 * width
    with pytest.raises(gridwell.InvalidOptionsError, match="zoom"):
        table.render_png(zoom=0)


def test_render_binary_by_name():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    data = table.render_binary("docx")
    assert isinstance(data, bytes)
    assert data[:4] == b"PK\x03\x04"


def test_render_binary_unknown():
    json_str = load_fixture("minimal/minimal_1x1.json")
    table = gridwell.Table.from_json(json_str)
    try:
        table.render_binary("pdf")
        assert False, "Should have raised"
    except ValueError as e:
        assert "pdf" in str(e)


# ─── Rendering refuses invalid IR ───

TEXT_RENDERERS = [
    "render_html",
    "render_latex",
    "render_typst",
    "render_rtf",
    "render_svg",
    "render_ansi",
    "render_pandoc",
    "render_quarto",
]
BINARY_RENDERERS = ["render_docx", "render_xlsx", "render_pptx", "render_png"]


def test_invalid_table_error_is_a_value_error():
    assert issubclass(gridwell.InvalidTableError, ValueError)


@pytest.mark.parametrize("method", TEXT_RENDERERS + BINARY_RENDERERS)
def test_renderers_refuse_invalid_ir(method):
    table = gridwell.Table.from_json(load_fixture("invalid/span_overflow_right.json"))
    with pytest.raises(gridwell.InvalidTableError) as exc:
        getattr(table, method)()
    msg = str(exc.value)
    assert "failed validation" in msg
    assert "[SPAN_OVERFLOW_RIGHT]" in msg


@pytest.mark.parametrize("fmt", ["html", "latex", "typst", "rtf", "svg", "ansi", "pandoc", "quarto"])
def test_render_by_name_refuses_invalid_ir(fmt):
    table = gridwell.Table.from_json(load_fixture("invalid/col_count_mismatch.json"))
    with pytest.raises(gridwell.InvalidTableError, match=r"\[COL_COUNT\]"):
        table.render(fmt)


@pytest.mark.parametrize("fmt", ["docx", "xlsx", "pptx", "png"])
def test_render_binary_by_name_refuses_invalid_ir(fmt):
    table = gridwell.Table.from_json(load_fixture("invalid/col_count_mismatch.json"))
    with pytest.raises(gridwell.InvalidTableError, match=r"\[COL_COUNT\]"):
        table.render_binary(fmt)


def test_unknown_format_still_reported_for_valid_table():
    table = gridwell.Table.from_json(load_fixture("minimal/minimal_1x1.json"))
    with pytest.raises(ValueError, match='unknown format "nope"'):
        table.render("nope")


def test_validate_returns_documented_rule_ids():
    table = gridwell.Table.from_json(load_fixture("invalid/span_overlap.json"))
    errors = table.validate()
    assert errors and all(e.startswith("[") for e in errors)
    assert any(e.startswith("[SPAN_OVERLAP]") for e in errors), errors


def test_warnings_name_what_a_format_cant_express():
    table = gridwell.Table.from_json(load_fixture("minimal/styles_borders.json"))
    latex = table.warnings("latex")
    assert len(latex) == 1
    assert latex[0].startswith(
        "[UNSUPPORTED_FEATURE] latex can't express border-styles (group 1 row 2, column 1"
    ), latex
    assert table.warnings(" LaTeX ") == latex
    assert table.warnings("html") == []
    # Every format, in registry order.
    every = table.warnings()
    assert every == table.warnings(format=None)
    assert [w.split()[1] for w in every] == ["latex", "typst"], every
    assert every[0] == latex[0]
    # A warning doesn't stop rendering.
    assert table.render("latex")
    assert gridwell.Table.from_json(load_fixture("minimal/minimal_1x1.json")).warnings() == []


def test_warnings_check_the_format_and_table():
    table = gridwell.Table.from_json(load_fixture("minimal/styles_borders.json"))
    with pytest.raises(ValueError, match='unknown format "pdf"'):
        table.warnings("pdf")
    invalid = gridwell.Table.from_json(load_fixture("invalid/span_overlap.json"))
    for fmt in ("latex", None):
        with pytest.raises(gridwell.InvalidTableError, match="SPAN_OVERLAP"):
            invalid.warnings(fmt)


def _adjacent_colspans_ir():
    def cell(text, colspan=1):
        return {"content": [{"type": "text", "value": text}], "colspan": colspan}

    placeholder = {"content": [], "is_placeholder": True}
    cells = [cell("A", 2), placeholder, cell("B", 2), placeholder, cell("C"), cell("D")]
    return {
        "ir_version": "1.0",
        "config": {"table_cols": 6, "header_rows": 0, "body_rows": 1},
        "styles": {"defs": {}, "compositions": {}, "conditionals": []},
        "column_spec": [{"id": f"c{i}"} for i in range(6)],
        "table": {"thead": {"rows": []}, "tbody": [{"rows": [{"cells": cells}]}]},
    }


@pytest.mark.parametrize("method", TEXT_RENDERERS + BINARY_RENDERERS)
def test_regression_adjacent_colspans_render(method):
    # Valid IR that used to panic the RTF/SVG writers (surfacing in Python as
    # pyo3_runtime.PanicException) and drop cells in DOCX/PPTX/XLSX.
    table = gridwell.Table.from_dict(_adjacent_colspans_ir())
    assert table.validate() == []
    out = getattr(table, method)()
    assert len(out) > 0
    if isinstance(out, str):
        for label in "ABCD":
            assert label in out, (method, label)


# ─── Format registry and writer options ───


def test_formats_lists_every_format_with_options():
    fmts = gridwell.formats()
    names = [f["name"] for f in fmts]
    assert names == [
        "html", "latex", "typst", "rtf", "svg", "ansi", "pandoc", "quarto",
        "docx", "xlsx", "pptx", "png",
    ]
    by_name = {f["name"]: f for f in fmts}
    assert by_name["html"]["kind"] == "text"
    assert by_name["docx"]["kind"] == "binary"
    assert by_name["html"]["options"]["class_prefix"] == "gw"
    assert by_name["latex"]["options"]["booktabs"] is True
    assert by_name["docx"]["options"] == {"raw": True}
    assert all(f["options"]["raw"] is True for f in fmts)
    assert by_name["quarto"]["extension"] == "json"
    experimental = [f["name"] for f in fmts if f["experimental"]]
    assert experimental == ["svg", "ansi", "pandoc", "quarto", "png"]


def test_options_as_dict_and_as_keywords_agree():
    table = gridwell.Table.from_json(load_fixture("comprehensive/reference_table.json"))
    default = table.render("latex")
    as_dict = table.render("latex", {"booktabs": False})
    as_kwargs = table.render_latex(booktabs=False)
    assert as_dict == as_kwargs != default
    assert "\\toprule" in default and "\\toprule" not in as_dict
    assert table.render("latex", None) == default
    assert table.render_html(inline_styles=True, pretty_print=False).count("\n") == 0


def test_raw_off_writes_no_raw_markup():
    d = json.loads(load_fixture("minimal/minimal_1x1.json"))
    d["table"]["tbody"][0]["rows"][0]["cells"][0]["content"] = [
        {"type": "raw", "format": "html", "value": "<b>hi</b><script>alert(1)</script>"},
        {"type": "raw", "format": "latex", "value": "\\input{/etc/passwd}"},
    ]
    table = gridwell.Table.from_dict(d)
    assert "<script>" in table.render_html()
    assert "\\input" in table.render_latex()
    html = table.render_html(raw=False)
    assert "<script>" not in html and '<span style="font-weight: bold">hi</span>' in html
    assert table.render("html", {"raw": False}) == html
    latex = table.render_latex(raw=False)
    assert "\\input" not in latex and "hi" in latex
    assert table.render_docx(raw=False).startswith(b"PK")
    with pytest.raises(gridwell.InvalidOptionsError, match="raw"):
        table.render_html(raw="no")


def test_bad_options_raise_invalid_options_error():
    table = gridwell.Table.from_json(load_fixture("minimal/minimal_1x1.json"))
    with pytest.raises(gridwell.InvalidOptionsError, match="unknown field"):
        table.render("html", {"inline_style": True})
    with pytest.raises(gridwell.InvalidOptionsError, match="class_prefix"):
        table.render_html(class_prefix='x"><script>')
    with pytest.raises(gridwell.InvalidOptionsError, match="font_size"):
        table.render_svg(font_size=-1)
    with pytest.raises(gridwell.InvalidOptionsError, match="must be a dict"):
        table.render("html", "inline_styles")
    with pytest.raises(gridwell.InvalidOptionsError, match="unknown field"):
        table.render_binary("docx", {"x": 1})
    # It is still a ValueError.
    assert issubclass(gridwell.InvalidOptionsError, ValueError)


def test_text_and_binary_apis_reject_the_other_kind():
    table = gridwell.Table.from_json(load_fixture("minimal/minimal_1x1.json"))
    with pytest.raises(ValueError, match="binary format"):
        table.render("docx")
    with pytest.raises(ValueError, match="text format"):
        table.render_binary("html")
    assert table.render("HTML").startswith("<div")


# ─── Table.save ───

SAVE_EXTENSIONS = {
    "html": "html",
    "tex": "latex",
    "typ": "typst",
    "rtf": "rtf",
    "svg": "svg",
    "docx": "docx",
    "xlsx": "xlsx",
    "pptx": "pptx",
    "png": "png",
}


def reference_table():
    return gridwell.Table.from_json(load_fixture("comprehensive/reference_table.json"))


def test_save_infers_the_format_and_writes_the_rendered_bytes(tmp_path):
    table = reference_table()
    kinds = {f["name"]: f["kind"] for f in gridwell.formats()}
    for ext, fmt in SAVE_EXTENSIONS.items():
        path = tmp_path / f"t.{ext}"
        assert table.save(path) is path
        if kinds[fmt] == "text":
            expected = table.render(fmt).encode("utf-8")
        else:
            expected = table.render_binary(fmt)
        assert path.read_bytes() == expected, fmt


def test_save_accepts_str_paths_and_returns_them(tmp_path):
    table = reference_table()
    path = str(tmp_path / "t.RTF")
    assert table.save(path) == path
    assert Path(path).read_bytes() == table.render("rtf").encode("utf-8")


def test_save_explicit_format_overrides_the_extension(tmp_path):
    table = reference_table()
    for fmt in ["pandoc", "quarto"]:
        path = tmp_path / f"{fmt}.json"
        table.save(path, format=fmt)
        assert path.read_text(encoding="utf-8") == table.render(fmt)
    path = tmp_path / "no-extension"
    table.save(path, format="latex")
    assert path.read_text(encoding="utf-8") == table.render("latex")


def test_save_txt_is_plain_unless_color(tmp_path):
    table = reference_table()
    path = tmp_path / "t.txt"
    table.save(path)
    plain = path.read_text(encoding="utf-8")
    assert "\x1b" not in plain
    assert plain == table.render_ansi(color=False)
    table.save(path, color=True)
    assert path.read_text(encoding="utf-8") == table.render_ansi()
    assert "\x1b" in table.render_ansi()


def test_save_passes_options_through(tmp_path):
    table = reference_table()
    path = tmp_path / "t.tex"
    table.save(path, booktabs=False)
    assert path.read_text(encoding="utf-8") == table.render_latex(booktabs=False)


def test_save_errors(tmp_path):
    table = reference_table()
    with pytest.raises(ValueError, match="pandoc or quarto.*format="):
        table.save(tmp_path / "t.json")
    with pytest.raises(ValueError, match=r'no format writes "\.pdf" files'):
        table.save(tmp_path / "t.pdf")
    with pytest.raises(ValueError, match="no file extension"):
        table.save(tmp_path / "t")
    with pytest.raises(ValueError, match="unknown format"):
        table.save(tmp_path / "t.html", format="nope")
    with pytest.raises(gridwell.InvalidOptionsError, match="unknown field"):
        table.save(tmp_path / "t.html", nope=1)
    with pytest.raises(OSError, match="missing-dir"):
        table.save(tmp_path / "missing-dir" / "t.html")
    invalid = gridwell.Table.from_json(load_fixture("invalid/col_count_mismatch.json"))
    with pytest.raises(gridwell.InvalidTableError):
        invalid.save(tmp_path / "invalid.docx")
    with pytest.raises(TypeError):
        table.save(42)
    assert list(tmp_path.iterdir()) == []


def test_save_html_is_a_fragment_unless_standalone(tmp_path):
    table = reference_table()
    path = tmp_path / "t.html"
    table.save(path)
    fragment = path.read_text(encoding="utf-8")
    assert fragment == table.render_html()
    assert not fragment.startswith("<!doctype")
    table.save(path, standalone=True)
    doc = path.read_text(encoding="utf-8")
    assert doc.startswith("<!doctype html>")
    assert '<meta charset="utf-8">' in doc
    assert fragment in doc
    assert doc == table.render_html(standalone=True)


# ─── The Table object ───


def test_table_takes_ir_as_json_a_dict_or_a_table():
    json_str = load_fixture("minimal/colspan_basic.json")
    a = gridwell.Table(json_str)
    b = gridwell.Table(json.loads(json_str))
    c = gridwell.Table(a)
    # (Style order in the JSON varies from parse to parse.)
    assert json.loads(a.to_json()) == json.loads(b.to_json()) == json.loads(c.to_json())
    assert c is not a
    assert type(a) is gridwell.Table
    assert type(a).__module__ == "gridwell"


def test_table_rejects_anything_else():
    for bad in (7, None, b"{}", [1], Path("table.json"), object()):
        with pytest.raises(TypeError, match="JSON string or a dict, or a great_tables.GT"):
            gridwell.Table(bad)
    with pytest.raises(ValueError):
        gridwell.Table("{ not valid }")
    with pytest.raises(TypeError, match="takes a great_tables.GT; got str"):
        gridwell.Table.from_gt("{}")


def test_repr_describes_the_table():
    cases = {
        "minimal/minimal_1x1.json": "1 column, 1 row",
        "minimal/row_group_multiple.json": None,
        "minimal/summary_rows.json": None,
    }
    for fixture, expected in cases.items():
        table = gridwell.parse_ir(load_fixture(fixture))
        r = repr(table)
        assert r.startswith("<gridwell.Table: ") and r.endswith(">"), r
        assert "invalid" not in r, r
        if expected:
            assert r == f"<gridwell.Table: {expected}>"
    r = repr(gridwell.parse_ir(load_fixture("minimal/row_group_multiple.json")))
    assert " in " in r and " groups" in r, r
    r = repr(gridwell.parse_ir(load_fixture("minimal/summary_rows.json")))
    assert "summary row" in r, r
    r = repr(gridwell.parse_ir(load_fixture("invalid/col_count_mismatch.json")))
    assert "; invalid (" in r, r


def test_str_draws_the_table_as_plain_text():
    table = gridwell.parse_ir(load_fixture("minimal/colspan_basic.json"))
    text = str(table)
    assert text + "\n" == table.render_ansi(color=False)
    assert "\x1b" not in text
    assert "─" in text
    # An invalid table gives its errors, and never raises.
    bad = gridwell.parse_ir(load_fixture("invalid/col_count_mismatch.json"))
    text = str(bad)
    assert text.startswith(repr(bad) + "\n  "), text
    for error in bad.validate():
        assert error in text


def test_repr_html_gives_each_display_its_own_scope_left_alone_by_quarto():
    table = gridwell.parse_ir(load_fixture("minimal/colspan_basic.json"))
    a, b = table._repr_html_(), table._repr_html_()
    ids = []
    for html in (a, b):
        m = re.search(r'<div id="(gw-[0-9a-f]{10})" class="gw_container"', html)
        assert m, html[:200]
        ids.append(m.group(1))
        assert f":where(#{ids[-1]}.gw_container)" in html
        assert f"#{ids[-1]} .gw_table" in html
    assert ids[0] != ids[1]
    assert a.replace(ids[0], "X") == b.replace(ids[1], "X")
    assert a.replace(ids[0], "X") == table.render_html(
        table_id="X", quarto_disable_processing=True
    )
    # Marked so Quarto doesn't restyle it with Bootstrap's table classes.
    assert '<table class="gw_table" data-quarto-disable-processing="true">' in a
    # Invalid: nothing, so the notebook falls back to the repr.
    bad = gridwell.parse_ir(load_fixture("invalid/col_count_mismatch.json"))
    assert bad._repr_html_() is None


@pytest.mark.parametrize("method", BINARY_RENDERERS)
def test_binary_renderers_take_options(method):
    table = gridwell.parse_ir(load_fixture("minimal/minimal_1x1.json"))
    assert getattr(table, method)()[:2] == (b"\x89P" if method == "render_png" else b"PK")
    assert getattr(table, method)(**{}) == getattr(table, method)()
    with pytest.raises(gridwell.InvalidOptionsError, match="bogus"):
        getattr(table, method)(bogus=1)


def _versioned(version, **changes):
    ir = json.loads(load_fixture("minimal/styles_borders.json"))
    ir["ir_version"] = version
    ir.update(changes)
    return ir


NEWER = (
    "[NEWER_IR_VERSION] the table is IR 1.3, newer than the IR 1.0 this gridwell reads: "
    "anything a newer IR version added is left out (a newer gridwell may render it)"
)


@pytest.mark.parametrize(
    "make",
    [
        lambda ir: gridwell.Table(ir),
        lambda ir: gridwell.Table(json.dumps(ir)),
        lambda ir: gridwell.Table.from_dict(ir),
        lambda ir: gridwell.Table.from_json(json.dumps(ir)),
        lambda ir: gridwell.parse_ir(json.dumps(ir)),
    ],
    ids=["Table(dict)", "Table(str)", "from_dict", "from_json", "parse_ir"],
)
def test_a_newer_minor_version_warns_once_where_it_is_parsed(make):
    with pytest.warns(UserWarning) as record:
        table = make(_versioned("1.3"))
    assert [str(w.message) for w in record] == [NEWER]
    # At the caller's line.
    assert record[0].filename == __file__
    assert record[0].lineno == make.__code__.co_firstlineno
    # And renders, as a warning, first.
    assert table.warnings()[0] == NEWER
    assert table.warnings("html") == [NEWER]
    assert table.warnings("latex")[1:] == gridwell.Table(_versioned("1.0")).warnings("latex")
    assert "<table" in table.render_html()
    # A copy isn't parsed again.
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        gridwell.Table(table)


def test_this_minor_version_does_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        for version in ("1.0", "01.00"):
            assert gridwell.Table(_versioned(version)).warnings("html") == []


def test_an_invalid_newer_minor_version_says_its_version():
    with pytest.warns(UserWarning, match="NEWER_IR_VERSION"):
        table = gridwell.Table(_versioned("1.3", config={"table_cols": 9}))
    with pytest.raises(
        gridwell.InvalidTableError,
        match=r"\(the table is IR 1\.3, newer than the IR 1\.0 this gridwell reads; "
        r"what a newer IR version added isn't an error, and is left out\)$",
    ):
        table.render_html()


def test_another_major_version_is_refused():
    # It parses as IR 1: invalid.
    table = gridwell.Table(_versioned("2.0"))
    message = (
        'ir_version is "2.0", IR 2, and this gridwell reads only IR 1.x '
        "(a newer gridwell may read it)"
    )
    assert table.validate() == [f"[IR_VERSION] {message}"]
    with pytest.raises(gridwell.InvalidTableError, match=re.escape(message)):
        table.render_html()
    for version in ("0.9", "1", "1.0.0", " 1.0"):
        errors = gridwell.Table(_versioned(version)).validate()
        assert [e.split()[0] for e in errors] == ["[IR_VERSION]"], (version, errors)
    # It doesn't: a ValueError that says why, not what IR 1 lacks.
    with pytest.raises(ValueError, match=f"^{re.escape(message)}$"):
        gridwell.Table(_versioned("2.0", table={"sections": []}))
