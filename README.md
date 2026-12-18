<p align="center">
  <a href="https://rich-iannone.github.io/gridwell/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/hero.dark.svg">
    <img src="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/hero.light.svg" width="100%" alt="The gridwell wordmark drawing itself into the cells of a table, each letter in a cell of its own, over the faint grid of a spreadsheet. Below: 'Make a table once. Get it in every format your readers use', then its twelve formats, HTML, LaTeX, Typst, RTF, SVG, Terminal, Pandoc, Quarto, Word, Excel, PowerPoint and PNG, and pip install gridwell.">
  </picture>
  </a>
</p>

<p align="center">
<a href="https://pypi.org/project/gridwell/"><img src="https://img.shields.io/pypi/v/gridwell?logo=python&logoColor=white&color=orange" alt="PyPI"></a>
<a href="https://pypi.org/project/gridwell/"><img src="https://img.shields.io/pypi/pyversions/gridwell.svg" alt="Python versions"></a>
<a href="https://pypistats.org/packages/gridwell"><img src="https://img.shields.io/pypi/dm/gridwell" alt="Downloads"></a>
<a href="https://choosealicense.com/licenses/mit/"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="MIT License"></a>
<a href="https://github.com/rich-iannone/gridwell/actions/workflows/ci.yml"><img src="https://github.com/rich-iannone/gridwell/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
</p>

<p align="center">
  <a href="https://rich-iannone.github.io/gridwell/"><strong>Documentation</strong></a> ·
  <a href="https://rich-iannone.github.io/gridwell/guide/getting-started.html">Get Started</a> ·
  <a href="https://rich-iannone.github.io/gridwell/schema/">IR Schema</a> ·
  <a href="https://rich-iannone.github.io/gridwell/api/">API Reference</a> ·
  <a href="https://rich-iannone.github.io/gridwell/gallery/">Gallery</a>
</p>

**gridwell** renders tables. Give it a [Great Tables](https://posit-dev.github.io/great-tables/)
table in Python or a [gt](https://gt.rstudio.com/) table in R, with its title, formatting and
styles, and it writes that same table to **twelve formats**: web pages, LaTeX and Typst
documents, RTF, SVG and PNG images, the terminal, the Pandoc and Quarto ASTs, and real Word,
Excel and PowerPoint files. Titles stay titles, spanners and row groups stay where they were,
formatted numbers stay formatted, and the Excel file holds numbers you can sum, not text.

Its engine is written in Rust, and the Python package, the R package and the command-line tool
all share it, so a table comes out the same whichever you use. Any other tool can use it too, by
describing its tables in gridwell's IR, a JSON format.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/formats.dark.svg">
    <img src="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/formats.light.svg" width="100%" alt="The regional-sales table of gridwell's visual tests, with a title, a Financials spanner, the row groups North America and Europe, a footnote and a source note, saved with table.save() to eight formats that take turns on the stage, each line of code lighting up as its file appears, each as its own viewer draws it: sales.html in Chromium, sales.tex by XeLaTeX, sales.typ by Typst, sales.svg in Chromium, sales.docx in LibreOffice Writer, sales.xlsx in LibreOffice Calc, sales.pptx in LibreOffice Impress, and sales.rtf in LibreOffice Writer.">
  </picture>
</p>

> **Status: alpha.** The API may change between releases. The IR is frozen at 1.0: from here it
> only grows, by minor versions. See the [CHANGELOG](CHANGELOG.md) and the notes of each
> [GitHub Release](https://github.com/rich-iannone/gridwell/releases).

## Installation

```bash
pip install gridwell
pip install "gridwell[gt]"    # with the Great Tables integration
```

There are wheels for Python ≥ 3.10 on Linux, macOS and Windows. Elsewhere pip builds gridwell
from source, which needs a [Rust toolchain](https://rustup.rs/) (≥ 1.85).

The R package isn't on CRAN yet. Install it from a clone of this repository (this needs Rust
≥ 1.85):

```bash
git clone https://github.com/rich-iannone/gridwell.git
R CMD INSTALL gridwell/r-package
```

The `gridwell` command, and the Rust crate (not on crates.io yet):

```bash
cargo install --locked --git https://github.com/rich-iannone/gridwell gridwell-cli
```

```toml
[dependencies]
gridwell = { git = "https://github.com/rich-iannone/gridwell" }
```

## Quick Start

Make a table with Great Tables as you always would, then hand it to `gridwell.Table`:

```python
import pandas as pd
from great_tables import GT
import gridwell

cities = pd.DataFrame({
    "city": ["Toronto", "Montréal", "Calgary", "Ottawa", "Edmonton"],
    "province": ["Ontario", "Quebec", "Alberta", "Ontario", "Alberta"],
    "population": [2794356, 1762949, 1306784, 1017449, 1010899],
    "area": [631.1, 364.7, 820.6, 2788.2, 765.6],
})

gt = (
    GT(cities, rowname_col="city")
    .tab_header(title="Canada's largest cities", subtitle="2021 census")
    .fmt_integer(columns="population")
    .fmt_number(columns="area", decimals=1)
    .cols_label(province="Province", population="Population", area="Area (km²)")
)

table = gridwell.Table(gt)

table.save("cities.docx")   # Word
table.save("cities.xlsx")   # Excel
table.save("cities.pptx")   # PowerPoint
table.save("cities.tex")    # LaTeX; the format comes from the extension
```

In a notebook, `table` shows as HTML. In a terminal, `print(table)` draws it:

```python
>>> print(table)
Canada's largest cities
2021 census
┌────────────┬────────────┬────────────┬────────────┐
│            │ Province   │ Population │ Area (km²) │
├────────────┼────────────┼────────────┼────────────┤
│ Toronto    │ Ontario    │  2,794,356 │      631.1 │
│ Montréal   │ Quebec     │  1,762,949 │      364.7 │
│ Calgary    │ Alberta    │  1,306,784 │      820.6 │
│ Ottawa     │ Ontario    │  1,017,449 │    2,788.2 │
│ Edmonton   │ Alberta    │  1,010,899 │      765.6 │
└────────────┴────────────┴────────────┴────────────┘
```

Great Tables 1.3 uses gridwell itself: with `pip install "great_tables[gridwell]"`, its
`gtsave()` writes `.docx`, `.xlsx`, `.pptx`, `.rtf`, `.typ` and `.svg` files through gridwell,
with no `gridwell.Table` in sight:

<!-- docs-check: skip -->

```python
gt.gtsave("cities.docx")
```

[Get started with gridwell →](https://rich-iannone.github.io/gridwell/guide/getting-started.html)

## Twelve formats

| Format | Name | Extension | Status |
|---|---|---|---|
| HTML | `html` | `.html` | Stable |
| LaTeX | `latex` | `.tex` | Stable |
| Typst | `typst` | `.typ` | Stable |
| RTF | `rtf` | `.rtf` | Stable |
| SVG | `svg` | `.svg` | Experimental |
| Terminal text | `ansi` | `.txt` | Experimental |
| Pandoc AST | `pandoc` | `.json` | Experimental |
| Quarto | `quarto` | `.json` | Experimental |
| Word | `docx` | `.docx` | Stable |
| Excel | `xlsx` | `.xlsx` | Stable |
| PowerPoint | `pptx` | `.pptx` | Stable |
| PNG image | `png` | `.png` | Experimental |

Saving to a file takes the format from the extension, except for `.json`, which could be Pandoc
or Quarto: name the format for those.

SVG, ANSI, Pandoc, Quarto and PNG are experimental for now: their output is valid and has every
cell, but their styling is best-effort and may change between releases.

Each format has options, such as the HTML writer's CSS class prefix or whether the Excel writer
adds its base styles. The [writer options](https://rich-iannone.github.io/gridwell/guide/writer-options.html)
page lists them, and the [feature matrix](https://rich-iannone.github.io/gridwell/guide/feature-matrix.html)
shows, measured from the output, what each format can express.

## Real Word, Excel and PowerPoint files

The Office formats aren't pictures of a table, or HTML with a new extension. A Word table is a
Word table, with merged cells, borders and paragraph styles (`Title`, `Subtitle`,
`SourceNote`) that you can restyle in Word. A PowerPoint table sits centered on its slide, with
the title and notes laid out around it. And Excel gets what a spreadsheet is for, numbers:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/excel.dark.svg">
    <img src="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/excel.light.svg" width="100%" alt="The Quick Start's table of Canada's largest cities as gridwell writes it to Excel, drawn from the workbook itself: gridlines off, the table's own rules, and bold labels. The cursor visits each population, C4 to C8, while the formula bar shows the plain number behind it (2794356 behind 2,794,356), then selects the column, and the status bar shows Count 5 and Sum 7,892,437. Beside it, what three cells show, hold and their number formats: C4 shows 2,794,356, holds 2794356, format #,##0; D4 shows 631.1, holds 631.1, format 0.0; D7 shows 2,788.2, holds 2788.2, format #,##0.0.">
  </picture>
</p>

Great Tables decided how each number reads, and gridwell keeps the number behind the text, with
an Excel number format that shows it the same way. It reads that format off the display:
thousands separators and decimals, currencies and units (`"$"0.00`, `#,##0.00" kg"`),
percentages, millions (`0.00,,"M"`) and negatives in parentheses. Dates and times become date
serials and `TRUE` and `FALSE` become booleans. A display no format can reproduce (`<0.001`,
`Q1 2024`) stays text, so the sheet always reads like the table.

[Output formats →](https://rich-iannone.github.io/gridwell/guide/output-formats.html)

## In your own documents

The text formats come back as strings too, to put in a document of your own:

```python
>>> print(table.render_latex())
{\large\bfseries Canada's largest cities}\\
{\small 2021 census}\\[6pt]
\begin{tabular}{llrr}
\toprule
 & Province & Population & Area (km²) \\
\midrule
Toronto & Ontario & 2,794,356 & 631.1 \\
Montréal & Quebec & 1,762,949 & 364.7 \\
Calgary & Alberta & 1,306,784 & 820.6 \\
Ottawa & Ontario & 1,017,449 & 2,788.2 \\
Edmonton & Alberta & 1,010,899 & 765.6 \\
\bottomrule
\end{tabular}
<BLANKLINE>
```

`render_html()`, `render_typst()` and the rest work the same way, and the binary formats come
back as bytes (`render_docx()`, `render_xlsx()`, `render_png()`). In R Markdown and Quarto, a
`gw_table` that an R chunk returns is shown in the document's own format: HTML, LaTeX (PDF) or
Typst.

## R, with gt

The R package works the same way with gt tables. Every `gw_*` function takes one:

```r
library(gt)
library(gridwell)

cities <- data.frame(
  city = c("Toronto", "Montréal", "Calgary", "Ottawa", "Edmonton"),
  province = c("Ontario", "Quebec", "Alberta", "Ontario", "Alberta"),
  population = c(2794356, 1762949, 1306784, 1017449, 1010899),
  area = c(631.1, 364.7, 820.6, 2788.2, 765.6)
)

gt_cities <- gt(cities, rowname_col = "city") |>
  tab_header(title = "Canada's largest cities", subtitle = "2021 census") |>
  fmt_integer(columns = population) |>
  fmt_number(columns = area, decimals = 1) |>
  cols_label(province = "Province", population = "Population", area = "Area (km²)")

gw_save(gt_cities, "cities.docx")
gw_save(gt_cities, "cities.xlsx")
html <- gw_render_html(gt_cities)
```

`as_gw_table()` converts a gt table once, and the result prints as text in the console:

```r
as_gw_table(gt_cities)
#> <gw_table: 4 columns, 5 rows, titled "Canada's largest cities">
#>
#> Canada's largest cities
#> 2021 census
#> ┌────────────┬────────────┬────────────┬────────────┐
#> │            │ Province   │ Population │ Area (km²) │
#> ├────────────┼────────────┼────────────┼────────────┤
#> │ Toronto    │ Ontario    │  2,794,356 │      631.1 │
#> │ Montréal   │ Quebec     │  1,762,949 │      364.7 │
#> │ Calgary    │ Alberta    │  1,306,784 │      820.6 │
#> │ Ottawa     │ Ontario    │  1,017,449 │    2,788.2 │
#> │ Edmonton   │ Alberta    │  1,010,899 │      765.6 │
#> └────────────┴────────────┴────────────┴────────────┘
```

[gridwell with gt →](https://rich-iannone.github.io/gridwell/guide/integration-gt.html)

## The command line

The `gridwell` command converts a table's IR, such as [`hello.json`](docs/examples/hello.json),
to any format:

```bash
$ gridwell convert hello.json --to typst
#block[
#set align(left)
#table(
  columns: (auto, auto,),
  align: (left, right,),
  stroke: none,
  table.header(
    [#text(weight: "bold")[Name]],
    [#text(weight: "bold")[Score]],
    table.hline(stroke: 0.5pt),
  ),
  [Alice],
  [95],
  [Bob],
  [87],
)
]
```

```bash
gridwell convert hello.json -o hello.docx   # the format comes from the extension
gridwell validate hello.json                # check the IR
gridwell inspect hello.json                 # what's in it: spans, styles, typed values
gridwell formats                            # list the formats and their options
```

[The command line →](https://rich-iannone.github.io/gridwell/guide/cli.html)

## Rust

```rust
let json = std::fs::read_to_string("table.json")?;
let table = gridwell::Table::from_json(&json)?;

// By format name, with the format's options as JSON
let html = gridwell::render(&table, "html", None)?;

// Straight to a file, the format from the extension
gridwell::save(&table, std::path::Path::new("table.docx"), None, None)?;
```

Each format is a cargo feature, all on by default, so you can build only the formats you need.
There's a C ABI as well, in `crates/gridwell-ffi/`.

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/pipeline.dark.svg">
    <img src="https://raw.githubusercontent.com/rich-iannone/gridwell/main/assets/readme/pipeline.light.svg" width="100%" alt="How gridwell works. Great Tables in Python (gridwell.Table(gt)), gt in R (as_gw_table(gt)) or any tool that writes JSON (table.json) decides the table: its data, formatting, locale and styles. Each writes the table as gridwell's IR, a finished table as JSON, with its ir_version 1.0, config, styles, header, column_spec, table and footer. gridwell, one Rust engine used from Python, R, the CLI, C or Rust, parses, validates, lays out and writes it, to twelve formats: HTML, LaTeX, Typst, RTF, SVG, Terminal, Pandoc, Quarto, Word, Excel, PowerPoint and PNG.">
  </picture>
</p>

gridwell draws a firm line between *deciding* how a table looks and *rendering* it:

- **The table tool decides**: the data, the number and date formatting, the locale, and which
  styles go on which cells. It writes all of that into the IR.
- **gridwell renders** that IR, as faithfully as each format allows. It doesn't reformat values
  or interpret the data.

The one deliberate extra is a cell's typed value: the raw number, date or boolean behind its
formatted text, so that Excel cells can hold real values while every other format shows the
formatted text.

## From any other tool

gridwell's IR is a JSON description of a finished table: its cells' text, already formatted,
with the table's spans, styles, title and notes. A tool that writes it gets every format
gridwell has. Here is all of `hello.json`, a column of names and a column of scores:

```json
{
  "ir_version": "1.0",
  "config": { "table_cols": 2, "header_rows": 1, "body_rows": 2 },
  "styles": {},
  "column_spec": [
    { "id": "name", "align": "left" },
    { "id": "score", "align": "right" }
  ],
  "table": {
    "thead": {
      "rows": [
        {
          "role": "column_label",
          "cells": [
            { "content": [{ "type": "text", "value": "Name" }], "scope": "col" },
            { "content": [{ "type": "text", "value": "Score" }], "scope": "col" }
          ]
        }
      ]
    },
    "tbody": [
      {
        "rows": [
          {
            "cells": [
              { "content": [{ "type": "text", "value": "Alice" }] },
              {
                "content": [{ "type": "text", "value": "95" }],
                "typed_value": { "type": "number", "value": 95 }
              }
            ]
          },
          {
            "cells": [
              { "content": [{ "type": "text", "value": "Bob" }] },
              {
                "content": [{ "type": "text", "value": "87" }],
                "typed_value": { "type": "number", "value": 87 }
              }
            ]
          }
        ]
      }
    ]
  }
}
```

The [IR schema](https://rich-iannone.github.io/gridwell/schema/) describes every field, with a
[JSON Schema](https://rich-iannone.github.io/gridwell/schema/ir-1.0.schema.json) (`gridwell
schema` prints it) to check IR against in any language. The [conformance kit](conformance/README.md)
checks an emitter's IR against the tables it should make, and `gridwell inspect` and `gridwell
grid` show what a table holds and how its cells land on the grid.

## Tested against each format's own viewer

A table that renders is only half the job: it has to look right where it's read. So gridwell's
tests open each file the way a reader would:

- **Visual goldens.** Every example table in the corpus is rendered to every format and
  rasterized by that format's own engine: Chromium for HTML and SVG, Typst, XeLaTeX for LaTeX,
  and LibreOffice for Word, Excel, PowerPoint and RTF. CI compares the images with 472
  committed goldens, and the [gallery](https://rich-iannone.github.io/gridwell/gallery/) shows
  them all.
- **Snapshots.** Every writer's output for every example is a committed snapshot, so a change in
  any byte of any format is reviewed.
- **A measured feature matrix.** What each format can express is read off its output, not
  written by hand.
- **The IR is frozen.** A corpus of 1.0 tables, from the examples, the docs, gt and Great
  Tables, must read the same in every later gridwell, and fuzzing throws malformed IR at the
  parser, the validator, the layout and every writer.
- **The docs run.** Every Python, R and Rust example and every `gridwell` command in the docs
  and this README runs in CI, with its output checked.

The [harness README](harness/README.md) has the details, and what CI runs.

## Features

| Feature | Details |
|---|---|
| **Twelve formats** | HTML, LaTeX, Typst, RTF, SVG, PNG, the terminal, Pandoc, Quarto, Word, Excel and PowerPoint |
| **The whole table** | Titles and subtitles, spanners, row groups, summary rows, row and column spans, footnotes and source notes |
| **Styles** | Text color, weight, slant, size and font, fills, borders and alignment, on any cell |
| **Real Office files** | Word tables with paragraph styles, Excel cells with typed values and number formats, PowerPoint tables laid out on a slide |
| **Great Tables and gt** | `gridwell.Table(gt)` in Python, `as_gw_table()` in R, and `gtsave()` in Great Tables 1.3 |
| **Notebooks and documents** | HTML in a notebook, and the document's own format in R Markdown and Quarto |
| **Any language** | A Rust engine, with Python and R packages, a CLI and a C ABI |
| **An open IR** | A frozen, documented JSON format with a JSON Schema and a conformance kit for emitters |
| **Language and direction** | A table's language and right-to-left direction, written in each format's own terms |
| **Warnings** | `table.warnings("latex")` says what a format can't express, instead of dropping it silently |

## Development

The repository holds the Rust workspace (`crates/`: the IR, the layout, a crate per format, the
CLI, the C ABI and the Python bindings), the Python package (`python/`), the R package
(`r-package/`), the conformance kit (`conformance/`), the docs (`docs/`, built with Quarto) and
the visual test harness (`harness/`, `xtask/`).

```bash
cargo test                     # every crate, with each writer's snapshots
pip install maturin && maturin develop --release && pytest
cargo xtask gallery            # render every example to every format
open harness/gallery/index.html
```

The README's figures are drawn by `scripts/readme_graphics.py`, from gridwell's own output and
the visual tests' goldens.

## License

MIT © Richard Iannone. See [LICENSE](LICENSE).
