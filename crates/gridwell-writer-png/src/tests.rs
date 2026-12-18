use gridwell_testkit::examples::all as examples;
use gridwell_testkit::{cell, row, TableBuilder};
use resvg::tiny_skia::Pixmap;

use super::*;

/// Roboto alone, so the images are the same on every machine.
fn config() -> PngConfig {
    PngConfig {
        system_fonts: false,
        ..PngConfig::default()
    }
}

fn example(name: &str) -> Table {
    examples()
        .into_iter()
        .find(|e| e.name == name)
        .unwrap()
        .table()
}

fn png(table: &Table, config: PngConfig) -> Pixmap {
    let bytes = PngWriter::with_config(config).render(table).unwrap();
    assert!(bytes.starts_with(b"\x89PNG\r\n\x1a\n"));
    Pixmap::decode_png(&bytes).unwrap()
}

/// The SVG's size, in CSS pixels.
fn svg_size(table: &Table) -> (f64, f64) {
    let svg = SvgWriter::with_config(config().svg())
        .render_for_resvg(table)
        .unwrap();
    let attr = |name: &str| -> f64 {
        let start = svg.find(&format!(" {name}=\"")).unwrap() + name.len() + 3;
        svg[start..].split('"').next().unwrap().parse().unwrap()
    };
    (attr("width"), attr("height"))
}

#[test]
fn every_example_renders() {
    for ex in examples() {
        let img = png(&ex.table(), config());
        assert!(
            img.pixels().iter().any(|p| p.red() < 128),
            "{}: nothing drawn",
            ex.name
        );
    }
}

#[test]
fn the_image_is_the_svg_at_the_zoom_with_the_margin() {
    let table = example("plain-3x3");
    let (w, h) = svg_size(&table);
    for (zoom, margin) in [(1.0, 0.0), (2.0, 0.0), (1.5, 5.0)] {
        let img = png(
            &table,
            PngConfig {
                zoom,
                margin,
                ..config()
            },
        );
        let side = |v: f64| ((v + 2.0 * margin) * zoom).ceil() as u32;
        assert_eq!(
            (img.width(), img.height()),
            (side(w), side(h)),
            "zoom {zoom}"
        );
    }
}

#[test]
fn the_background_fills_the_image() {
    let table = example("plain-3x3");
    let corner = |background: &str| {
        let img = png(
            &table,
            PngConfig {
                margin: 4.0,
                background: background.into(),
                ..config()
            },
        );
        let p = img.pixel(0, 0).unwrap();
        (p.red(), p.green(), p.blue(), p.alpha())
    };
    assert_eq!(corner("white"), (255, 255, 255, 255));
    assert_eq!(corner("#ff0000"), (255, 0, 0, 255));
    assert_eq!(corner("transparent"), (0, 0, 0, 0));
}

#[test]
fn a_too_large_image_is_an_error() {
    let table = example("plain-3x3");
    let config = PngConfig {
        zoom: 16.0,
        margin: 10_000.0,
        ..config()
    };
    let err = PngWriter::with_config(config).render(&table).unwrap_err();
    assert!(matches!(err, RenderError::TooLarge { .. }), "{err}");
    assert!(err.to_string().contains("lower `zoom`"), "{err}");
}

#[test]
fn the_options_are_checked() {
    let bad = [
        PngConfig {
            zoom: 0.0,
            ..config()
        },
        PngConfig {
            zoom: 17.0,
            ..config()
        },
        PngConfig {
            zoom: f64::NAN,
            ..config()
        },
        PngConfig {
            margin: -1.0,
            ..config()
        },
        PngConfig {
            background: "nope".into(),
            ..config()
        },
        PngConfig {
            font_size: 0.0,
            ..config()
        },
    ];
    for o in bad {
        assert!(check_config(&o).is_err(), "{o:?}");
    }
    assert!(check_config(&PngConfig::default()).is_ok());
    let unknown = serde_json::from_value::<PngConfig>(serde_json::json!({"font_family": "Arial"}));
    assert!(unknown.is_err());
}

#[test]
fn the_text_is_roboto() {
    let db = fonts::database(false);
    let names: Vec<_> = db
        .faces()
        .map(|f| (f.families[0].0.as_str(), f.weight.0, f.style))
        .collect();
    use resvg::usvg::fontdb::Style::*;
    assert_eq!(
        names,
        [
            ("Roboto", 400, Normal),
            ("Roboto", 700, Normal),
            ("Roboto", 400, Italic),
            ("Roboto", 700, Italic)
        ]
    );
}

#[test]
fn characters_no_font_has_are_reported_where_they_are() {
    // Roboto alone has no CJK, so every cell with some is reported.
    let found = limits::glyphs(&example("unicode-cjk"), false).expect("CJK is missing");
    assert_eq!(found.feature, "glyphs");
    assert!(!found.places.is_empty());
    assert!(limits::glyphs(&example("plain-3x3"), false).is_none());
    // Spaces and joiners are drawn as nothing: not missing.
    assert!(fonts::missing(&fonts::database(false), ['a', 'é', '€', '—'].into()).is_empty());
}

#[test]
fn a_fallback_keeps_the_weight_then_the_slant() {
    // Roboto's faces stand in for the system's: each has `a`, so the ranking chooses.
    use resvg::usvg::fontdb::Style;
    let mut db = fonts::database(false);
    let face = |weight: u16, italic: bool| {
        db.faces()
            .find(|f| f.weight.0 == weight && (f.style != Style::Normal) == italic)
            .unwrap()
            .id
    };
    let [regular, bold, italic, bold_italic] = [
        face(400, false),
        face(700, false),
        face(400, true),
        face(700, true),
    ];
    let mut fallback = |used: &[_]| fonts::fallback('a', used, &mut db);
    assert_eq!(fallback(&[regular]), Some(italic));
    assert_eq!(fallback(&[bold]), Some(bold_italic));
    assert_eq!(fallback(&[regular, italic]), Some(bold));
    assert_eq!(fallback(&[italic, regular]), Some(bold_italic));
    assert_eq!(fallback(&[regular, bold, italic, bold_italic]), None);
    assert_eq!(fonts::fallback('中', &[regular], &mut db), None);
}

#[test]
fn marks_are_roboto_s_and_stack() {
    // Roboto's own marks are bundled: a second is placed above the first (`mkmk`), not
    // on it.
    let marks = ['\u{0300}', '\u{0301}', '\u{0303}', '\u{0309}', '\u{0323}'];
    assert!(fonts::missing(&fonts::database(false), marks.into()).is_empty());
    let top = |text: &str| {
        let table = TableBuilder::new(1)
            .body(vec![row(vec![cell(text)])])
            .build();
        let img = png(&table, config());
        let inked = |y| (0..img.width()).any(|x| img.pixel(x, y).unwrap().red() < 128);
        (0..img.height()).find(|&y| inked(y)).unwrap()
    };
    assert!(top("a\u{0300}\u{0301}") < top("a\u{0300}"));
    // A fallback for marks is chosen from the fonts that place them so.
    let db = fonts::database(false);
    for face in db.faces() {
        assert!(db
            .with_face_data(face.id, |data, index| fonts::stacks(data, index, 'a'))
            .unwrap());
    }
    assert!(fonts::is_mark('\u{0302}') && fonts::is_mark('\u{20D7}'));
    assert!(!fonts::is_mark('a') && !fonts::is_mark('\u{05B4}'));
}

#[test]
fn images_load_only_from_data_uris() {
    // The SVG writer links no other, but should an SVG link a file, it isn't read.
    let dir = std::env::temp_dir().join(format!("gridwell-png-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let red = dir.join("red.png");
    let mut pixmap = Pixmap::new(10, 10).unwrap();
    pixmap.fill(resvg::tiny_skia::Color::from_rgba8(255, 0, 0, 255));
    pixmap.save_png(&red).unwrap();
    let svg = format!(
        r#"<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><image width="10" height="10" href="{}"/></svg>"#,
        red.display()
    );
    let drawn = |options: &usvg::Options| {
        let tree = usvg::Tree::from_str(&svg, options).unwrap();
        let mut pixmap = Pixmap::new(10, 10).unwrap();
        resvg::render(&tree, Transform::default(), &mut pixmap.as_mut());
        pixmap.pixel(5, 5).unwrap().alpha() > 0
    };
    assert!(!drawn(&options(false)), "the file was read");
    // (resvg's own resolver reads it.)
    assert!(drawn(&usvg::Options::default()));
    std::fs::remove_file(&red).unwrap();
}
