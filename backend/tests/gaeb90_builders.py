"""Code-built SYNTHETIC GAEB 90 files for tests. Nothing here comes from the original dataset.

A record is a 74-character string (kind in columns 1-2, 72 characters of payload); `assemble`
appends the running 6-digit record number (SATZNR), so that every line has 80 characters and
the numbers equal the physical line numbers, joins the lines with CRLF and encodes them.

Field offsets are those verified against the supplied D83/D84/D86 files and the record table
of "Das Freie GAEB Buch" V3.9.1 (line indices, 0-based): header phase [10:12], OZ mask [62:71],
edition [71:73]; groups 11/31/32 and items 21/23 carry the raw OZ in [2:11]; 21 has POSART1
[11], POSART2 [12], a third flag [13], quantity [23:34] (3 decimals) and unit [34:38]; 23 has
EP sign [11], cents [12:22], tenth-cent [22], GP sign [23], GP cents [24:36] and quantity
[37:48]; 25 text [2:72]; 26 prefix [2:5] and text [5:60]; 32 sign [11] and cents [12:24];
99 total cents [2:14] and item count [69:74].
"""

from decimal import ROUND_HALF_UP, Decimal

RECORD_LENGTH = 80
PAYLOAD_LENGTH = 72
DEFAULT_MASK = "1122PPPPI"


def record(kind: str, payload: str = "") -> str:
    """`kind` plus the payload padded or cut to 72 characters (74 characters in total)."""
    if len(kind) != 2:
        raise ValueError("record kind must have two characters")
    return kind + payload[:PAYLOAD_LENGTH].ljust(PAYLOAD_LENGTH)


def _placed(kind: str, *fields: tuple[int, str]) -> str:
    """Record with each text placed at its line index (columns of the 80-character line)."""
    chars = list(record(kind))
    for start, text in fields:
        if start + len(text) > len(chars):
            raise ValueError("field does not fit into the record")
        chars[start : start + len(text)] = text
    return "".join(chars)


def assemble(records: list[str], *, encoding: str = "cp850", final_newline: bool = True) -> bytes:
    """Number the records, join them with CRLF and encode the file."""
    lines = []
    for number, text in enumerate(records, start=1):
        if len(text) != len(record(text[:2])):
            raise ValueError("records must be 74 characters long")
        lines.append(f"{text}{number:06d}")
    body = "\r\n".join(lines)
    return (body + ("\r\n" if final_newline else "")).encode(encoding)


def raw_oz(
    title: int | None = None,
    sub: int | None = None,
    position: int | None = None,
    index: str = "",
) -> str:
    """Raw 9-character OZ for the mask 1122PPPPI: raw_oz(1, 1, 1) is '01010001 '."""
    first = f"{title:02d}" if title is not None else "  "
    second = f"{sub:02d}" if sub is not None else "  "
    third = f"{position:04d}" if position is not None else "    "
    return f"{first}{second}{third}{index or ' '}"


def _cents(value: Decimal) -> int:
    return int((abs(value) * 100).to_integral_value(rounding=ROUND_HALF_UP))


# ------------------------------------------------------------------ header block


def header(phase: str = "86", mask: str = DEFAULT_MASK, edition: str = "90") -> str:
    return _placed("00", (10, phase), (12, "L"), (62, mask), (71, edition))


def project_name(text: str = "SYNTHETISCH Testprojekt") -> str:
    return _placed("01", (2, text))


def currency(code: str = "EUR", name: str = "Euro") -> str:
    return _placed("08", (2, code[:6]), (8, name))


def contract_begin() -> str:
    return record("T0")


def contract_text(text: str) -> str:
    return _placed("T1", (2, text))


def contract_end() -> str:
    return record("T9")


# ------------------------------------------------------------------ hierarchy


def lot_begin(number: str = "01", name: str = "Los") -> str:
    return _placed("10", (2, number[:2]), (4, name))


def lot_end() -> str:
    return record("33")


def group_begin(oz_raw: str, name: str = "", flag: str = "N") -> str:
    return _placed("11", (2, oz_raw), (11, flag), (16, name))


def group_label(text: str) -> str:
    return _placed("12", (2, text))


def group_end(oz_raw: str) -> str:
    return _placed("31", (2, oz_raw))


def group_sum(oz_raw: str, total: Decimal | None) -> str:
    sign = "-" if total is not None and total < 0 else " "
    cents = f"{_cents(total):012d}" if total is not None else " " * 12
    return _placed("32", (2, oz_raw), (11, sign), (12, cents))


# ------------------------------------------------------------------ items and texts


def note_begin() -> str:
    return record("20")


def short_text(text: str) -> str:
    return _placed("25", (2, text))


def long_text(text: str, prefix: str = "   ") -> str:
    return _placed("26", (2, prefix), (5, text))


def sub_description(text: str = "") -> str:
    return _placed("24", (2, text))


def text_complement() -> str:
    return record("28")


def item(
    oz_raw: str,
    quantity: Decimal | str | None = "1.000",
    unit: str = "m",
    posart1: str = "N",
    posart2: str = "N",
    flag3: str = "N",
    quantity_raw: str | None = None,
) -> str:
    """Record 21. `quantity_raw` overrides the 11-character field (for damaged values)."""
    if quantity_raw is None:
        if quantity is None:
            quantity_raw = " " * 11
        else:
            milli = int((abs(Decimal(quantity)) * 1000).to_integral_value(rounding=ROUND_HALF_UP))
            quantity_raw = f"{milli:011d}"
    return _placed(
        "21", (2, oz_raw), (11, posart1), (12, posart2), (13, flag3), (23, quantity_raw), (34, unit)
    )


def price(
    oz_raw: str,
    unit_price: Decimal | str | None,
    total_price: Decimal | str | None,
    quantity: Decimal | str | None = None,
    *,
    ep_raw: str | None = None,
    gp_raw: str | None = None,
) -> str:
    """Record 23. EP keeps a tenth-cent digit; `ep_raw`/`gp_raw` override the cent fields."""
    fields: list[tuple[int, str]] = [(2, oz_raw)]
    if unit_price is not None:
        ep = Decimal(unit_price)
        tenth_cents = int((abs(ep) * 1000).to_integral_value(rounding=ROUND_HALF_UP))
        cents, tenth = divmod(tenth_cents, 10)
        if ep < 0:
            fields.append((11, "-"))
        fields.append((12, f"{cents:010d}"))
        if tenth:
            fields.append((22, str(tenth)))
    if ep_raw is not None:
        fields.append((12, ep_raw))
    if total_price is not None:
        gp = Decimal(total_price)
        if gp < 0:
            fields.append((23, "-"))
        fields.append((24, f"{_cents(gp):012d}"))
    if gp_raw is not None:
        fields.append((24, gp_raw))
    if quantity is not None:
        milli = int((abs(Decimal(quantity)) * 1000).to_integral_value(rounding=ROUND_HALF_UP))
        fields.append((37, f"{milli:011d}"))
    return _placed("23", *fields)


# ------------------------------------------------------------------ trailer


def total_record(total: Decimal | None = None, item_count: int | None = None) -> str:
    fields: list[tuple[int, str]] = []
    if total is not None:
        fields.append((2, f"{_cents(total):012d}"))
    if item_count is not None:
        fields.append((69, f"{item_count:05d}"))
    return _placed("99", *fields)


# ------------------------------------------------------------------ complete documents

SMALL_TOTAL = Decimal("321.27")


def small_document_records(
    phase: str = "86", *, with_totals: bool = True, with_count: bool = True
) -> list[str]:
    """2 titles, 2 subtitles, 5 items, one note, one sub-description, one contract text, sums.

    Item 1 is normal, 2 is a Bedarfsposition excluded from the total (POSART2 'E'), 3 is normal
    with a tenth-cent EP and a sub-description, 4 is an alternative (POSART1 'A') and 5 is a
    Bedarfsposition included in the total (POSART2 'M'). The total is therefore 321,27.
    """
    t1, s1, t2, s2 = raw_oz(1), raw_oz(1, 1), raw_oz(2), raw_oz(2, 1)
    i1, i2, i3 = raw_oz(1, 1, 1), raw_oz(1, 1, 2), raw_oz(1, 1, 3)
    i4, i5 = raw_oz(2, 1, 1), raw_oz(2, 1, 2)
    return [
        contract_begin(),
        contract_text("Vertragstext SYNTHETISCH Zeile 1"),
        contract_text("Vertragstext SYNTHETISCH Zeile 2"),
        contract_end(),
        header(phase),
        project_name(),
        currency(),
        group_begin(t1),
        group_label("Titel Eins"),
        group_begin(s1),
        group_label("Untertitel Eins"),
        note_begin(),
        long_text("Vorbemerkung zum Untertitel Eins"),
        item(i1, "10.000", "m"),
        price(i1, "12.50", "125.00", "10.000"),
        short_text("Rohr verlegen"),
        long_text("Rohr DN 100 liefern und verlegen."),
        long_text("Einschließlich Formstücke."),
        item(i2, "1.000", "St", posart2="E"),
        price(i2, "100.00", "100.00", "1.000"),
        short_text("Bedarfsposition ohne Summe"),
        long_text("Nur nach Anordnung."),
        item(i3, "2.500", "m2"),
        price(i3, "42.507", "106.27", "2.500"),
        short_text("Fläche beschichten"),
        long_text("Beschichtung der Fläche."),
        sub_description("Teilleistung"),
        short_text("Unterleistung"),
        long_text("Beschreibung der Teilleistung."),
        group_end(s1),
        group_sum(s1, Decimal("231.27") if with_totals else None),
        group_end(t1),
        group_sum(t1, Decimal("231.27") if with_totals else None),
        group_begin(t2),
        group_label("Titel Zwei"),
        group_begin(s2),
        group_label("Untertitel Zwei"),
        item(i4, "4.000", "St", posart1="A"),
        price(i4, "10.00", "40.00", "4.000"),
        short_text("Alternativposition"),
        long_text("Alternative Ausführung der Leistung."),
        item(i5, "1.000", "psch", posart2="M"),
        price(i5, "50.00", "50.00", "1.000"),
        short_text("Bedarfsposition mit Summe"),
        long_text("Wird in die Summe eingerechnet."),
        group_end(s2),
        group_sum(s2, Decimal("90.00") if with_totals else None),
        group_end(t2),
        group_sum(t2, Decimal("90.00") if with_totals else None),
        total_record(SMALL_TOTAL if with_totals else None, 5 if with_count else None),
    ]


def small_document(phase: str = "86", *, encoding: str = "cp850") -> bytes:
    return assemble(small_document_records(phase), encoding=encoding)
