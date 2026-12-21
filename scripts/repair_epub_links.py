#!/usr/bin/env python3
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
from xml.etree import ElementTree as ET
import os
import posixpath

XHTML = "http://www.w3.org/1999/xhtml"
EPUB = "http://www.idpf.org/2007/ops"
OPF = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"

BOOKS = [
    (Path("build/Biology-2e.epub"), Path("build/biology-2e/math"),
     "https://openstax.org/details/books/biology-2e"),
    (Path("build/Concepts-of-Biology.epub"), Path("build/concepts-biology/math"),
     "https://openstax.org/details/books/concepts-biology"),
]

def xml_bytes(root, default_namespace, prefixes):
    ET.register_namespace("", default_namespace)
    for prefix, uri in prefixes.items():
        ET.register_namespace(prefix, uri)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)

for epub_path, math_dir, source_url in BOOKS:
    temporary = epub_path.with_suffix(".repaired.epub")
    repaired = 0
    added_assets = {}

    with ZipFile(epub_path, "r") as source:
        names = source.namelist()
        members_by_basename = {}
        for member in names:
            members_by_basename.setdefault(Path(member).name, []).append(member)

        container = ET.fromstring(source.read("META-INF/container.xml"))
        rootfile = container.find(f".//{{{CONTAINER}}}rootfile")
        if rootfile is None:
            raise SystemExit(f"{epub_path}: missing OPF rootfile")
        opf_path = rootfile.attrib["full-path"]
        opf_dir = posixpath.dirname(opf_path)
        opf = ET.fromstring(source.read(opf_path))
        manifest = opf.find(f".//{{{OPF}}}manifest")
        if manifest is None:
            raise SystemExit(f"{epub_path}: missing OPF manifest")
        manifest_ids = {item.attrib.get("id") for item in manifest}

        changed_xhtml = {}
        for info in source.infolist():
            if not info.filename.endswith((".xhtml", ".html")):
                continue
            root = ET.fromstring(source.read(info.filename))
            for anchor in root.iter(f"{{{XHTML}}}a"):
                href = anchor.attrib.get("href", "")
                basename = Path(href).name

                if href.endswith(".svg") and basename.startswith("formula-"):
                    candidates = members_by_basename.get(basename, [])
                    if len(candidates) == 1:
                        target_path = candidates[0]
                    elif len(candidates) == 0 and (math_dir / basename).is_file():
                        target_path = posixpath.join(opf_dir, "media", "math", basename)
                        added_assets[target_path] = math_dir / basename
                        item_id = "math-extra-" + basename.removesuffix(".svg")
                        while item_id in manifest_ids:
                            item_id += "-x"
                        manifest_ids.add(item_id)
                        ET.SubElement(manifest, f"{{{OPF}}}item", {
                            "id": item_id,
                            "href": posixpath.relpath(target_path, opf_dir),
                            "media-type": "image/svg+xml",
                        })
                    else:
                        target_path = None

                    if target_path:
                        relative = posixpath.relpath(target_path, posixpath.dirname(info.filename))
                        anchor.set("href", relative)
                        # A formula inside a Markdown link can be interpreted as
                        # a text link rather than an image. Restore the equation.
                        if not any(child.tag == f"{{{XHTML}}}img" for child in anchor.iter()):
                            anchor.clear()
                            anchor.set("href", relative)
                            ET.SubElement(anchor, f"{{{XHTML}}}img", {
                                "src": relative,
                                "alt": "Mathematical expression",
                            })
                        repaired += 1

                elif href.lower().endswith(".md"):
                    anchor.set("href", source_url)
                    repaired += 1

            changed_xhtml[info.filename] = root

        opf_bytes = xml_bytes(opf, OPF, {"dc": DC, "epub": EPUB})
        xhtml_bytes = {}
        for filename, root in changed_xhtml.items():
            xhtml_bytes[filename] = xml_bytes(root, XHTML, {"epub": EPUB})

        with ZipFile(temporary, "w") as target:
            for info in source.infolist():
                if info.filename == opf_path:
                    data = opf_bytes
                elif info.filename in xhtml_bytes:
                    data = xhtml_bytes[info.filename]
                else:
                    data = source.read(info.filename)
                target.writestr(info, data)

            for archive_path, local_path in added_assets.items():
                target.write(local_path, archive_path, compress_type=ZIP_DEFLATED)

    os.replace(temporary, epub_path)
    print(f"{epub_path}: repaired {repaired} links; added {len(added_assets)} missing formula SVG assets")
