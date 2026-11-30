"""Minimal SVG sanitizer for logos that come from outside (downloads or staff uploads).

Removes scripts, foreignObject, event-handler attributes and non-local links so
an SVG cannot run code if someone opens the file directly.
"""

import re
import xml.etree.ElementTree as ET

SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "{http://www.w3.org/1999/xlink}href"
FORBIDDEN_TAGS = {"script", "foreignObject", "iframe", "embed", "object", "audio", "video", "animate", "set"}


class UnsafeSVG(ValueError):
    pass


def sanitize_svg(data: bytes) -> bytes:
    if re.search(rb"<!ENTITY", data, re.I):
        raise UnsafeSVG("ENTITY declarations are not allowed")
    data = re.sub(rb"<!DOCTYPE[^>\[]*>", b"", data, flags=re.I)  # plain DOCTYPE (e.g. Illustrator export)
    if re.search(rb"<!DOCTYPE", data, re.I):
        raise UnsafeSVG("DOCTYPE with internal subset is not allowed")
    ET.register_namespace("", SVG_NS)
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise UnsafeSVG(str(exc)) from exc
    if not root.tag.endswith("svg"):
        raise UnsafeSVG("not an SVG document")

    def clean(el):
        for child in list(el):
            local = child.tag.split("}")[-1]
            if local in FORBIDDEN_TAGS:
                el.remove(child)
                continue
            clean(child)
        for attr in list(el.attrib):
            name = attr.split("}")[-1].lower()
            value = el.attrib[attr].strip().lower()
            if name.startswith("on"):
                del el.attrib[attr]
            elif (attr == XLINK or name == "href") and not value.startswith("#"):
                del el.attrib[attr]
            elif "javascript:" in value or "url(http" in value:
                del el.attrib[attr]

    clean(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=False)
