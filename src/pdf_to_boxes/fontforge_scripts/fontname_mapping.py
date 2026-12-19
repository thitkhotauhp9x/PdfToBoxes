import argparse
import json
from pathlib import Path

import fontforge


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-d", "--dir", default=".", help="Font dir")
    parser.add_argument("-o", "--output", default="output.json", help="Output file")

    args = parser.parse_args()
    font_dir = Path(args.dir)
    output = {}
    font_paths = sorted(
        [*font_dir.glob("*.ttf"), *font_dir.glob("*.otf")], key=lambda path: path.name
    )
    for path in font_paths:
        font = fontforge.open(path.as_posix())
        output[path.as_posix()] = font.familyname

    Path(args.output).write_text(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()
