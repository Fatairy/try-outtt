"""SYNTHETIC test PDFs, not dataset content. Nothing here comes from the original dataset.

`build_pdf` writes a minimal PDF 1.4 by hand (no PDF writer dependency): catalog, page tree, one
Helvetica Type1 font with WinAnsiEncoding (so umlauts, "²", "³" and "°" survive) and one
uncompressed content stream per page with one text line per list entry. The cross-reference
table carries exact byte offsets, so pdfminer reads the file without any repair.
"""

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
FIRST_BASELINE = 800
LEADING = 14
MAX_LINES_PER_PAGE = (FIRST_BASELINE - 40) // LEADING


def _escape(text: str) -> bytes:
    raw = text.encode("cp1252")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _text_stream(lines: list[str]) -> bytes:
    if len(lines) > MAX_LINES_PER_PAGE:
        raise ValueError(f"a synthetic page holds at most {MAX_LINES_PER_PAGE} lines")
    parts = [b"BT /F1 10 Tf 50 %d Td %d TL" % (FIRST_BASELINE, LEADING)]
    parts += [b"(" + _escape(line) + b") Tj T*" for line in lines]
    parts.append(b"ET")
    return b"\n".join(parts)


_GRAPHICS_ONLY_STREAM = b"10 10 100 100 re f"


def _assemble(streams: list[bytes]) -> bytes:
    """Catalog, page tree, font and one page object plus content stream per entry."""
    page_ids = [4 + 2 * index for index in range(len(streams))]
    bodies: list[bytes] = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [%s] /Count %d >>"
        % (b" ".join(b"%d 0 R" % page_id for page_id in page_ids), len(streams)),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    for page_id, stream in zip(page_ids, streams, strict=True):
        bodies.append(
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
            b"/Resources << /Font << /F1 3 0 R >> >> /Contents %d 0 R >>"
            % (PAGE_WIDTH, PAGE_HEIGHT, page_id + 1)
        )
        bodies.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))

    output = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(bodies, start=1):
        offsets.append(len(output))
        output += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref_at = len(output)
    output += b"xref\n0 %d\n0000000000 65535 f \n" % (len(bodies) + 1)
    for offset in offsets:
        output += b"%010d 00000 n \n" % offset
    output += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(bodies) + 1,
        xref_at,
    )
    return bytes(output)


def build_pdf(pages: list[list[str]]) -> bytes:
    """A PDF whose page `n` shows the lines `pages[n]`, one per line, top to bottom."""
    return _assemble([_text_stream(lines) for lines in pages])


def build_textless_pdf(pages: int = 2) -> bytes:
    """Pages that only draw a rectangle: a stand-in for a scan without a text layer."""
    return _assemble([_GRAPHICS_ONLY_STREAM] * pages)


def build_partly_textless_pdf(text_pages: list[list[str]], empty_page_index: int) -> bytes:
    """`text_pages` with one page without any text inserted at `empty_page_index`."""
    streams = [_text_stream(lines) for lines in text_pages]
    streams.insert(empty_page_index, _GRAPHICS_ONLY_STREAM)
    return _assemble(streams)


def build_corrupt_pdf() -> bytes:
    """Starts like a PDF but has no objects and no cross-reference table."""
    return b"%PDF-1.4\n" + bytes(range(1, 200)) * 3
