#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
import os
import posixpath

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
        members_by_basename = {}
        for member in source.namelist():
            members_by_basename.setdefault(Path(member).name, []).append(member)
        for info in source.infolist():
            data = source.read(info.filename)
            if info.filename.endswith((".xhtml", ".html")):
                root = ET.fromstring(data)
                formula_images = {
                    Path(image.attrib["src"]).name: image.attrib["src"]
                    for image in root.iter(f"{{{XHTML}}}img")
                    if image.attrib.get("alt") == "Mathematical expression" and image.attrib.get("src")
                }
                for anchor in root.iter(f"{{{XHTML}}}a"):
                    href = anchor.attrib.get("href", "")
                    # Pandoc's image lightbox can retain the source Markdown
                    # path instead of the packaged EPUB resource path.
                    image_src = formula_images.get(Path(href).name)
                    if href.endswith(".svg"):
                        candidates = members_by_basename.get(Path(href).name, [])
                        if len(candidates) == 1:
                            image_src = posixpath.relpath(candidates[0], posixpath.dirname(info.filename))
                        if image_src:
                            anchor.set("href", image_src)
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
