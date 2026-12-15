//! The format registry: every output format behind one [`Writer`] trait, looked up
//! by name, configured with JSON options, and rendered from validated IR.
//!
//! This is the only place that knows the list of formats. The CLI, the C FFI and
//! the Python and R bindings all render through [`render`] (or [`find`]), so they
//! accept the same format names and options and report the same errors.
//!
//! Each format is a cargo feature named as the format is (`html`, `latex`, …,
//! `pptx`), and every one is on by default. A format whose feature is off isn't
//! in [`REGISTRY`]: asking for it is a [`RenderError::UnknownFormat`].
//!
//! ```
//! # let json = r#"{"ir_version":"1.0","config":{"table_cols":1,"body_rows":1},
//! #   "styles":{"defs":{},"compositions":{},"conditionals":[]},
//! #   "column_spec":[{"id":"a"}],
//! #   "table":{"thead":{"rows":[]},"tbody":[{"rows":[{"cells":[{"content":[]}]}]}]}}"#;
//! let table = gridwell_ir::Table::from_json(json).unwrap();
//! let options = serde_json::json!({ "inline_styles": true });
//! let html = gridwell_render::render(&table, "html", Some(&options)).unwrap();
//! assert!(html.as_text().unwrap().contains("<table"));
//! ```
//!
//! [`save`] renders straight to a file, inferring the format from the extension.
//!
//! # Raw markup
//!
//! A `raw` content node's markup is copied into its format's output unchecked:
//! raw HTML can hold a script, raw LaTeX can read a file. Every format takes the
//! option `raw`; `false` is for IR you don't trust. Then raw HTML is drawn as
//! text and styled runs in every format, HTML included, and raw markup for any
//! other format is dropped ([`gridwell_layout::html::without_raw`]).
//!
//! ```
//! # let json = r#"{"ir_version":"1.0","config":{"table_cols":1,"body_rows":1},
//! #   "styles":{"defs":{},"compositions":{},"conditionals":[]},
//! #   "column_spec":[{"id":"a"}],
//! #   "table":{"thead":{"rows":[]},"tbody":[{"rows":[{"cells":[{"content":[
//! #     {"type":"raw","format":"html","value":"<b>Hi</b><script>alert(1)</script>"}
//! #   ]}]}]}]}}"#;
//! let table = gridwell_ir::Table::from_json(json).unwrap();
//! let untrusted = serde_json::json!({ "raw": false });
//! let html = gridwell_render::render(&table, "html", Some(&untrusted)).unwrap();
//! let html = html.as_text().unwrap();
//! assert!(html.contains(">Hi</span>") && !html.contains("<script>"));
//! ```

pub mod conformance;
mod display;
mod formats;

use std::path::{Path, PathBuf};

use gridwell_ir::{Ignored, InvalidTable, Table, ValidatedTable};
use serde_json::Value;
use thiserror::Error;

#[cfg(feature = "html")]
pub use display::display_html;
pub use display::{describe, display_id};
pub use formats::REGISTRY;
pub use gridwell_layout::unsupported::{Place, Unsupported};
pub use gridwell_layout::SectionKind;

/// Whether a format produces text or bytes.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum OutputKind {
    /// UTF-8 text.
    Text,
    /// A binary file (an OOXML zip package).
    Binary,
}

impl std::fmt::Display for OutputKind {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str(match self {
            OutputKind::Text => "text",
            OutputKind::Binary => "binary",
        })
    }
}

/// A rendered table.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Output {
    Text(String),
    Binary(Vec<u8>),
}

impl Output {
    pub fn kind(&self) -> OutputKind {
        match self {
            Output::Text(_) => OutputKind::Text,
            Output::Binary(_) => OutputKind::Binary,
        }
    }

    /// The text, for text formats.
    pub fn as_text(&self) -> Option<&str> {
        match self {
            Output::Text(s) => Some(s),
            Output::Binary(_) => None,
        }
    }

    /// The bytes to write to a file (UTF-8 for text formats).
    pub fn into_bytes(self) -> Vec<u8> {
        match self {
            Output::Text(s) => s.into_bytes(),
            Output::Binary(b) => b,
        }
    }
}

/// Everything that can go wrong between a format name and its output.
#[derive(Debug, Error)]
pub enum RenderError {
    /// No format has this name.
    #[error("unknown format \"{name}\"; supported formats: {}", names().join(", "))]
    UnknownFormat { name: String },
    /// A text-only or binary-only API was asked for a format of the other kind.
    #[error("\"{format}\" is a {actual} format, not {expected}")]
    WrongKind {
        format: &'static str,
        expected: OutputKind,
        actual: OutputKind,
    },
    /// The IR failed validation.
    #[error(transparent)]
    InvalidTable(#[from] InvalidTable),
    /// The options are not valid for the format (unknown field, wrong type, value
    /// out of range, malformed JSON).
    #[error("invalid options for \"{format}\": {message}")]
    InvalidOptions { format: String, message: String },
    /// The writer itself failed.
    #[error("{format} writer failed: {message}")]
    Writer {
        format: &'static str,
        message: String,
    },
    /// No format was given and the path has no extension to infer one from.
    #[error("cannot infer the format of \"{}\": it has no file extension; pass a format", path.display())]
    NoExtension { path: PathBuf },
    /// No format writes files with this extension.
    #[error(
        "cannot infer the format of \"{}\": no format writes \".{extension}\" files \
         (known extensions: {}); pass a format",
        path.display(),
        extensions().join(", ")
    )]
    UnknownExtension { path: PathBuf, extension: String },
    /// More than one format writes files with this extension.
    #[error(
        "cannot infer the format of \"{}\": \".{extension}\" files can be {}; pass a format",
        path.display(),
        formats.join(" or ")
    )]
    AmbiguousExtension {
        path: PathBuf,
        extension: String,
        formats: Vec<&'static str>,
    },
    /// Writing the file failed.
    #[error("cannot write \"{}\": {source}", path.display())]
    Io {
        path: PathBuf,
        source: std::io::Error,
    },
}

/// One output format.
///
/// Implementations take a [`ValidatedTable`], so they can never be handed malformed
/// IR, and options as JSON (`None` or `null` means all defaults).
pub trait Writer: Send + Sync {
    /// The name formats are looked up by (lowercase), e.g. `"html"`.
    fn name(&self) -> &'static str;
    /// A one-line description.
    fn description(&self) -> &'static str;
    fn kind(&self) -> OutputKind;
    /// The usual file extension, without the dot.
    fn extension(&self) -> &'static str;
    /// The IANA media type (or the conventional one where none is registered).
    fn media_type(&self) -> &'static str;
    /// Whether the format is experimental. Its output is valid and has every cell,
    /// but it isn't held to the feature matrix: styling is best-effort, and how the
    /// table looks may change between releases. (SVG, ANSI, Pandoc, Quarto and
    /// PPTX, for now.)
    fn experimental(&self) -> bool;
    /// The options this format accepts, with their default values: `raw`, which
    /// every format takes (see [Raw markup](#raw-markup)), and the format's own.
    fn default_options(&self) -> Value;
    /// Render the table.
    fn render(
        &self,
        table: &ValidatedTable<'_>,
        options: Option<&Value>,
    ) -> Result<Output, RenderError>;
    /// The features of the table this format can't express, and where it uses
    /// them (see [`warnings`]). Empty by default: only the formats of the
    /// feature matrix report what they drop.
    fn unsupported(&self, table: &ValidatedTable<'_>) -> Vec<Unsupported> {
        let _ = table;
        Vec::new()
    }
}

/// Something a valid table's output will lack. A warning, not an error: the
/// table renders.
#[derive(Debug, Clone, PartialEq, Eq)]
#[non_exhaustive]
pub enum Warning {
    /// The table is a newer minor IR version than this gridwell reads
    /// ([`Table::is_newer_minor`]): what the newer minors added is ignored.
    NewerIrVersion {
        /// The table's `ir_version`.
        version: String,
    },
    /// Something in the table this gridwell doesn't read, left out of the output
    /// ([`Table::readable`]).
    Ignored(Ignored),
    /// A feature a format can't express.
    Unsupported(UnsupportedFeature),
}

impl Warning {
    /// The rule a newer minor version reports under.
    pub const NEWER_IR_VERSION: &'static str = "NEWER_IR_VERSION";

    /// The rule the warning reports under, as validation errors report theirs.
    pub fn rule(&self) -> &'static str {
        match self {
            Warning::NewerIrVersion { .. } => Self::NEWER_IR_VERSION,
            Warning::Ignored(i) => i.rule(),
            Warning::Unsupported(_) => UnsupportedFeature::RULE,
        }
    }

    /// The unsupported feature, for that kind of warning.
    pub fn as_unsupported(&self) -> Option<&UnsupportedFeature> {
        match self {
            Warning::Unsupported(u) => Some(u),
            Warning::NewerIrVersion { .. } | Warning::Ignored(_) => None,
        }
    }
}

impl std::fmt::Display for Warning {
    /// `[NEWER_IR_VERSION] the table is IR 1.2, newer than the IR 1.0 this
    /// gridwell reads: …`, or an [`Ignored`]'s or [`UnsupportedFeature`]'s
    /// message.
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Warning::NewerIrVersion { version } => write!(
                f,
                "[{}] the table is IR {version}, newer than the IR {} this gridwell \
                 reads: anything a newer IR version added is left out (a newer gridwell \
                 may render it)",
                Self::NEWER_IR_VERSION,
                gridwell_ir::IR_VERSION
            ),
            Warning::Ignored(i) => i.fmt(f),
            Warning::Unsupported(u) => u.fmt(f),
        }
    }
}

/// A feature of a table that a format can't express: the output drops or
/// approximates it.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct UnsupportedFeature {
    /// The format, by name (`"latex"`).
    pub format: &'static str,
    /// The feature, as the feature matrix names it (`"vertical-align"`).
    pub feature: &'static str,
    /// Why the format can't express it, and what its output does instead.
    pub reason: &'static str,
    /// Where the table uses it, in document order; never empty.
    pub places: Vec<Place>,
}

impl UnsupportedFeature {
    /// The rule every unsupported feature reports under.
    pub const RULE: &'static str = "UNSUPPORTED_FEATURE";
}

impl std::fmt::Display for UnsupportedFeature {
    /// `[UNSUPPORTED_FEATURE] latex can't express vertical-align (group 1 row 1,
    /// column 2 and 1 other place): a tabular row …`
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        write!(
            f,
            "[{}] {} can't express {} (",
            Self::RULE,
            self.format,
            self.feature
        )?;
        if let Some(first) = self.places.first() {
            write!(f, "{first}")?;
        }
        match self.places.len() {
            0 | 1 => {}
            2 => write!(f, " and 1 other place")?,
            n => write!(f, " and {} other places", n - 1)?,
        }
        write!(f, "): {}", self.reason)
    }
}

/// Validate `table`, then list what its output will lack: first that the table
/// is a newer minor IR version, if it is; then what this gridwell doesn't read
/// in it, in document order; then the features it uses that `format` can't
/// express (every format's, in registry order, for `None`). A valid table with
/// warnings still renders.
pub fn warnings(table: &Table, format: Option<&str>) -> Result<Vec<Warning>, RenderError> {
    let writers = match format {
        Some(name) => vec![find(name)?],
        None => REGISTRY.to_vec(),
    };
    let validated = table.validated()?;
    let version = table.is_newer_minor().then(|| Warning::NewerIrVersion {
        version: table.ir_version.clone(),
    });
    let ignored = validated.ignored().iter().cloned().map(Warning::Ignored);
    Ok(version
        .into_iter()
        .chain(ignored)
        .chain(writers.into_iter().flat_map(|w| {
            w.unsupported(&validated).into_iter().map(move |u| {
                Warning::Unsupported(UnsupportedFeature {
                    format: w.name(),
                    feature: u.feature,
                    reason: u.reason,
                    places: u.places,
                })
            })
        }))
        .collect())
}

/// Every format name, in registry order.
pub fn names() -> Vec<&'static str> {
    REGISTRY.iter().map(|w| w.name()).collect()
}

/// Every file extension (without the dot), in registry order, without repeats.
pub fn extensions() -> Vec<&'static str> {
    let mut exts: Vec<&'static str> = Vec::new();
    for w in REGISTRY {
        if !exts.contains(&w.extension()) {
            exts.push(w.extension());
        }
    }
    exts
}

/// Look up a format by name (case-insensitive, surrounding whitespace ignored).
pub fn find(name: &str) -> Result<&'static dyn Writer, RenderError> {
    let key = name.trim().to_ascii_lowercase();
    REGISTRY
        .iter()
        .copied()
        .find(|w| w.name() == key)
        .ok_or_else(|| RenderError::UnknownFormat {
            name: name.to_string(),
        })
}

/// Validate `table`, then render it to `format` with `options`.
///
/// The format is looked up (and the options checked) before validation, so a typo
/// in the format name is reported even for invalid IR.
pub fn render(table: &Table, format: &str, options: Option<&Value>) -> Result<Output, RenderError> {
    let writer = find(format)?;
    let validated = table.validated()?;
    writer.render(&validated, options)
}

/// [`render`] with options given as a JSON string (as the FFI and the bindings
/// receive them). `None` or an empty string means all defaults.
pub fn render_with_json_options(
    table: &Table,
    format: &str,
    options: Option<&str>,
) -> Result<Output, RenderError> {
    let writer = find(format)?;
    let options = json_options(writer, options)?;
    let validated = table.validated()?;
    writer.render(&validated, options.as_ref())
}

/// Options given as a JSON string: `None` or an empty string means all defaults.
fn json_options(writer: &dyn Writer, options: Option<&str>) -> Result<Option<Value>, RenderError> {
    match options.map(str::trim).filter(|s| !s.is_empty()) {
        None => Ok(None),
        Some(json) => {
            serde_json::from_str::<Value>(json)
                .map(Some)
                .map_err(|e| RenderError::InvalidOptions {
                    format: writer.name().to_string(),
                    message: format!("not valid JSON: {e}"),
                })
        }
    }
}

/// The format that writes files like `path`, from its extension (case-insensitive).
///
/// Errors if the path has no extension, if no format uses it, or if several do
/// (`.json` is both `pandoc` and `quarto`).
pub fn format_for_path(path: &Path) -> Result<&'static dyn Writer, RenderError> {
    let extension = path
        .extension()
        .and_then(|e| e.to_str())
        .filter(|e| !e.is_empty())
        .ok_or_else(|| RenderError::NoExtension {
            path: path.to_path_buf(),
        })?;
    let key = extension.to_ascii_lowercase();
    let matches: Vec<&'static dyn Writer> = REGISTRY
        .iter()
        .copied()
        .filter(|w| w.extension() == key)
        .collect();
    match matches.as_slice() {
        [writer] => Ok(*writer),
        [] => Err(RenderError::UnknownExtension {
            path: path.to_path_buf(),
            extension: extension.to_string(),
        }),
        several => Err(RenderError::AmbiguousExtension {
            path: path.to_path_buf(),
            extension: extension.to_string(),
            formats: several.iter().map(|w| w.name()).collect(),
        }),
    }
}

/// Validate `table`, render it, and write the result to `path`.
///
/// The format is `format` if given, else inferred from the extension
/// ([`format_for_path`]). Options are a JSON string as in
/// [`render_with_json_options`], with file defaults on top of the format's own:
/// `ansi` writes plain text (`color: false`) unless `color` is set. The bytes are
/// written unchanged (text as UTF-8, no added newline); nothing is written if
/// rendering fails. Returns the format used.
pub fn save(
    table: &Table,
    path: &Path,
    format: Option<&str>,
    options: Option<&str>,
) -> Result<&'static dyn Writer, RenderError> {
    let writer = match format {
        Some(name) => find(name)?,
        None => format_for_path(path)?,
    };
    let mut options = json_options(writer, options)?;
    apply_file_defaults(writer, &mut options);
    let validated = table.validated()?;
    let output = writer.render(&validated, options.as_ref())?;
    std::fs::write(path, output.into_bytes()).map_err(|source| RenderError::Io {
        path: path.to_path_buf(),
        source,
    })?;
    Ok(writer)
}

/// Fill in options that differ for files, unless the caller set them. Options that
/// aren't an object are left alone (the writer reports them).
fn apply_file_defaults(writer: &dyn Writer, options: &mut Option<Value>) {
    let defaults: &[(&str, Value)] = match writer.name() {
        "ansi" => &[("color", Value::Bool(false))],
        _ => return,
    };
    let object = match options {
        None | Some(Value::Null) => options.insert(Value::Object(Default::default())),
        Some(v) => v,
    };
    if let Value::Object(map) = object {
        for (key, value) in defaults {
            map.entry(*key).or_insert_with(|| value.clone());
        }
    }
}

/// [`render`] for a text format; a binary format is a [`RenderError::WrongKind`].
pub fn render_text(
    table: &Table,
    format: &str,
    options: Option<&str>,
) -> Result<String, RenderError> {
    expect_kind(format, OutputKind::Text)?;
    match render_with_json_options(table, format, options)? {
        Output::Text(s) => Ok(s),
        Output::Binary(_) => unreachable!("kind checked"),
    }
}

/// [`render`] for a binary format; a text format is a [`RenderError::WrongKind`].
pub fn render_binary(
    table: &Table,
    format: &str,
    options: Option<&str>,
) -> Result<Vec<u8>, RenderError> {
    expect_kind(format, OutputKind::Binary)?;
    match render_with_json_options(table, format, options)? {
        Output::Binary(b) => Ok(b),
        Output::Text(_) => unreachable!("kind checked"),
    }
}

fn expect_kind(format: &str, expected: OutputKind) -> Result<(), RenderError> {
    let writer = find(format)?;
    if writer.kind() == expected {
        Ok(())
    } else {
        Err(RenderError::WrongKind {
            format: writer.name(),
            expected,
            actual: writer.kind(),
        })
    }
}

/// One worksheet of a workbook ([`render_workbook`]): a table and, optionally,
/// its sheet name.
#[cfg(feature = "xlsx")]
#[derive(Debug, Clone, Copy)]
pub struct WorkbookSheet<'a> {
    pub table: &'a Table,
    /// The sheet's name. Without one, the table's `config.id`, else its title,
    /// made valid for Excel; else `Table` (one sheet) or `Table N`.
    pub name: Option<&'a str>,
}

/// Render several tables to one Excel workbook, one worksheet per table in
/// order. `options` are the `xlsx` format's, as JSON, and apply to every sheet.
///
/// Every table is validated first: the first invalid one is the error, and
/// nothing is rendered. A sheet name Excel won't take (too long, a character
/// such as `/` or `[`, a clash with another, ignoring case), and an empty list,
/// are [`RenderError::InvalidOptions`].
#[cfg(feature = "xlsx")]
pub fn render_workbook(
    sheets: &[WorkbookSheet<'_>],
    options: Option<&str>,
) -> Result<Vec<u8>, RenderError> {
    let writer = find("xlsx")?;
    let options = json_options(writer, options)?;
    let validated = sheets
        .iter()
        .map(|s| s.table.validated())
        .collect::<Result<Vec<_>, _>>()?;
    let sheets: Vec<_> = validated
        .iter()
        .zip(sheets)
        .map(|(v, s)| (v, s.name))
        .collect();
    formats::xlsx_workbook(&sheets, options.as_ref())
}

/// [`render_workbook`] to a file. Nothing is written if rendering fails.
#[cfg(feature = "xlsx")]
pub fn save_workbook(
    sheets: &[WorkbookSheet<'_>],
    path: &Path,
    options: Option<&str>,
) -> Result<(), RenderError> {
    let bytes = render_workbook(sheets, options)?;
    std::fs::write(path, bytes).map_err(|source| RenderError::Io {
        path: path.to_path_buf(),
        source,
    })
}

/// Each sheet's name and its `xlsx` [`warnings`], in order.
#[cfg(feature = "xlsx")]
pub fn workbook_warnings(
    sheets: &[WorkbookSheet<'_>],
) -> Result<Vec<(String, Vec<Warning>)>, RenderError> {
    let specs: Vec<_> = sheets
        .iter()
        .map(|s| gridwell_writer_xlsx::SheetSpec {
            table: s.table,
            name: s.name,
        })
        .collect();
    let names =
        gridwell_writer_xlsx::sheet_names(&specs).map_err(|e| RenderError::InvalidOptions {
            format: "xlsx".into(),
            message: e.to_string(),
        })?;
    names
        .into_iter()
        .zip(sheets)
        .map(|(name, s)| Ok((name, warnings(s.table, Some("xlsx"))?)))
        .collect()
}
