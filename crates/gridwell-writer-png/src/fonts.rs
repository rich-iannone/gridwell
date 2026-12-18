//! The fonts text is drawn with: the bundled Roboto (the font the SVG writer
//! measures, see `tools/fonts.py`), then the system's fonts for what Roboto
//! lacks.

use std::collections::{BTreeSet, HashMap};
use std::sync::{Arc, Mutex, OnceLock};

use resvg::usvg::fontdb::{Database, Source, Style, ID};

/// Roboto 3.015, regular, bold, italic and bold italic, subset to the code
/// points the SVG writer has metrics for (SIL Open Font License 1.1:
/// `fonts/OFL.txt`).
static ROBOTO: [&[u8]; 4] = [
    include_bytes!("../fonts/Roboto-Regular.ttf"),
    include_bytes!("../fonts/Roboto-Bold.ttf"),
    include_bytes!("../fonts/Roboto-Italic.ttf"),
    include_bytes!("../fonts/Roboto-BoldItalic.ttf"),
];

/// The family the bundled faces are named.
pub const FAMILY: &str = "Roboto";

/// The fonts to draw with: Roboto alone, or Roboto before the system's fonts (so
/// a system Roboto, which may be another version, isn't the one chosen). Loaded
/// once per process: finding the system's fonts takes a while.
pub fn database(system_fonts: bool) -> Arc<Database> {
    static ROBOTO_ONLY: OnceLock<Arc<Database>> = OnceLock::new();
    static WITH_SYSTEM: OnceLock<Arc<Database>> = OnceLock::new();
    let cell = if system_fonts {
        &WITH_SYSTEM
    } else {
        &ROBOTO_ONLY
    };
    cell.get_or_init(|| {
        let mut db = Database::new();
        for face in ROBOTO {
            db.load_font_source(Source::Binary(Arc::new(face)));
        }
        if system_fonts {
            db.load_system_fonts();
            // macOS's last-resort font has every character, as a box: a character
            // drawn with it is missing.
            let last_resort: Vec<_> = db
                .faces()
                .filter(|f| {
                    f.families
                        .iter()
                        .any(|(name, _)| name.trim_start_matches(".") == "LastResort")
                })
                .map(|f| f.id)
                .collect();
            for id in last_resort {
                db.remove_face(id);
            }
        }
        db.set_sans_serif_family(FAMILY);
        db.set_serif_family(FAMILY);
        Arc::new(db)
    })
    .clone()
}

/// The font to draw `c` with when the fonts in `used` lack it (resvg's
/// `select_fallback`): of those that have it, the closest to the text's font
/// (`used[0]`) in weight, then slant, then width, proportional before
/// monospaced, and otherwise in the database's order. resvg's own choice is the
/// first font that has it, whatever its style and weight, so bold and italic
/// text that fell back was drawn regular (on macOS, in Arial Unicode MS, which
/// has every script but no bold or italic).
///
/// Weight comes before slant, as a font of the right weight but another slant
/// can't be slanted to match (resvg doesn't slant fonts, as a browser does), and
/// a bold that's lost changes more than a slant.
///
/// A letter with marks the text's fonts lack (resvg asks for the cluster's first
/// character: the letter, which Roboto has), or a combining mark ([`is_mark`]),
/// is drawn, where it can be, with a font that places marks on marks (OpenType's
/// `mkmk`), and a sans-serif one, as Roboto is, before others ranked with it.
/// resvg draws the whole text with the fallback when it has all of it, as it
/// does a letter's marks: Arial Unicode MS, which doesn't place them, would draw
/// them on top of each other, and Times New Roman would draw the letter too.
///
/// Each choice is kept, as a table asks for the same characters again and again.
pub fn fallback(c: char, used: &[ID], db: &mut Arc<Database>) -> Option<ID> {
    type Key = (usize, char, Vec<ID>);
    static CHOSEN: OnceLock<Mutex<HashMap<Key, Option<ID>>>> = OnceLock::new();
    let key = (Arc::as_ptr(db) as usize, c, used.to_vec());
    let chosen = CHOSEN.get_or_init(Default::default);
    if let Some(&id) = chosen.lock().ok().as_ref().and_then(|m| m.get(&key)) {
        return id;
    }
    let base = db.face(*used.first()?)?;
    let (style, weight, stretch) = (base.style, base.weight.0, base.stretch.to_number());
    let slanted = |s: Style| s != Style::Normal;
    let mut faces: Vec<_> = db
        .faces()
        .filter(|f| !used.contains(&f.id))
        .map(|f| {
            let rank = (
                f.monospaced,
                f.weight.0.abs_diff(weight),
                slanted(f.style) != slanted(style),
                f.style != style,
                f.stretch.to_number().abs_diff(stretch),
            );
            (rank, f.id)
        })
        .collect();
    // (A stable sort: equal faces stay in the database's order.)
    faces.sort_by_key(|&(rank, _)| rank);
    let read = |id, f: fn(&[u8], u32, char) -> bool| {
        db.with_face_data(id, |data, index| f(data, index, c))
            .unwrap_or(false)
    };
    // A character the text's fonts have is asked for when they lack the rest of
    // its cluster: the marks on it.
    let marks = is_mark(c) || used.iter().any(|&id| read(id, has));
    // The first face that will do, or for marks, a sans-serif one ranked with it.
    let first = |will_do: &dyn Fn(ID) -> bool| {
        let at = faces.iter().position(|&(_, id)| will_do(id))?;
        let (rank, id) = faces[at];
        let alike = marks.then(|| {
            faces[at..]
                .iter()
                .take_while(|&&(r, _)| r == rank)
                .map(|&(_, id)| id)
                .find(|&id| read(id, sans) && will_do(id))
        });
        Some(alike.flatten().unwrap_or(id))
    };
    let stacking = marks
        .then(|| first(&|id| read(id, has) && read(id, stacks)))
        .flatten();
    let id = stacking.or_else(|| first(&|id| read(id, has)));
    if let Ok(mut m) = chosen.lock() {
        m.insert(key, id);
    }
    id
}

/// Whether `c` is one of the combining marks that go with any script's letters
/// (and so with Roboto's): Combining Diacritical Marks, its Extended and
/// Supplement, for Symbols, and Half Marks. A script's own marks go with its
/// letters, which Roboto lacks, and fall back with them.
pub fn is_mark(c: char) -> bool {
    matches!(
        c,
        '\u{0300}'..='\u{036F}'
            | '\u{1AB0}'..='\u{1AFF}'
            | '\u{1DC0}'..='\u{1DFF}'
            | '\u{20D0}'..='\u{20FF}'
            | '\u{FE20}'..='\u{FE2F}'
    )
}

/// Whether the face has `c`.
fn has(data: &[u8], index: u32, c: char) -> bool {
    let mut left = BTreeSet::from([c]);
    covered(data, index, &mut left);
    left.is_empty()
}

/// Whether the face says it's a sans-serif font, as Roboto is (in its OS/2
/// table's class or PANOSE numbers; Roboto's say nothing).
fn sans(data: &[u8], index: u32, _: char) -> bool {
    use skrifa::raw::TableProvider;
    let Ok(os2) = skrifa::FontRef::from_index(data, index).and_then(|f| f.os2()) else {
        return false;
    };
    let panose = os2.panose_10();
    os2.s_family_class() >> 8 == 8
        || (panose.first() == Some(&2) && panose.get(1).is_some_and(|s| (11..=15).contains(s)))
}

/// Whether the face places marks on marks (has OpenType's `mkmk` feature).
pub fn stacks(data: &[u8], index: u32, _: char) -> bool {
    use skrifa::raw::{types::Tag, TableProvider};
    let Ok(font) = skrifa::FontRef::from_index(data, index) else {
        return false;
    };
    let mkmk = Tag::new(b"mkmk");
    font.gpos()
        .and_then(|gpos| gpos.feature_list())
        .is_ok_and(|list| {
            list.feature_records()
                .iter()
                .any(|r| r.feature_tag() == mkmk)
        })
}

/// The characters of `chars` that no font in `db` has: those drawn as empty
/// boxes. Each font's character map is read once, however many characters
/// there are.
pub fn missing(db: &Database, chars: BTreeSet<char>) -> BTreeSet<char> {
    let mut left = chars;
    for face in db.faces() {
        if left.is_empty() {
            break;
        }
        db.with_face_data(face.id, |data, index| covered(data, index, &mut left));
    }
    left
}

/// Remove from `left` the characters the face has.
fn covered(data: &[u8], index: u32, left: &mut BTreeSet<char>) {
    let Ok(font) = skrifa::FontRef::from_index(data, index) else {
        return;
    };
    let charmap = skrifa::charmap::Charmap::new(&font);
    left.retain(|&c| charmap.map(c).is_none());
}
