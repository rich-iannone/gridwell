"""Generate fonts/: the Roboto faces the PNG writer draws text with.

The SVG writer lays text out at Roboto's widths (`gridwell-writer-svg/src/metrics.rs`), so
the PNG writer draws with the same Roboto, bundled so that a PNG looks the same on every
machine: the four static instances the metrics are taken at (wght 400 and 700, upright and
italic, wdth 100), subset to the code points the metrics cover (`font_metrics.RANGES`, with
what the fonts' layout features reach from them) and without hinting, which the rasterizer
doesn't use. Any other character is drawn with a system font that has it.

The combining marks Roboto has are kept too (`MARKS`): with them, Roboto places marks on
its letters and on each other (its `mark` and `mkmk` features), as a browser does. A mark
drawn with another font is placed for that font's letters. The metrics needn't cover them:
a mark has no advance, as the SVG writer estimates.

Source: https://github.com/google/fonts, `ofl/roboto` (`Roboto[wdth,wght].ttf`,
`Roboto-Italic[wdth,wght].ttf`, `OFL.txt`), under the SIL Open Font License 1.1, which lets
the fonts be subset and bundled under their own name (Roboto has no Reserved Font Name).

    uv run --no-project --with fonttools python tools/fonts.py <dir with the Roboto TTFs>
"""

import shutil
import sys
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

TOOLS = Path(__file__).parent
sys.path.insert(0, str(TOOLS.parent.parent / "gridwell-writer-svg" / "tools"))

from font_metrics import RANGES  # noqa: E402

FACES = [
    ("Roboto-Regular.ttf", "Roboto[wdth,wght].ttf", 400),
    ("Roboto-Bold.ttf", "Roboto[wdth,wght].ttf", 700),
    ("Roboto-Italic.ttf", "Roboto-Italic[wdth,wght].ttf", 400),
    ("Roboto-BoldItalic.ttf", "Roboto-Italic[wdth,wght].ttf", 700),
]

# Combining Diacritical Marks (Roboto has six of them)
MARKS = (0x0300, 0x036F)


def main() -> None:
    source = Path(sys.argv[1])
    out = TOOLS.parent / "fonts"
    unicodes = [cp for lo, hi in [*RANGES, MARKS] for cp in range(lo, hi + 1)]
    for name, variable, weight in FACES:
        font = instantiateVariableFont(
            TTFont(source / variable), {"wght": weight, "wdth": 100}, updateFontNames=True
        )
        options = subset.Options()
        options.layout_features = ["*"]
        options.name_IDs = ["*"]
        options.name_languages = ["*"]
        options.notdef_outline = True
        options.hinting = False
        subsetter = subset.Subsetter(options)
        subsetter.populate(unicodes=unicodes)
        subsetter.subset(font)
        font.save(out / name)
        print(name, font["name"].getDebugName(5), (out / name).stat().st_size, "bytes")
    shutil.copy(source / "OFL.txt", out / "OFL.txt")


if __name__ == "__main__":
    main()
