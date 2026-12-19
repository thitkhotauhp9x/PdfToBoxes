import argparse
import json
from pathlib import Path

import fontforge  # pylint: disable=import-error


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dir", default=".", help="Font dir")
    parser.add_argument("-o", "--output", default="output.json", help="Output file")
    args = parser.parse_args()

    font_dir = Path(args.dir)
    output = {}
    font_paths = sorted(
        [*font_dir.glob("*.ttf"), *font_dir.glob("*.otf")],
        key=lambda path: path.name,
    )
    for path in font_paths:
        font = fontforge.open(path.as_posix())
        try:
            aliases = (
                getattr(font, "fontname", ""),
                getattr(font, "fullname", ""),
                getattr(font, "familyname", ""),
            )
            # Preserve semantic priority; deduplicate without reordering.
            output[path.as_posix()] = list(
                dict.fromkeys(
                    name.strip()
                    for name in aliases
                    if isinstance(name, str) and name.strip()
                )
            )
        finally:
            font.close()

    Path(args.output).write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
