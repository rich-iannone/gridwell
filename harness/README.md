# Gridwell test harness

A single corpus of example tables, rendered to every output format, verified two
ways:

1. **Textual snapshots** (`insta`) — the hard regression gate on *all* 11 text and Office writers (PNG, an image
   of the SVG, is checked by its own tests).
2. **Visual gallery + image diff** — rendered PNGs you can *see*, with an
   automated perceptual diff on a small deterministic subset.

## Layout

```
crates/gridwell-testkit/   # builder DSL + the example registry (source of truth)
xtask/                     # harness tooling: corpus, gallery, image diff
harness/
  Dockerfile               # pinned renderer toolchain (chromium/xelatex/typst/libreoffice/…)
  goldens/<fmt>/<name>.png # committed golden images for the gated subset
  gt-reference/            # real gt tables: gt's HTML + gridwell IR (committed)
  gt-reference-py/         # the same tables in Great Tables: its HTML + IR (committed)
  corpus/                  # generated IR JSON            (gitignored)
  gallery/                 # generated gallery + previews (gitignored)
```

## The corpus

Every example lives in [`gridwell-testkit`](../crates/gridwell-testkit) as a
function that builds a `gridwell_ir::Table` via the fluent builder, registered in
`examples::all()` with a name, category, and feature tags. It is the single
source of truth for both the snapshot tests and this harness.

Add an example by writing a `fn` in `crates/gridwell-testkit/src/examples.rs` and
adding one `ex(...)` line to `all()`. The crate's tests assert every example is
valid, uniquely named, and round-trips through JSON.

## Textual snapshots (all formats)

Each writer's `tests/snapshots.rs` renders every example and asserts a named
snapshot (`crates/gridwell-writer-*/tests/snapshots/snapshots__<name>.snap`).
Binary writers (docx/xlsx/pptx) snapshot the unzipped XML plus a zip-validity
check.

```bash
cargo test                       # run the gate (594 snapshots)
cargo insta review               # review pending changes interactively
INSTA_UPDATE=always cargo test   # accept all changes (regenerate .snap files)
```

The committed `.snap` files are the accept-log; a `.snap.new` file marks a
changed snapshot awaiting review.

## Visual gallery (see the rendered result)

```bash
cargo xtask corpus     # write harness/corpus/<name>.json for every example
cargo xtask gallery    # render every example to every format, rasterize, build the gallery
open harness/gallery/index.html
```

The gallery is a matrix of examples × formats. Text formats (ANSI/Pandoc/Quarto)
are shown as source; everything else is rasterized to a PNG by shelling out to an
external renderer:

| Format(s)                     | Rasterizer            |
|-------------------------------|-----------------------|
| HTML                          | headless Chromium     |
| SVG                           | headless Chromium     |
| Typst                         | `typst compile`       |
| LaTeX                         | xelatex → pdftoppm    |
| RTF, DOCX, XLSX, PPTX         | LibreOffice → pdftoppm|

Missing renderers degrade gracefully: the cell is marked *unavailable* instead of
failing the run, so the gallery is useful even on a machine without the full
toolchain.

Rendering details that keep previews faithful:

- **HTML** is screenshotted in a 1200×1600 CSS-px window. If the table reaches the
  window's right or bottom edge, it is re-rendered at 3000×4800. If it still
  doesn't fit, the cell fails rather than showing a silently clipped table.
- **Typst** renders on an auto-width page, except when `columns:` uses `fr` or `%`.
  On an auto-width page those collapse to zero width, so such tables get a 16cm
  page, as in a real document.
- **SVG** is opened as a file in headless Chromium, as a browser shows it, in the
  same windows as HTML, and drawn on white like the other formats. A browser
  draws color emoji and honors `textLength`; librsvg does neither (it stays in the
  image for the SVG writer's width calibration, which needs a viewer that ignores
  `textLength`).
- Images in the corpus are embedded `data:` URIs, since renderers run offline.

## gt vs gridwell HTML (report only)

`harness/gallery/gt.html` puts gt's own HTML for real gt tables next to
gridwell's HTML for the same tables, with a pixel diff. gt's look is the target
for gridwell's default HTML; this page measures how close it is.

- **Inputs** (committed): `harness/gt-reference/<name>.gt.html` (gt's
  `as_raw_html(inline_css = FALSE)`) and `<name>.ir.json` (`gt_to_ir()` of the same
  table), plus `manifest.json` (case descriptions, the R, gt and gridwell versions
  used, and `ir_emitter`: `"gt"` when the IR came from gt's own `as_gridwell()`,
  `"gridwell"` from gridwell's copy; `make.R` uses gt's when there is one). The
  cases are the conformance kit's, defined in `conformance/cases.R`; `make.R` writes
  the files. Checking them in means the harness image needs no R.
- **Rendering**: both sides are screenshotted in the same Chromium as **bare
  pages**: a UTF-8 doctype wrapper and a page margin, with no harness styling (the
  gallery's HTML previews are rendered the same way). So the gridwell side is what
  a saved `.html` file really looks like.
- **Score**: the share of differing pixels when both images sit top-left on a
  white canvas the size of the larger one (lower is closer), with both sizes. A
  diff image shows the differing pixels in red. It is a coarse trend measure, not a
  perceptual metric: a table that is laid out a few pixels taller shifts every row
  below. Read the images, not just the number.
- **Report only**: the scores go into the run summary, and nothing here fails CI.

```bash
cargo xtask gt        # just this page (seconds); `cargo xtask gallery` builds it too
open harness/gallery/gt.html
```

Regenerate the references after changing the gt emitter or upgrading gt, from
the repository root (the R tests fail if the checked-in IR no longer matches
`gt_to_ir()` with the manifest's emitter, when run with the gt version in the
manifest; they also fail once gt has `as_gridwell()` while the references still come
from gridwell's copy):

```bash
R CMD INSTALL r-package
Rscript harness/gt-reference/make.R
```

Then run `python conformance/make.py`: the conformance kit's expected grids are
made from these files (see `conformance/README.md`). Add a case by adding it to
`conformance/cases.R` and `conformance/cases.py` and regenerating both reference
sets. The xtask tests check that the manifest and files agree and that gt's HTML
is self-contained.

## Great Tables vs gridwell HTML (report only)

`harness/gallery/great-tables.html` is the same page for Great Tables (Python):
its own HTML next to gridwell's for the same tables, via `gridwell.gt_to_ir()`.
It measures the Python emitter the way the gt page measures the R one, and is
built and scored the same way.

- **Inputs** (committed): `harness/gt-reference-py/<name>.gt.html` (Great Tables'
  `as_raw_html()`), `<name>.ir.json` and `manifest.json` (with the Python, Great
  Tables and gridwell versions used, and `ir_emitter`: `"great_tables"` for Great
  Tables' own `GT.as_gridwell()`, which `make.py` uses when there is one, or
  `"gridwell"`). The cases are in `conformance/cases.py`, which mirrors
  `conformance/cases.R`: the same names and tables, so the two pages can be read
  side by side (an xtask test checks that the names agree). `make.py` writes the
  files.
- `cargo xtask gt` builds both pages.

Regenerate the references after changing the Great Tables emitter or upgrading
Great Tables, in an environment with the development gridwell, `great_tables` and
`pandas` installed (the Python tests fail if the checked-in IR no longer matches
`gt_to_ir()` with the manifest's emitter, when run with the Great Tables version in
the manifest; they also fail once Great Tables has `GT.as_gridwell()` while the
references still come from gridwell's copy):

```bash
maturin develop --release
python harness/gt-reference-py/make.py
python conformance/make.py
```

## gridwell HTML vs SVG (report only)

`harness/gallery/svg.html` puts gridwell's HTML next to its SVG for the same table,
for every corpus example and every gt reference (named `gt-<case>`), both with
default writer options, with a pixel diff. The HTML look is within ~1% of gt, so it
is the SVG writer's target. Both are screenshotted as bare pages in the same
Chromium (the SVG inline, without its XML declaration), and scored like the gt page.
Report only.

```bash
cargo xtask svg       # just this page; `cargo xtask gallery` builds it too
open harness/gallery/svg.html
```

## Visual regression gate (gated subset)

Pixel-diffing rasterized output is only reliable for **deterministic** renderers,
so the *blocking* image gate covers only formats shown to render the same every
time in the pinned image — now every rasterized format: **HTML, SVG, Typst,
LaTeX, RTF, DOCX, XLSX and PPTX** (the last four via LibreOffice). Each was
pixel-identical on a second pass in the determinism probe, and RTF/DOCX/XLSX/PPTX
goldens came out byte-identical in a later run (CI runs 37148204369, 37161922872).
The text formats (ANSI, Pandoc, Quarto) are covered by snapshots.

```bash
cargo xtask gallery --check    # diff gated formats vs harness/goldens; exit 2 on regression
cargo xtask gallery --accept   # update goldens from the current render (the visual "approve")
```

A comparison is a regression when more than 0.5% of pixels differ beyond a small
per-channel tolerance, or dimensions change. For the gated formats, `--check` also
fails when:

- a golden is **missing** (otherwise an empty `goldens/` makes the gate a no-op),
- a gated cell could **not be rendered** (the pinned image has every gated
  renderer, so this is a real failure rather than graceful degradation), or
- a golden is **stale** (no example of that name exists any more).

Changes in ungated formats are reported but never block. Locally, without the
pinned toolchain, expect `--check` to fail. Use it in Docker or rely on CI.

Every run also writes `harness/proposed-goldens/<fmt>/<name>.png`: each gated
render, laid out exactly like `harness/goldens/`.

### Which formats can be gated: the determinism probe

A format is gated only once its images are shown to come out the same every time.

```bash
cargo xtask gallery        # first render
cargo xtask determinism    # rasterize every ungated format again and compare
```

`determinism` re-rasterizes the gallery's output for every ungated rasterized
format in a separate scratch directory (fresh LibreOffice profile, fresh TeX files) and
reports, per format, how many images are pixel-identical, within the gate's
tolerance, or different. It also adds those formats' gallery images to
`harness/proposed-goldens/`, so a format found deterministic can be gated and
blessed from the same CI run. The probe shows determinism within one run; the
first gated run after blessing shows it across runs. (It's how LaTeX, RTF, DOCX,
XLSX and PPTX were gated; with every rasterized format gated it reports nothing,
until a format is added or ungated.)

### Blessing goldens from CI (no Docker needed)

The `gallery` job in `visual.yml` uploads a **`proposed-goldens`** artifact on
every run, rendered in the pinned image. To seed or update goldens:

1. Open the workflow run (for a PR, its own run) → *Artifacts* → download
   `proposed-goldens`.
2. Look at the images, or at the gallery artifact from the same run, and confirm
   the new renderings are correct.
3. Replace the goldens and commit (they're ordinary binary files):

```bash
rm -rf harness/goldens/{html,svg,typst,latex,rtf,docx,xlsx,pptx}
unzip proposed-goldens.zip -d harness/goldens
git add harness/goldens && git commit -m "Bless visual goldens"
```

(If a format is ever ungated again, the determinism probe puts its images in the
artifact too: copy only the gated formats.)

Copy only the formats or images you meant to change when updating a subset.

### Seeding goldens locally

Goldens must be reproducible, so generate them **inside the pinned Docker image**,
not on an arbitrary machine:

```bash
docker build -f harness/Dockerfile -t gridwell-harness:pinned-2026-07 .
docker run --rm -v "$PWD:/w" -w /w gridwell-harness:pinned-2026-07 \
    cargo xtask gallery --accept
git add harness/goldens && git commit -m "Seed harness goldens"
```

Instead of building locally you can pull the published image. Trigger the
**Harness image** workflow (Actions → Harness image → *Run workflow*) from any
branch — it accepts an optional tag — then:

```bash
docker pull ghcr.io/<owner>/gridwell-harness:pinned-2026-07
# ...and use it in the `docker run` above.
```

The GHCR package is private by default, so either `docker login ghcr.io` with a
PAT (scope `read:packages`) first, or set the package visibility to public in
its GHCR settings.

## CI

- **`ci.yml`** is the main gate:
  - `fmt` and `clippy --all-targets` (workspace and the R glue crate).
  - `test` runs `cargo test` on Linux/macOS/Windows. On failure it uploads pending
    `.snap.new` files with a review hint. Tests that need external tools are made
    mandatory where the tools exist: `GRIDWELL_REQUIRE_C_TOOLCHAIN` (C/C++/ASan smoke
    test on Linux/macOS) and `GRIDWELL_REQUIRE_TYPST` (Linux; Typst 0.12.0, the same
    as the harness image, plus Poppler).
  - `msrv` runs `cargo check` on Rust 1.85, the `rust-version` floor.
  - `python-wheel` builds one abi3 wheel. `python-test` installs it on Python
    3.10–3.14, both bare (`core`, which must lack pandas) and with `[gt]`, plus
    once on 3.10 with the oldest Great Tables the `gt` extra allows (`gt-floor`,
    the floor read from the wheel's metadata), and runs pytest outside the checkout
    so the installed wheel is what's tested.
    `GRIDWELL_REQUIRE_MYPY` makes the type-stub checks (stubtest, mypy on usage)
    mandatory.
  - `r` runs `R CMD INSTALL` of `r-package` plus the testthat suite.
  - `r-check` checks the R package as CRAN and r-universe get it. `cargo xtask
    r-source` writes a self-contained source package to a scratch directory (it
    defaults to `target/r-source/gridwell`). It holds the workspace crates in
    `src/rust/crates`, the crates.io crates vendored into `src/rust/vendor.tar.xz`,
    `inst/AUTHORS` for them, and the test fixtures. `R CMD build` and `R CMD check
    --as-cran` then run on it, with `NOT_CRAN` unset and Rust 1.85. The job fails
    on an error, a warning or any NOTE but the installed size one (CRAN asks
    about each), or if the package wasn't built offline from the vendored crates. It uploads the tarball.
  - `fuzz` runs a 60 s smoke per cargo-fuzz target, seeded from the fixtures and
    the example corpus, and uploads any crash.
- **`wheels.yml`** builds the Python wheels: Linux x86_64 and aarch64
  (manylinux2014), macOS universal2 and Windows x86_64, one abi3 wheel each, plus
  the sdist. It tests each wheel on its platform with Python 3.10 (bare) and 3.14
  (`[gt]`). The universal2 wheel is tested on both an arm64 and an Intel Mac, and
  the sdist is installed from source and tested. A `check` job then runs `twine
  check --strict` on the files (the metadata and README as PyPI renders them) and
  counts them: four wheels and one sdist. It publishes nothing; the files are the
  run's artifacts. The two release workflows below call it, and pull requests run
  it when they change it, the release workflows, `pyproject.toml` or the PyPI
  README (`python/README.md`).
- **`dry-run-python.yml`** (by hand only) is a Python release without the
  publishing: `wheels.yml`, plus a check that the version isn't on PyPI yet.
- **`release-python.yml`** publishes to PyPI when a GitHub Release is published on
  a `py-v*` tag. It checks the tag is `py-v` and the version, which Cargo.toml, `pyproject.toml` and
  `python/gridwell/__init__.py` must agree on (`.github/scripts/release_version.py`,
  tested by `tests/test_release_version.py`), runs `wheels.yml`, and uploads its
  files with the API token in the repository secret `PYPI_API_TOKEN`. To release:

  1. Bump the version in the three files, if it isn't bumped yet, and let CI pass.
  2. Run the dry run (Actions → Dry run (Python release) → Run workflow).
  3. Draft a new Release on GitHub (*Releases → Draft a new release*): a new tag
     `py-v0.1.0` on `main`, the title (`gridwell 0.1.0 (Python)`) and the release
     notes. Publishing it creates the tag and runs the workflow. If the version
     check fails, nothing is uploaded: delete the Release and the tag, fix, and
     publish again.

  **One-time setup:** add `PYPI_API_TOKEN` under *Settings → Secrets and variables
  → Actions*. A token scoped to one project can only be made once the project is
  on PyPI, so the first release needs an account-wide token; replace it with a
  `gridwell`-only one afterwards.
- **`r-universe.yml`** (by hand only) commits the same source package `r-check`
  checks to the `r-universe` branch, for r-universe to build from (the package in
  `r-package/` can't be built on its own). The registry entry, in the
  `packages.json` of the `<owner>.r-universe.dev` repository, is:

  ```json
  {"package": "gridwell", "url": "https://github.com/rich-iannone/gridwell", "branch": "r-universe"}
  ```
- **`harness-image.yml`** builds + pushes the pinned image to GHCR when the
  Dockerfile changes, so contributors can `docker pull` it for local
  golden-seeding instead of building it themselves.
- **`visual.yml`** has three jobs:
  - `gallery` builds the pinned image from `harness/Dockerfile` (buildx layer
    cache) and runs `cargo xtask gallery --check` inside it via `docker run`.
    Building the image in-workflow means no GHCR image or registry auth is
    needed and the exact Dockerfile under review is what runs. Writes a
    per-format summary and uploads the gallery artifact (PR review = download +
    open `index.html`) plus the `proposed-goldens` artifact used for blessing.
    Fails on any gated regression, missing or stale golden, or unrendered gated
    cell. A report-only step then runs `cargo xtask determinism` on the
    ungated formats (summary in the run page).
  - `docs` renders the Quarto docs site (`quarto render docs`).
  - `deploy` (pushes to `main` only) assembles a **combined GitHub Pages site** —
    the docs at the root and the render gallery under `/gallery/` — and publishes
    it. PRs keep the per-run artifacts instead of deploying.

  **One-time setup:** in the repo, set *Settings → Pages → Build and deployment →
  Source = GitHub Actions*. The published URL is
  `https://<owner>.github.io/gridwell/` (gallery at `…/gridwell/gallery/`). The
  docs navbar "Gallery" link is `/gallery/`: Quarto resolves a leading `/`
  against the project, not the domain, so it works under any base path.

## Testing multiple renderer versions (deferred)

The Dockerfile pins the toolchain set. To test another renderer version, add a
build argument (or a second Dockerfile) selecting the version and fan the
`gallery` job out over a `strategy.matrix` that passes it as a `build-args` to
the image build — no other changes required.
