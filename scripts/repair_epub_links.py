#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import os

XHTML = "http://www.w3.org/1999/xhtml"
EPUB = "http://www.idpf.org/2007/ops"
ET.register_namespace("", XHTML)
ET.register_namespace("epub", EPUB)

BOOKS = [
    (Path("build/Biology-2e.epub"), "https://openstax.org/details/books/biology-2e"),
    (Path("build/Concepts-of-Biology.epub"), "https://openstax.org/details/books/concepts-biology"),
]

for epub_path, source_url in BOOKS:
    temporary = epub_path.with_suffix(".repaired.epub")
    repaired = 0
    with ZipFile(epub_path, "r") as source, ZipFile(temporary, "w") as target:
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.endswith((".xhtml", ".html")):
                root = ET.fromstring(data)
                for anchor in root.iter(f"{{{XHTML}}}a"):
                    href = anchor.attrib.get("href", "")
                    # Pandoc wraps some generated SVG images in a link. Use the
                    # exact same resource path as the child image.
                    image = next((child for child in anchor.iter(f"{{{XHTML}}}img")
                                  if child.attrib.get("alt") == "Mathematical expression"), None)
                    if image is not None and href.endswith(".svg"):
                        anchor.set("href", image.attrib["src"])
                        repaired += 1
                    # OpenStax converter may leave a link to its intermediate
                    # Markdown source. Point that title/source link to OpenStax.
                    elif href.lower().endswith(".md"):
                        anchor.set("href", source_url)
                        repaired += 1
                data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
            target.writestr(info, data)

    os.replace(temporary, epub_path)
    print(f"{epub_path}: repaired {repaired} links")
