//! PNG output (experimental): the SVG writer's image of a table, rasterized in
//! the process by [resvg](https://github.com/linebender/resvg), so a PNG needs no
//! browser.
//!
//! The SVG writer lays text out at Roboto's widths, and the PNG is drawn with
//! Roboto, bundled (regular, bold, italic and bold italic, under the SIL Open
//! Font License 1.1: `fonts/OFL.txt`), so text fills the room measured for it
//! on every machine. A character Roboto lacks (CJK, Arabic, emoji, …) is drawn
//! with a system font that has it; with none, it's an empty box, and
//! [`unsupported`] says where. Images are drawn only when embedded as `data:`
//! URIs, as in the SVG: nothing is read from disk or the network.

mod fonts;
mod limits;

use gridwell_core::Color;
use gridwell_ir::Table;
use gridwell_writer_svg::{SvgConfig, SvgWriter};
use resvg::tiny_skia::{self, Pixmap, Transform};
use resvg::usvg::{self, ImageHrefResolver};
use thiserror::Error;

pub use limits::unsupported;

/// The most pixels a PNG may have (200 MB while it's drawn).
pub const MAX_PIXELS: u64 = 50_000_000;

#[derive(Debug, Error)]
pub enum RenderError {
    #[error(transparent)]
    Svg(#[from] gridwell_writer_svg::RenderError),
    /// resvg can't read the SVG (a bug in the SVG writer, if it happens).
    #[error("the SVG can't be drawn: {0}")]
    Parse(String),
    #[error("the image would be {width}×{height} pixels, more than {MAX_PIXELS}: lower `zoom`")]
    TooLarge { width: u64, height: u64 },
    #[error("the PNG can't be encoded: {0}")]
    Encode(String),
}

/// Configuration for PNG rendering: the image's own options, then the SVG
/// writer's layout options (see [`SvgConfig`]). The font is always Roboto, the
/// one the layout measures.
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize)]
#[serde(default, deny_unknown_fields)]
pub struct PngConfig {
    /// Pixels per CSS pixel: `2` (the default) is sharp on a high-density screen;
    /// `1` is the table at its natural size.
    pub zoom: f64,
    /// Space around the table, in CSS pixels.
    pub margin: f64,
    /// The color under the table (a CSS color; `transparent` for none).
    pub background: String,
    /// Draw what Roboto lacks with the system's fonts. Off: Roboto alone, so the
    /// image is the same on every machine, but what Roboto lacks is empty boxes.
    pub system_fonts: bool,
    /// Default font size in pixels.
    pub font_size: f64,
    /// Minimum row height in pixels (0: rows are as tall as their content).
    pub row_height: f64,
    /// Horizontal padding of body cells in pixels.
    pub cell_padding_x: f64,
    /// Vertical padding of body cells in pixels.
    pub cell_padding_y: f64,
    /// Width in px: heading and note lines wrap at the larger of the table's width
    /// and eight times this (about a page).
    pub default_col_width: f64,
    /// Draw gridwell's default look (the rules, the text color).
    pub base_styles: bool,
}

impl Default for PngConfig {
    fn default() -> Self {
        let svg = SvgConfig::default();
        Self {
            zoom: 2.0,
            margin: 0.0,
            background: "white".to_string(),
            system_fonts: true,
            font_size: svg.font_size,
            row_height: svg.row_height,
            cell_padding_x: svg.cell_padding_x,
            cell_padding_y: svg.cell_padding_y,
            default_col_width: svg.default_col_width,
            base_styles: svg.base_styles,
        }
    }
}

impl PngConfig {
    /// The SVG writer's configuration for the image.
    pub fn svg(&self) -> SvgConfig {
        SvgConfig {
            font_size: self.font_size,
            row_height: self.row_height,
            cell_padding_x: self.cell_padding_x,
            cell_padding_y: self.cell_padding_y,
            default_col_width: self.default_col_width,
            base_styles: self.base_styles,
            ..SvgConfig::default()
        }
    }
}

/// `zoom` must be greater than 0 and at most 16, `margin` 0–10000, `background` a
/// CSS color, and the layout options as the SVG writer takes them.
pub fn check_config(o: &PngConfig) -> Result<(), String> {
    if !(o.zoom.is_finite() && o.zoom > 0.0 && o.zoom <= 16.0) {
        return Err(format!(
            "zoom must be greater than 0, at most 16; got {}",
            o.zoom
        ));
    }
    if !(o.margin.is_finite() && (0.0..=10_000.0).contains(&o.margin)) {
        return Err(format!("margin must be 0–10000; got {}", o.margin));
    }
    o.background
        .parse::<Color>()
        .map_err(|e| format!("background: {e}"))?;
    gridwell_writer_svg::check_config(&o.svg())
}

/// PNG writer: converts a gridwell IR Table into PNG bytes.
pub struct PngWriter {
    pub config: PngConfig,
}

impl PngWriter {
    pub fn new() -> Self {
        Self {
            config: PngConfig::default(),
        }
    }

    pub fn with_config(config: PngConfig) -> Self {
        Self { config }
    }

    pub fn render(&self, table: &Table) -> Result<Vec<u8>, RenderError> {
        let c = &self.config;
        let svg = SvgWriter::with_config(c.svg()).render_for_resvg(table)?;
        // The size is checked before resvg reads the SVG: one too large for its
        // (f32) sizes is then this error, not an SVG it can't read.
        let (w, h) = svg_size(&svg).ok_or_else(|| RenderError::Parse("no size".into()))?;
        let side = |v: f64| ((v + 2.0 * c.margin) * c.zoom).ceil().max(1.0) as u64;
        let (width, height) = (side(w), side(h));
        let too_large = RenderError::TooLarge { width, height };
        if width.saturating_mul(height) > MAX_PIXELS {
            return Err(too_large);
        }
        let tree = usvg::Tree::from_str(&svg, &options(c.system_fonts))
            .map_err(|e| RenderError::Parse(e.to_string()))?;
        let mut pixmap = Pixmap::new(width as u32, height as u32).ok_or(too_large)?;
        // (`check_config` has checked the color.)
        let bg = c.background.parse::<Color>().unwrap_or(Color::TRANSPARENT);
        if !bg.is_transparent() {
            pixmap.fill(tiny_skia::Color::from_rgba8(bg.r, bg.g, bg.b, bg.a));
        }
        let (zoom, offset) = (c.zoom as f32, (c.margin * c.zoom) as f32);
        let transform = Transform::from_row(zoom, 0.0, 0.0, zoom, offset, offset);
        resvg::render(&tree, transform, &mut pixmap.as_mut());
        pixmap
            .encode_png()
            .map_err(|e| RenderError::Encode(e.to_string()))
    }
}

impl Default for PngWriter {
    fn default() -> Self {
        Self::new()
    }
}

pub fn render_png(table: &Table) -> Result<Vec<u8>, RenderError> {
    PngWriter::new().render(table)
}

/// The width and height of the SVG writer's image, in CSS pixels: its root
/// element's, on the first line.
fn svg_size(svg: &str) -> Option<(f64, f64)> {
    let root = svg.lines().next()?;
    let attr = |name: &str| -> Option<f64> {
        let start = root.find(&format!(" {name}=\""))? + name.len() + 3;
        root[start..].split('"').next()?.parse().ok()
    };
    Some((attr("width")?, attr("height")?))
}

/// resvg's options: the fonts, Roboto first (and a fallback in the text's style,
/// [`fonts::fallback`]), and images only from `data:` URIs (the SVG writer links
/// no other, but an embedded SVG image could).
fn options(system_fonts: bool) -> usvg::Options<'static> {
    usvg::Options {
        font_family: fonts::FAMILY.to_string(),
        fontdb: fonts::database(system_fonts),
        font_resolver: usvg::FontResolver {
            select_fallback: Box::new(fonts::fallback),
            ..usvg::FontResolver::default()
        },
        image_href_resolver: ImageHrefResolver {
            resolve_string: Box::new(|_, _| None),
            ..ImageHrefResolver::default()
        },
        ..usvg::Options::default()
    }
}

#[cfg(test)]
mod tests;
