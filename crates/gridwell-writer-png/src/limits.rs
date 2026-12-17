//! What PNG output can't express (see `gridwell_layout::unsupported`): what SVG
//! output can't, and characters no font has.

use std::collections::BTreeSet;

use gridwell_core::Image;
use gridwell_ir::content::ContentNode;
use gridwell_ir::Table;
use gridwell_layout::resolve;
use gridwell_layout::unsupported::Unsupported;

use crate::fonts;

/// The features of `table` that its PNG output can't express, and where: those
/// of its SVG, which the PNG is drawn from, then the characters that neither
/// the bundled Roboto nor a system font has (with `system_fonts`, the default).
pub fn unsupported(table: &Table) -> Vec<Unsupported> {
    let mut found = gridwell_writer_svg::unsupported(table);
    found.extend(glyphs(table, true));
    found
}

pub(crate) const GLYPHS_REASON: &str =
    "a character that neither the bundled Roboto nor any font installed on this machine has \
     is drawn as an empty box";

/// Where `table` has characters no font has, with only Roboto or with the
/// system's fonts too.
pub(crate) fn glyphs(table: &Table, system_fonts: bool) -> Option<Unsupported> {
    let rt = resolve(table);
    let parts: Vec<_> = rt
        .parts()
        .into_iter()
        .map(|p| (p.place, drawn_chars(p.content)))
        .collect();
    let all: BTreeSet<char> = parts.iter().flat_map(|(_, c)| c.iter().copied()).collect();
    let missing = fonts::missing(&fonts::database(system_fonts), all);
    let places: Vec<_> = parts
        .into_iter()
        .filter(|(_, chars)| !chars.is_disjoint(&missing))
        .map(|(place, _)| place)
        .collect();
    (!places.is_empty()).then_some(Unsupported {
        feature: "glyphs",
        reason: GLYPHS_REASON,
        places,
    })
}

/// The characters the SVG writer draws of `nodes` (as its text runs have them),
/// but for spaces, controls and the invisible ones, which have no glyph to draw.
fn drawn_chars(nodes: &[ContentNode]) -> BTreeSet<char> {
    let mut out = BTreeSet::new();
    let mut add = |s: &str| out.extend(s.chars().filter(|&c| !invisible(c)));
    for node in nodes {
        match node {
            ContentNode::Text { value, .. } | ContentNode::StyledText { value, .. } => add(value),
            ContentNode::FootnoteMark { mark_text, .. } => add(mark_text),
            // An image that isn't drawn shows its alt text.
            ContentNode::Image { src, alt, .. } if Image::from_src(src).is_none() => {
                add(alt.as_deref().unwrap_or(""))
            }
            _ => {}
        }
    }
    out
}

/// Whitespace, a control, or a default-ignorable code point (a joiner, a
/// variation selector, a tag, a direction mark, …): drawn as nothing, whether a
/// font has it or not.
fn invisible(c: char) -> bool {
    c.is_whitespace()
        || c.is_control()
        || matches!(
            c,
            '\u{00AD}'
                | '\u{034F}'
                | '\u{061C}'
                | '\u{115F}'..='\u{1160}'
                | '\u{17B4}'..='\u{17B5}'
                | '\u{180B}'..='\u{180F}'
                | '\u{200B}'..='\u{200F}'
                | '\u{202A}'..='\u{202E}'
                | '\u{2060}'..='\u{206F}'
                | '\u{3164}'
                | '\u{FE00}'..='\u{FE0F}'
                | '\u{FEFF}'
                | '\u{FFA0}'
                | '\u{FFF0}'..='\u{FFF8}'
                | '\u{1BCA0}'..='\u{1BCA3}'
                | '\u{1D173}'..='\u{1D17A}'
                | '\u{E0000}'..='\u{E0FFF}'
        )
}
