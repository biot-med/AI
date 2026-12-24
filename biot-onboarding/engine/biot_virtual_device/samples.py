"""Small artificial files for first data. Each one is a valid file of its type (OB-27)."""

import json
import struct
import zlib
from dataclasses import dataclass

DEFAULT = "png"


@dataclass(frozen=True)
class File:
    """A file that is uploaded before the record that points to it."""

    name: str
    mime: str
    content: bytes


def _png(side=64):
    """A grey ramp. No picture of anything."""

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    rows = b"".join(b"\0" + bytes((x + y) * 2 for x in range(side)) for y in range(side))
    header = struct.pack(">IIBBBBB", side, side, 8, 0, 0, 0, 0)
    parts = [chunk(b"IHDR", header), chunk(b"IDAT", zlib.compress(rows)), chunk(b"IEND", b"")]
    return b"\x89PNG\r\n\x1a\n" + b"".join(parts)


def _pdf():
    text = b"BT /F1 18 Tf 40 100 Td (Synthetic file) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 240 200] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    result, places = b"%PDF-1.4\n", []
    for number, content in enumerate(objects, 1):
        places.append(len(result))
        result += b"%d 0 obj\n%s\nendobj\n" % (number, content)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    size, start = len(objects) + 1, len(result)
    result += b"xref\n0 %d\n0000000000 65535 f \n%s" % (size, table)
    return result + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (size, start)


MAKERS = {
    "png": ("image/png", _png),
    "pdf": ("application/pdf", _pdf),
    "csv": ("text/csv", lambda: b"second,value\n0,1.0\n1,1.1\n2,0.9\n"),
    "txt": ("text/plain", lambda: b"Synthetic file\n"),
    "json": ("application/json", lambda: json.dumps({"synthetic": True}).encode()),
}


def extension(attribute):
    """The type of file to make for this attribute, or None when it needs a real one."""
    allowed = attribute.get("extensions") or ["*"]
    makes = ["png"] if attribute["type"] == "image" else list(MAKERS)
    if "*" in allowed:
        return DEFAULT
    return next((item for item in allowed if item in makes), None)


def make(attribute, name):
    kind = extension(attribute)
    mime, content = MAKERS[kind]
    return File(f"{name.replace(' ', '-')}.{kind}", mime, content())
