//! Worksheet names: given by the caller, or derived from each table, and always
//! valid in Excel.

use gridwell_ir::Table;

use crate::render::RenderError;
use crate::SheetSpec;

/// Excel's limit on a sheet name, in UTF-16 code units (what Excel counts).
const MAX_CHARS: usize = 31;

/// Characters Excel refuses in a sheet name.
const FORBIDDEN: [char; 7] = [':', '\\', '/', '?', '*', '[', ']'];

/// A name Excel reserves for its own use.
const RESERVED: &str = "History";

/// Why `name` isn't a valid sheet name, if it isn't.
pub(crate) fn problem(name: &str) -> Option<String> {
    if name.is_empty() {
        return Some("a sheet name can't be empty".into());
    }
    if name.encode_utf16().count() > MAX_CHARS {
        return Some(format!(
            "\"{name}\" is longer than Excel's {MAX_CHARS} characters"
        ));
    }
    if let Some(c) = name.chars().find(|c| FORBIDDEN.contains(c)) {
        return Some(format!(
            "\"{name}\" contains '{c}', which Excel doesn't allow"
        ));
    }
    if name.starts_with('\'') || name.ends_with('\'') {
        return Some(format!("\"{name}\" can't start or end with an apostrophe"));
    }
    if name.eq_ignore_ascii_case(RESERVED) {
        return Some(format!("\"{name}\" is reserved by Excel"));
    }
    None
}

/// `s` cut to at most `max` UTF-16 code units, on a character boundary.
fn cut(s: &str, max: usize) -> String {
    let mut units = 0;
    s.chars()
        .take_while(|c| {
            units += c.len_utf16();
            units <= max
        })
        .collect()
}

/// `raw` made into a valid sheet name: forbidden characters become `_`, control
/// characters are dropped, apostrophes at either end are trimmed, and it's cut
/// to Excel's length. `None` if nothing is left.
fn clean(raw: &str) -> Option<String> {
    let s: String = raw
        .chars()
        .filter(|c| !c.is_control())
        .map(|c| if FORBIDDEN.contains(&c) { '_' } else { c })
        .collect();
    let s = cut(s.trim().trim_matches('\''), MAX_CHARS);
    let s = s.trim().trim_end_matches('\'').to_string();
    if s.is_empty() || s.eq_ignore_ascii_case(RESERVED) {
        None
    } else {
        Some(s)
    }
}

/// The name a table suggests for its sheet: its `config.id`, else the plain
/// text of its title.
fn derived(table: &Table) -> Option<String> {
    let id = table.config.id.as_deref().and_then(clean);
    id.or_else(|| {
        let title = table.header.as_ref()?.title.as_ref()?;
        clean(&gridwell_layout::plain_text(&title.content, " "))
    })
}

/// The sheet names of a workbook of `sheets`, in order.
///
/// A name the caller gave must be valid as it is ([`RenderError::SheetName`]
/// says why not). Any other is derived from its table ([`derived`]), or is
/// `Table` for a workbook of one sheet and `Table N` otherwise; a derived name
/// that clashes (ignoring case) with one before it gets ` (2)`, ` (3)`, ….
/// Two names the caller gave that clash are an error.
pub fn sheet_names(sheets: &[SheetSpec<'_>]) -> Result<Vec<String>, RenderError> {
    if sheets.is_empty() {
        return Err(RenderError::SheetName(
            "a workbook needs at least one table".into(),
        ));
    }
    // The names the caller gave are checked first and reserved, so that a
    // derived name gives way to them wherever they are.
    let mut taken: Vec<String> = Vec::new();
    for spec in sheets {
        if let Some(name) = spec.name {
            if let Some(why) = problem(name) {
                return Err(RenderError::SheetName(why));
            }
            if taken
                .iter()
                .any(|t| t.to_lowercase() == name.to_lowercase())
            {
                return Err(RenderError::SheetName(format!(
                    "two sheets are named \"{name}\""
                )));
            }
            taken.push(name.to_string());
        }
    }
    let mut names = Vec::with_capacity(sheets.len());
    for (i, spec) in sheets.iter().enumerate() {
        let name = match spec.name {
            Some(name) => name.to_string(),
            None => {
                let base = derived(spec.table).unwrap_or_else(|| match sheets.len() {
                    1 => "Table".to_string(),
                    _ => format!("Table {}", i + 1),
                });
                let name = unique(&base, &taken);
                taken.push(name.clone());
                name
            }
        };
        names.push(name);
    }
    Ok(names)
}

/// `base`, or `base (n)` for the first n from 2 that no name in `taken` has
/// (ignoring case), with `base` shortened to keep it within Excel's length.
fn unique(base: &str, taken: &[String]) -> String {
    let clashes = |s: &str| taken.iter().any(|t| t.to_lowercase() == s.to_lowercase());
    if !clashes(base) {
        return base.to_string();
    }
    (2..)
        .map(|n| {
            let suffix = format!(" ({n})");
            format!("{}{suffix}", cut(base, MAX_CHARS - suffix.len()).trim_end())
        })
        .find(|s| !clashes(s))
        .expect("some suffix is free")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn problems() {
        assert!(problem("Sales").is_none());
        assert!(problem("").is_some());
        assert!(problem("a/b").is_some());
        assert!(problem("'quoted'").is_some());
        assert!(problem("history").is_some());
        assert!(problem(&"x".repeat(31)).is_none());
        assert!(problem(&"x".repeat(32)).is_some());
    }

    #[test]
    fn cleaning() {
        assert_eq!(clean("Q1: Sales [EU]").as_deref(), Some("Q1_ Sales _EU_"));
        assert_eq!(clean("'x'").as_deref(), Some("x"));
        assert_eq!(clean("   "), None);
        assert_eq!(clean("History"), None);
        // Cut on a character boundary: 30 ASCII then an emoji (2 UTF-16 units).
        let s = format!("{}😀", "a".repeat(30));
        assert_eq!(clean(&s).unwrap(), "a".repeat(30));
    }

    #[test]
    fn unique_names() {
        let taken = vec!["Sales".to_string(), "sales (2)".to_string()];
        assert_eq!(unique("SALES", &taken), "SALES (3)");
        let long = "y".repeat(31);
        let got = unique(&long, std::slice::from_ref(&long));
        assert_eq!(got, format!("{} (2)", "y".repeat(27)));
        assert_eq!(got.len(), 31);
    }
}
