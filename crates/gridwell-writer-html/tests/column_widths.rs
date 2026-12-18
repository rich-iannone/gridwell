//! A column with a width keeps it: the cells of such columns may break a word
//! between letters (`overflow-wrap: anywhere`), where a browser would otherwise
//! widen the column to the word, as the SVG and PNG do.

use gridwell_ir::Table;
use gridwell_writer_html::{HtmlWriter, HtmlWriterConfig};
use scraper::{Html, Selector};
use serde_json::json;

/// Columns of 120px, 25%, `auto` and `1fr`; a head row of cells spanning the first
/// two and the last two, and a body row of one cell each.
fn table() -> Table {
    let text = |s: &str| json!([{ "type": "text", "value": s }]);
    let ir = json!({
        "ir_version": "1.0",
        "config": { "table_cols": 4, "header_rows": 1, "body_rows": 1 },
        "styles": { "defs": {}, "compositions": {}, "conditionals": [] },
        "column_spec": [
            { "id": "px", "width": "120px" },
            { "id": "pct", "width": "25%" },
            { "id": "auto", "width": "auto" },
            { "id": "fr", "width": "1fr" }
        ],
        "table": {
            "thead": { "rows": [{ "role": "column_label", "cells": [
                { "content": text("sized"), "colspan": 2 },
                { "content": text("unsized"), "colspan": 2 }
            ] }] },
            "tbody": [{ "rows": [{ "cells": [
                { "content": text("a") },
                { "content": text("b") },
                { "content": text("c") },
                { "content": text("d") }
            ] }] }]
        }
    });
    Table::from_json(&ir.to_string()).unwrap()
}

fn render(inline_styles: bool) -> String {
    let config = HtmlWriterConfig {
        inline_styles,
        ..HtmlWriterConfig::default()
    };
    HtmlWriter::with_config(config).render(&table()).unwrap()
}

/// The text of the cells matching `selector`.
fn cells(html: &str, selector: &str) -> Vec<String> {
    let doc = Html::parse_fragment(html);
    let selector = Selector::parse(selector).unwrap();
    doc.select(&selector).map(|e| e.text().collect()).collect()
}

#[test]
fn cells_in_columns_with_a_width_break_long_words() {
    let html = render(false);
    assert!(
        html.contains(".gw_table .gw__wrap { overflow-wrap: anywhere }"),
        "{html}"
    );
    // A cell spanning a column without a width (or a `fr` one, which CSS doesn't
    // size) lets the browser widen that column instead.
    assert_eq!(cells(&html, ".gw__wrap"), ["sized", "a", "b"]);

    let inline = render(true);
    assert_eq!(
        cells(&inline, "[style*=\"overflow-wrap: anywhere\"]"),
        ["sized", "a", "b"]
    );
}

#[test]
fn a_table_without_widths_has_no_wrap_rule() {
    let mut t = table();
    for c in &mut t.column_spec {
        c.width = "auto".into();
    }
    let html = HtmlWriter::new().render(&t).unwrap();
    assert!(!html.contains("overflow-wrap"), "{html}");
}
