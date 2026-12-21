#!/usr/bin/env python3
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZIP_STORED
from xml.etree import ElementTree as ET
import re
import posixpath

BOOKS = [
    {
        "path": Path("build/Biology-2e.epub"),
        "title": "Biology 2e",
        "min_images": 1000,
        "min_math": 80,
        "min_headings": 100,
        "min_toc_links": 100,
    },
    {
        "path": Path("build/Concepts-of-Biology.epub"),
        "title": "Concepts of Biology",
        "min_images": 400,
        "min_math": 10,
        "min_headings": 40,
        "min_toc_links": 40,
    },
]

NS = {
    "container": "urn:oasis:names:tc:opendocument:xmlns:container",
    "opf": "http://www.idpf.org/2007/opf",
    "dc": "http://purl.org/dc/elements/1.1/",
    "xhtml": "http://www.w3.org/1999/xhtml",
    "epub": "http://www.idpf.org/2007/ops",
}

def fail(message):
    raise SystemExit(message)

for book in BOOKS:
    path = book["path"]
    if not path.is_file() or path.stat().st_size < 100_000:
        fail(f"{path}: missing or unexpectedly small")

    with ZipFile(path) as z:
        names = z.namelist()
        if not names or names[0] != "mimetype":
            fail(f"{path}: EPUB mimetype is not the first ZIP member")
        info = z.getinfo("mimetype")
        if info.compress_type != ZIP_STORED or z.read("mimetype") != b"application/epub+zip":
            fail(f"{path}: invalid EPUB mimetype entry")
        bad = z.testzip()
        if bad:
            fail(f"{path}: corrupt ZIP member {bad}")

        container = ET.fromstring(z.read("META-INF/container.xml"))
        rootfile = container.find(".//container:rootfile", NS)
        if rootfile is None:
            fail(f"{path}: container has no OPF rootfile")
        opf_path = rootfile.attrib["full-path"]
        opf = ET.fromstring(z.read(opf_path))
        base = posixpath.dirname(opf_path)

        def zip_path(href):
            return posixpath.normpath(posixpath.join(base, href.split("#", 1)[0].split("?", 1)[0]))

        items = {}
        for item in opf.findall(".//opf:manifest/opf:item", NS):
            item_id = item.attrib["id"]
            href = item.attrib["href"]
            resolved = zip_path(href)
            if resolved not in names:
                fail(f"{path}: manifest resource missing: {resolved}")
            items[item_id] = (item, resolved)

        title = opf.findtext(".//dc:title", default="", namespaces=NS)
        language = opf.findtext(".//dc:language", default="", namespaces=NS)
        if title != book["title"]:
            fail(f"{path}: wrong title metadata: {title!r}")
        if not language:
            fail(f"{path}: language metadata missing")
        if "ap courses" in title.lower():
            fail(f"{path}: AP Courses edition was included by mistake")

        spine = opf.findall(".//opf:spine/opf:itemref", NS)
        if not spine or any(ref.attrib.get("idref") not in items for ref in spine):
            fail(f"{path}: invalid or empty reading order")

        nav_items = [pair for pair in items.values() if "nav" in pair[0].attrib.get("properties", "").split()]
        if len(nav_items) != 1:
            fail(f"{path}: expected exactly one EPUB3 navigation document")
        nav_path = nav_items[0][1]
        nav_root = ET.fromstring(z.read(nav_path))
        toc_nav = nav_root.find(".//xhtml:nav[@epub:type='toc']", NS)
        if toc_nav is None:
            fail(f"{path}: table of contents nav missing")
        toc_links = toc_nav.findall(".//xhtml:a", NS)

        xhtml_paths = [resolved for item, resolved in items.values()
                       if item.attrib.get("media-type") == "application/xhtml+xml"
                       and resolved != nav_path]
        if not xhtml_paths:
            fail(f"{path}: no reading-content XHTML documents")

        all_ids = {}
        xhtml_roots = {}
        all_text = []
        heading_count = 0
        formula_image_count = 0
        raw_formula_image_count = 0
        image_refs = 0
        for xhtml_path in xhtml_paths + [nav_path]:
            raw_xhtml = z.read(xhtml_path)
            try:
                root = ET.fromstring(raw_xhtml)
            except ET.ParseError as error:
                line_number, column = error.position
                lines = raw_xhtml.decode("utf-8", errors="replace").splitlines()
                context = lines[line_number - 1] if 0 < line_number <= len(lines) else ""
                print(f"Malformed XHTML in {xhtml_path} at line {line_number}, column {column}:")
                print(context[max(0, column - 240):column + 240])
                raise
            ids = {node.attrib["id"] for node in root.iter() if "id" in node.attrib}
            all_ids[xhtml_path] = ids
            xhtml_roots[xhtml_path] = root
            all_text.append(" ".join(root.itertext()))
            heading_count += sum(1 for node in root.iter()
                                 if node.tag in {f"{{{NS['xhtml']}}}h1", f"{{{NS['xhtml']}}}h2",
                                                 f"{{{NS['xhtml']}}}h3", f"{{{NS['xhtml']}}}h4"})
            for node in root.iter():
                if node.tag == f"{{{NS['xhtml']}}}img":
                    src = node.attrib.get("src", "")
                    if src and not src.startswith(("http:", "https:", "data:")):
                        image_refs += 1
                        if node.attrib.get("alt") == "Mathematical expression":
                            formula_image_count += 1
                        target = posixpath.normpath(posixpath.join(posixpath.dirname(xhtml_path), src))
                        if target not in names:
                            fail(f"{path}: missing image referenced by XHTML: {target}")
                if node.tag == f"{{{NS['xhtml']}}}span" and "math" in node.attrib.get("class", "").split():
                    raw_formula_image_count += 1

        if len([1 for item, _ in items.values() if item.attrib.get("media-type", "").startswith("image/")]) < book["min_images"]:
            fail(f"{path}: too few image assets in EPUB manifest")
        if formula_image_count < book["min_math"]:
            fail(f"{path}: too few rendered equation images ({formula_image_count})")
        if raw_formula_image_count:
            fail(f"{path}: {raw_formula_image_count} formulas remain as Pandoc raw-TeX math spans")
        if heading_count < book["min_headings"]:
            fail(f"{path}: too few chapter/section headings ({heading_count})")
        if len(toc_links) < book["min_toc_links"]:
            fail(f"{path}: table of contents unexpectedly short ({len(toc_links)} links)")

        # Every local content hyperlink and fragment must resolve inside the EPUB.
        internal_link_count = 0
        broken_links = []
        for source_path, root in xhtml_roots.items():
            for link in root.iter(f"{{{NS['xhtml']}}}a"):
                href = link.attrib.get("href", "")
                if not href or href.startswith(("http:", "https:", "mailto:", "tel:", "data:")):
                    continue
                internal_link_count += 1
                target, _, fragment = href.partition("#")
                target_path = posixpath.normpath(posixpath.join(posixpath.dirname(source_path), target)) if target else source_path
                if target_path not in names:
                    broken_links.append(f"{source_path}: {href} | text={''.join(link.itertext())[:120]}")
                elif fragment and target_path in all_ids and fragment not in all_ids[target_path]:
                    broken_links.append(f"{source_path}: {href} (missing fragment) | text={''.join(link.itertext())[:120]}")
        if broken_links:
            fail(f"{path}: {len(broken_links)} broken internal hyperlinks; first: {broken_links[:8]}")

        # Every local TOC target and fragment must resolve inside the EPUB.
        nav_dir = posixpath.dirname(nav_path)
        for link in toc_links:
            href = link.attrib.get("href", "")
            if not href or href.startswith(("http:", "https:", "mailto:")):
                continue
            target, _, fragment = href.partition("#")
            target_path = posixpath.normpath(posixpath.join(nav_dir, target)) if target else nav_path
            if target_path not in names:
                fail(f"{path}: broken TOC target {href}")
            if fragment and target_path in all_ids and fragment not in all_ids[target_path]:
                fail(f"{path}: broken TOC fragment {href}")

        full_text = " ".join(all_text).lower()
        if "cc by-nc-sa 4.0" not in full_text or "creativecommons.org/licenses/by-nc-sa/4.0" not in full_text:
            fail(f"{path}: attribution/license notice missing")

        print(
            f"{path}: PASS | {path.stat().st_size:,} bytes | "
            f"{len(xhtml_paths)} content XHTML | {heading_count} headings | "
            f"{len(toc_links)} TOC links | {internal_link_count} internal links checked | "
            f"{sum(1 for item, _ in items.values() if item.attrib.get('media-type', '').startswith('image/'))} images | "
            f"{formula_image_count} vector equation images | no raw-TeX math spans | all manifest resources and image links present"
        )
