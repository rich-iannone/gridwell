//! A workbook of several tables, read back with calamine: each worksheet shows
//! exactly its table's grid, in the order given and under the name given or
//! derived. And a workbook that can't be rendered is never written.

mod support;

use std::path::{Path, PathBuf};

use calamine::{Reader as _, Xlsx};
use gridwell_ir::Table;
use gridwell_render::{
    render_workbook, save_workbook, workbook_warnings, RenderError, WorkbookSheet,
};
use gridwell_testkit::{cell, row, TableBuilder};
use support::readers::xlsx_sheet_grid;
use support::{compare, expected};

fn people() -> Table {
    TableBuilder::new(2)
        .title("People")
        .head(row(vec![cell("Name"), cell("Age")]))
        .body(vec![
            row(vec![cell("Ada"), cell("36")]),
            row(vec![cell("Grace"), cell("85")]),
        ])
        .build()
}

fn colours() -> Table {
    TableBuilder::new(3)
        .head(row(vec![cell("Colour"), cell("Hex"), cell("Warm")]))
        .body(vec![
            row(vec![cell("Red"), cell("#f00"), cell("yes")]),
            row(vec![cell("Blue"), cell("#00f"), cell("no")]),
            row(vec![cell("Gold"), cell("#fd0"), cell("yes")]),
        ])
        .build()
}

fn single() -> Table {
    TableBuilder::new(1)
        .head(row(vec![cell("Only")]))
        .body(vec![row(vec![cell("x")])])
        .build()
}

fn sheet_names(bytes: &[u8]) -> Vec<String> {
    let book: Xlsx<_> = Xlsx::new(std::io::Cursor::new(bytes.to_vec())).expect("calamine opens it");
    book.sheet_names()
}

/// A fresh, empty directory for one test.
fn dir(name: &str) -> PathBuf {
    let d = Path::new(env!("CARGO_TARGET_TMPDIR"))
        .join("workbook")
        .join(name);
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

/// Every sheet of `bytes` shows its table's grid.
fn assert_sheets_show(bytes: &[u8], sheets: &[(&str, &Table)]) {
    for (name, table) in sheets {
        let want = expected(table);
        let got = xlsx_sheet_grid(
            bytes,
            name,
            want.header_lines,
            want.rows.len(),
            want.width(),
        );
        compare(&got, &want, true).unwrap_or_else(|e| panic!("sheet {name:?}: {e}"));
    }
}

#[test]
fn three_tables_read_back_sheet_by_sheet() {
    let (a, b, c) = (people(), colours(), single());
    let bytes = render_workbook(
        &[
            WorkbookSheet {
                table: &a,
                name: Some("People"),
            },
            WorkbookSheet {
                table: &b,
                name: Some("Colours"),
            },
            WorkbookSheet {
                table: &c,
                name: Some("Single"),
            },
        ],
        None,
    )
    .unwrap();
    assert_eq!(sheet_names(&bytes), ["People", "Colours", "Single"]);
    assert_sheets_show(&bytes, &[("People", &a), ("Colours", &b), ("Single", &c)]);
}

#[test]
fn unnamed_sheets_are_named_from_the_table_and_read_back() {
    let (a, b, c) = (people(), colours(), single());
    let mut with_id = c.clone();
    with_id.config.id = Some("by_id".into());
    let sheets = [
        WorkbookSheet {
            table: &a,
            name: None,
        },
        WorkbookSheet {
            table: &b,
            name: None,
        },
        WorkbookSheet {
            table: &with_id,
            name: None,
        },
    ];
    let bytes = render_workbook(&sheets, None).unwrap();
    // The title for the first, `Table 2` for the untitled one, the id for the third.
    assert_eq!(sheet_names(&bytes), ["People", "Table 2", "by_id"]);
    assert_sheets_show(
        &bytes,
        &[("People", &a), ("Table 2", &b), ("by_id", &with_id)],
    );
    let warned: Vec<_> = workbook_warnings(&sheets)
        .unwrap()
        .into_iter()
        .map(|(name, _)| name)
        .collect();
    assert_eq!(warned, ["People", "Table 2", "by_id"]);
}

#[test]
fn options_apply_to_every_sheet_and_the_output_is_deterministic() {
    let (a, b) = (people(), colours());
    let sheets = [
        WorkbookSheet {
            table: &a,
            name: Some("A"),
        },
        WorkbookSheet {
            table: &b,
            name: Some("B"),
        },
    ];
    let plain = render_workbook(&sheets, Some(r#"{"base_styles": false}"#)).unwrap();
    assert_eq!(
        plain,
        render_workbook(&sheets, Some(r#"{"base_styles": false}"#)).unwrap()
    );
    assert_ne!(plain, render_workbook(&sheets, None).unwrap());
    assert_sheets_show(&plain, &[("A", &a), ("B", &b)]);
}

#[test]
fn bad_names_and_an_empty_list_are_option_errors() {
    let a = people();
    let named = |name| {
        render_workbook(
            &[WorkbookSheet {
                table: &a,
                name: Some(name),
            }],
            None,
        )
    };
    for name in ["a/b", "", "x".repeat(32).as_str(), "History"] {
        assert!(
            matches!(named(name), Err(RenderError::InvalidOptions { .. })),
            "{name:?}"
        );
    }
    assert!(matches!(
        render_workbook(&[], None),
        Err(RenderError::InvalidOptions { .. })
    ));
}

#[test]
fn save_workbook_writes_the_rendered_bytes() {
    let (a, b) = (people(), colours());
    let sheets = [
        WorkbookSheet {
            table: &a,
            name: Some("A"),
        },
        WorkbookSheet {
            table: &b,
            name: Some("B"),
        },
    ];
    let path = dir("writes").join("book.xlsx");
    save_workbook(&sheets, &path, None).unwrap();
    assert_eq!(
        std::fs::read(&path).unwrap(),
        render_workbook(&sheets, None).unwrap()
    );
}

#[test]
fn save_workbook_writes_nothing_when_a_table_is_invalid() {
    let (a, b) = (people(), colours());
    let mut invalid = single();
    invalid.config.table_cols = 3;
    let d = dir("invalid");
    let path = d.join("book.xlsx");
    let sheets = [
        WorkbookSheet {
            table: &a,
            name: Some("A"),
        },
        WorkbookSheet {
            table: &invalid,
            name: Some("Bad"),
        },
        WorkbookSheet {
            table: &b,
            name: Some("B"),
        },
    ];
    assert!(matches!(
        save_workbook(&sheets, &path, None),
        Err(RenderError::InvalidTable(_))
    ));
    assert!(!path.exists());
    // A bad sheet name and bad options are refused the same way.
    let bad_name = [WorkbookSheet {
        table: &a,
        name: Some("a/b"),
    }];
    assert!(save_workbook(&bad_name, &path, None).is_err());
    assert!(save_workbook(&sheets[..1], &path, Some(r#"{"nope": 1}"#)).is_err());
    assert!(!path.exists());
    assert_eq!(std::fs::read_dir(&d).unwrap().count(), 0);
}
