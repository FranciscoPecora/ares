"""docs/ares-finding.pdf: the finding (docs/FINDING.md) as a short printable write-up.

python -m src.writeup      needs Google Chrome for printing
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from markdown_it import MarkdownIt

from src.config import ROOT

CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
]
CSS = """
@page { size: A4; margin: 18mm 18mm 16mm; }
body { font: 10.2pt/1.5 "Helvetica Neue", Arial, sans-serif; color: #111; }
h1 { font-size: 17pt; font-weight: 600; margin: 0 0 4pt; line-height: 1.2; }
h2 { font-size: 11.5pt; margin: 14pt 0 4pt; border-bottom: 0.5pt solid #bbb; padding-bottom: 2pt; }
p, li { margin: 0 0 6pt; } ul, ol { padding-left: 16pt; margin: 0 0 6pt; }
code { font: 9pt Menlo, monospace; } a { color: #0a5; text-decoration: none; }
table { border-collapse: collapse; margin: 6pt 0; font-size: 9pt; }
td, th { border: 0.5pt solid #ccc; padding: 2pt 6pt; }
.foot { margin-top: 14pt; font-size: 8.5pt; color: #555; }
"""


def main() -> None:
    md = (ROOT / "docs/FINDING.md").read_text()
    md = md.replace("](../", "](https://github.com/FranciscoPecora/ares/blob/main/").replace(
        "](RESULTS.md", "](https://github.com/FranciscoPecora/ares/blob/main/docs/RESULTS.md"
    )
    body = MarkdownIt("commonmark").enable("table").render(md)
    html = (
        f"<!doctype html><meta charset=utf-8><style>{CSS}</style>{body}"
        '<p class="foot">Site: https://franciscopecora.github.io/ares/ · Code and data '
        "pipeline: https://github.com/FranciscoPecora/ares · Every number is generated from "
        "eval/ into docs/RESULTS.md.</p>"
    )
    chrome = next((c for c in CHROME if shutil.which(c) or Path(c).exists()), None)
    if not chrome:
        raise SystemExit("Google Chrome not found")
    with tempfile.TemporaryDirectory() as d:
        src = Path(d) / "finding.html"
        src.write_text(html)
        out = ROOT / "docs/ares-finding.pdf"
        subprocess.run(
            [
                chrome,
                "--headless",
                "--disable-gpu",
                "--no-pdf-header-footer",
                f"--print-to-pdf={out}",
                src.as_uri(),
            ],
            check=True,
            capture_output=True,
        )
    print(f"-> {out}")


if __name__ == "__main__":
    main()
