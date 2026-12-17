//! The fonts text is drawn with: the bundled Roboto (the font the SVG writer
//! measures, see `tools/fonts.py`), then the system's fonts for what Roboto
//! lacks.

use std::collections::BTreeSet;
use std::sync::{Arc, OnceLock};

use resvg::usvg::fontdb::{Database, Source};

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
