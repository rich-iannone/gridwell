# gridwell

Render one table, described once in gridwell's IR (JSON), to HTML, LaTeX, Typst,
RTF, SVG, the terminal, the Pandoc and Quarto ASTs, Word, Excel and PowerPoint
files, and PNG images.

```rust
let json = std::fs::read_to_string("table.json")?;
let table = gridwell::Table::from_json(&json)?;

// By format name, with the format's options as JSON
let html = gridwell::render(&table, "html", None)?;

// Straight to a file, the format from the extension
gridwell::save(&table, std::path::Path::new("table.docx"), None, None)?;
```

Every format is a cargo feature named as the format is (`html`, `latex`, `typst`,
`rtf`, `svg`, `ansi`, `pandoc`, `quarto`, `docx`, `xlsx`, `pptx`, `png`), all on by
default. The crates aren't on crates.io yet, so depend on the repository. To build
only the formats you need:

```toml
[dependencies]
gridwell = { git = "https://github.com/rich-iannone/gridwell", default-features = false, features = ["html", "latex"] }
```

`svg`, `ansi`, `pandoc`, `quarto` and `png` are experimental for now: their output
is valid and has every cell, but their styling is best-effort and may change between
releases (`Writer::experimental()` says which formats are).

The IR, the CLI and the Python and R packages are described in the
[documentation](https://rich-iannone.github.io/gridwell/).

License: MIT (the PNG writer bundles the Roboto fonts, under the SIL Open Font
License 1.1).
