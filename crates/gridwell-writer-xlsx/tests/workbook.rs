//! Workbooks of several tables: one worksheet per table, named as given or for
//! the table, each sheet what rendering its table alone makes.

#[allow(dead_code)]
mod support;

use std::io::Read;

use gridwell_ir::Table;
use gridwell_testkit::images::LOGO_PNG;
use gridwell_testkit::{cell, cell_content, image, link, row, TableBuilder};
use gridwell_writer_xlsx::{
    render_xlsx, render_xlsx_workbook, sheet_names, RenderError, SheetSpec, XlsxWriter,
};

/// A package part's text ("" if there is no such part).
fn part(bytes: &[u8], name: &str) -> String {
    let mut zip = zip::ZipArchive::new(std::io::Cursor::new(bytes)).unwrap();
    let mut text = String::new();
    if let Ok(mut p) = zip.by_name(name) {
        p.read_to_string(&mut text).unwrap();
    }
    text
}

/// The names of the package's parts.
fn parts(bytes: &[u8]) -> Vec<String> {
    let zip = zip::ZipArchive::new(std::io::Cursor::new(bytes)).unwrap();
    zip.file_names().map(String::from).collect()
}

/// The sheet names `xl/workbook.xml` lists, in order.
fn listed_sheets(bytes: &[u8]) -> Vec<String> {
    part(bytes, "xl/workbook.xml")
        .split("<sheet ")
        .skip(1)
        .map(|s| support::attr(&format!(" {s}"), "name").unwrap().to_string())
        .collect()
}

fn one_cell(text: &str) -> Table {
    TableBuilder::new(1)
        .body(vec![row(vec![cell(text)])])
        .build()
}

fn titled(title: &str) -> Table {
    TableBuilder::new(1)
        .title(title)
        .body(vec![row(vec![cell("x")])])
        .build()
}

#[test]
fn one_unnamed_table_is_the_single_table_output() {
    for ex in gridwell_testkit::examples() {
        let t = ex.table();
        // An example with an id or a title would name its sheet for it.
        if t.config.id.is_some() || t.header.as_ref().is_some_and(|h| h.title.is_some()) {
            continue;
        }
        let book = render_xlsx_workbook(&[SheetSpec::new(&t)]).unwrap();
        assert!(book == render_xlsx(&t).unwrap(), "{}", ex.name);
    }
}

#[test]
fn each_sheet_is_its_table_alone() {
    let (a, b) = (one_cell("alpha"), one_cell("beta"));
    let book =
        render_xlsx_workbook(&[SheetSpec::named(&a, "A"), SheetSpec::named(&b, "B")]).unwrap();
    assert_eq!(listed_sheets(&book), ["A", "B"]);
    let alone = XlsxWriter::new().render_sheet_xml(&b).unwrap();
    let sheet2 = part(&book, "xl/worksheets/sheet2.xml");
    // The same cells: only the first sheet is the selected tab, and the
    // shared-string indexes differ.
    let strip = |s: &str| {
        s.replace(" tabSelected=\"1\"", "")
            .split("<v>")
            .next()
            .unwrap()
            .to_string()
    };
    assert_eq!(strip(&sheet2), strip(&alone));
    assert!(part(&book, "xl/sharedStrings.xml").contains(">beta<"));
}

#[test]
fn sheets_are_named_for_their_tables() {
    let mut with_id = one_cell("x");
    with_id.config.id = Some("sales_q1".into());
    let (t1, t2, plain) = (
        titled("Costs: EU [2026]"),
        titled("Costs: EU [2026]"),
        one_cell("y"),
    );
    let specs = [
        SheetSpec::new(&with_id),
        SheetSpec::new(&t1),
        SheetSpec::new(&t2),
        SheetSpec::new(&plain),
    ];
    assert_eq!(
        sheet_names(&specs).unwrap(),
        [
            "sales_q1",
            "Costs_ EU _2026_",
            "Costs_ EU _2026_ (2)",
            "Table 4"
        ]
    );
}

#[test]
fn a_given_name_wins_over_a_derived_one() {
    let (a, b) = (titled("Sales"), one_cell("x"));
    let names = sheet_names(&[SheetSpec::new(&a), SheetSpec::named(&b, "sales")]).unwrap();
    assert_eq!(names, ["Sales (2)", "sales"]);
}

#[test]
fn bad_given_names_are_errors() {
    let t = one_cell("x");
    for bad in ["", "a/b", "'x", "History", &"x".repeat(32)] {
        let err = render_xlsx_workbook(&[SheetSpec::named(&t, bad)]).unwrap_err();
        assert!(matches!(err, RenderError::SheetName(_)), "{bad:?}: {err}");
    }
    let err =
        render_xlsx_workbook(&[SheetSpec::named(&t, "A"), SheetSpec::named(&t, "a")]).unwrap_err();
    assert!(err.to_string().contains("two sheets"), "{err}");
    assert!(matches!(
        render_xlsx_workbook(&[]),
        Err(RenderError::SheetName(_))
    ));
}

#[test]
fn links_on_a_later_sheet_keep_their_urls() {
    let url = "https://example.com/a%20b?q=[1]";
    let linked = TableBuilder::new(1)
        .body(vec![row(vec![cell_content(vec![link("go", url)])])])
        .build();
    let plain = one_cell("x");
    let book = render_xlsx_workbook(&[SheetSpec::new(&plain), SheetSpec::new(&linked)]).unwrap();
    let rels = part(&book, "xl/worksheets/_rels/sheet2.xml.rels");
    assert!(rels.contains(&format!("Target=\"{url}\"")), "{rels}");
    for name in parts(&book) {
        let text = part(&book, &name);
        assert!(
            !text.contains(['\u{E000}', '\u{E001}', '\u{E002}']),
            "a stand-in left in {name}"
        );
    }
}

#[test]
fn an_image_is_drawn_on_its_own_sheet() {
    let pic = TableBuilder::new(1)
        .body(vec![row(vec![cell_content(vec![image(LOGO_PNG, "logo")])])])
        .build();
    let plain = one_cell("x");
    let book = render_xlsx_workbook(&[SheetSpec::new(&plain), SheetSpec::new(&pic)]).unwrap();
    assert_eq!(part(&book, "xl/worksheets/_rels/sheet1.xml.rels"), "");
    let rels = part(&book, "xl/worksheets/_rels/sheet2.xml.rels");
    assert!(rels.contains("drawing1.xml"), "{rels}");
}

#[test]
fn the_same_tables_make_the_same_bytes() {
    let (a, b) = (titled("One"), titled("Two"));
    let specs = [SheetSpec::new(&a), SheetSpec::new(&b)];
    let first = render_xlsx_workbook(&specs).unwrap();
    std::thread::sleep(std::time::Duration::from_millis(1100));
    assert!(render_xlsx_workbook(&specs).unwrap() == first);
}
