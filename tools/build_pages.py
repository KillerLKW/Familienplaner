"""Build the browser-local GitHub Pages site without household data."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
output = root / "docs"
output.mkdir(exist_ok=True)
for name in ("app.js", "storage.js", "planning.js", "shopping.js", "style.css", "favicon.svg",
             "favicon.ico", "apple-touch-icon.png", "icon-192.png", "icon-512.png", "manifest.webmanifest"):
    shutil.copyfile(root / "web" / name, output / name)
html = (root / "web" / "index.html").read_text(encoding="utf-8")
html = html.replace('<html lang="de">', '<html lang="de" data-storage="local">', 1)
(output / "index.html").write_text(html, encoding="utf-8")
(output / ".nojekyll").touch()
print("GitHub Pages: docs/ (browser-local storage)")
