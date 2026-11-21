from decimal import Decimal

import pytest
from conftest import NUMMER_001, NUMMER_8209, PROJEKT_004, SAS_501

from app.importers import ImportError_, parse_gaeb_xml
from app.schemas import ItemType, NodeKind

NAMESPACE_200407 = "http://www.gaeb.de/GAEB_DA_XML/200407"
NAMESPACE_DA86 = "http://www.gaeb.de/GAEB_DA_XML/DA86/3.2"

# (items, nodes) counted from the supplied files.
EXPECTED_COUNTS = {
    PROJEKT_004: (50, 4),
    NUMMER_8209: (159, 28),
    NUMMER_001: (248, 32),
    SAS_501: (296, 25),
}


def minimal_xml(body: str, *, phase: str = "83", bkdn: str = "", namespace: str = "") -> bytes:
    """Tiny synthetic GAEB document for parser edge cases (not real BoQ data)."""
    xmlns = f' xmlns="{namespace}"' if namespace else ""
    return (
        "<!-- SYNTHETIC TEST FIXTURE - not real BoQ data -->\n"
        f"<GAEB{xmlns}><Award><DP>{phase}</DP><BoQ><BoQInfo>{bkdn}</BoQInfo>"
        f"<BoQBody>{body}</BoQBody></BoQ></Award></GAEB>"
    ).encode()


def item_xml(rno: str, *, qty: str | None = "1", qu: str | None = "m", extra: str = "") -> str:
    qty_xml = f"<Qty>{qty}</Qty>" if qty is not None else ""
    qu_xml = f"<QU>{qu}</QU>" if qu is not None else ""
    return (
        f'<Item ID="i{rno}" RNoPart="{rno}">{extra}{qty_xml}{qu_xml}<Description><CompleteText>'
        "<OutlineText><OutlTxt><TextOutlTxt><span>Kurz</span></TextOutlTxt></OutlTxt></OutlineText>"
        "</CompleteText></Description></Item>"
    )


def category_xml(rno: str, inner: str, label: str = "Titel") -> str:
    return (
        f'<BoQCtgy ID="c{rno}" RNoPart="{rno}"><LblTx><p><span>{label}</span></p></LblTx>'
        f"<BoQBody>{inner}</BoQBody></BoQCtgy>"
    )


def itemlist(*items: str) -> str:
    return "<Itemlist>" + "".join(items) + "</Itemlist>"


# ---------------------------------------------------------------- real files


@pytest.mark.parametrize("name", EXPECTED_COUNTS)
def test_real_file_counts_and_integrity(real_documents, name):
    document = real_documents[name]
    expected_items, expected_nodes = EXPECTED_COUNTS[name]
    log = document.import_log
    assert len(document.items) == expected_items == log.item_count
    assert len(document.nodes) == expected_nodes == log.title_count
    assert log.unreadable == []
    assert document.exchange_phase == "83"
    node_ids = {node.id for node in document.nodes}
    assert len(node_ids) == len(document.nodes)
    assert len({item.id for item in document.items}) == len(document.items)
    for node in document.nodes:
        assert node.parent_id is None or node.parent_id in node_ids
        assert node.source_id
    for item in document.items:
        assert item.node_id in node_ids
        assert item.source_id
        assert item.source_quote == item.short_text
        assert item.unit
        assert item.quantity is not None


@pytest.mark.parametrize("name", EXPECTED_COUNTS)
def test_real_files_are_unpriced_and_stay_unknown(real_documents, name):
    document = real_documents[name]
    assert document.import_log.total_status == "unpriced"
    assert document.import_log.total_amount is None
    assert all(item.unit_price is None and item.total_price is None for item in document.items)
    assert all(node.total_price is None for node in document.nodes)


def test_projekt_004_structure(real_documents):
    document = real_documents[PROJEKT_004]
    assert [node.id for node in document.nodes] == ["01", "02", "03", "04"]
    assert all(node.kind is NodeKind.TITLE and node.parent_id is None for node in document.nodes)
    first = document.items[0]
    assert first.oz == "01.0001"
    assert first.quantity == Decimal("1.000")
    assert first.unit == "psch"
    assert first.node_id == "01"
    assert first.long_text
    assert "\n" in first.long_text  # one line break per p/br in the rich text
    assert first.item_type is ItemType.NORMAL and first.in_total
    assert sum(len(node.preliminary_remarks) for node in document.nodes) == 4
    assert all(remark for node in document.nodes for remark in node.preliminary_remarks)
    assert len(document.preliminary_remarks) >= 1
    assert document.import_log.warnings == []


def test_hierarchy_levels_without_lot(real_documents):
    document = real_documents[NUMMER_001]
    assert {node.kind for node in document.nodes} == {NodeKind.TITLE, NodeKind.SUBTITLE}
    for node in document.nodes:
        expected = NodeKind.TITLE if node.parent_id is None else NodeKind.SUBTITLE
        assert node.kind is expected
    assert NodeKind.LOT not in {node.kind for node in real_documents[SAS_501].nodes}


def test_namespaces_both_used_by_real_files(real_file):
    assert b"GAEB_DA_XML/DA83/3.2" in real_file(PROJEKT_004).read_bytes()[:3000]
    assert b"GAEB_DA_XML/200407" in real_file(SAS_501).read_bytes()[:3000]


def test_sas_501_contingency_items_are_not_in_total(real_documents):
    document = real_documents[SAS_501]
    contingency = [item for item in document.items if item.item_type is ItemType.CONTINGENCY]
    assert len(contingency) == 24
    assert all(item.in_total is False for item in contingency)
    assert all(item.in_total for item in document.items if item.item_type is not ItemType.CONTINGENCY)


def test_real_remarks_are_assigned_to_titles(real_documents):
    document = real_documents[NUMMER_001]
    assert sum(len(node.preliminary_remarks) for node in document.nodes) > 0
    assert len(document.preliminary_remarks) >= 7  # seven Award/AddText blocks


# ---------------------------------------------------------- synthetic fixtures


def test_defects_fixture_structure(defects_document):
    document = defects_document
    assert len(document.items) == 12 and len(document.nodes) == 3
    assert document.exchange_phase == "83"
    by_id = {item.source_id: item for item in document.items}
    assert by_id["D2"].quantity == Decimal("0")
    assert by_id["D3"].quantity == Decimal("-1")
    assert by_id["D4"].quantity is None and by_id["D4"].quantity_text is None
    assert by_id["D5"].unit is None
    assert by_id["D6"].unit == "xyz"
    assert by_id["D12"].item_type is ItemType.ALTERNATIVE
    assert document.import_log.unreadable == []
    assert document.nodes[0].preliminary_remarks == ["Synthetische Vorbemerkung zu Titel 01."]
    assert document.preliminary_remarks[0].startswith("Synthetische Vorbemerkung\n")
    assert by_id["D1"].long_text == "Synthetischer Langtext.\nZweite Zeile Menge in Ordnung."


def test_duplicate_oz_keeps_both_items_with_distinct_ids(defects_document):
    duplicated = [item for item in defects_document.items if item.oz == "03.0010"]
    assert len(duplicated) == 2
    assert duplicated[0].id != duplicated[1].id
    assert len({item.id for item in defects_document.items}) == len(defects_document.items)


def test_priced_fixture_totals_include_only_in_total_items(priced_document):
    document = priced_document
    by_id = {item.source_id: item for item in document.items}
    assert by_id["P6"].item_type is ItemType.CONTINGENCY and by_id["P6"].in_total is True
    assert by_id["P7"].item_type is ItemType.CONTINGENCY and by_id["P7"].in_total is False
    assert by_id["P9"].in_total is False
    assert by_id["P1"].unit_price == Decimal("10.00")
    assert by_id["P1"].total_price == Decimal("20.00")
    log = document.import_log
    # 20 + 16.50 + 11 + 25 + 40 + 100 + 40; the two WithoutTotal items (50 each) are excluded.
    assert log.total_status == "priced"
    assert log.total_amount == Decimal("252.50")
    assert [node.total_price for node in document.nodes] == [
        Decimal("36.50"),
        Decimal("999.00"),
        Decimal("140.00"),
        Decimal("90.00"),
    ]


def test_namespace_independence(defects_bytes, defects_document):
    assert NAMESPACE_200407.encode() in defects_bytes
    without_namespace = defects_bytes.replace(f' xmlns="{NAMESPACE_200407}"'.encode(), b"")
    assert b"xmlns" not in without_namespace
    other = parse_gaeb_xml(without_namespace, "no-namespace.xml")
    assert [(i.oz, i.quantity, i.unit) for i in other.items] == [
        (i.oz, i.quantity, i.unit) for i in defects_document.items
    ]


def test_priced_fixture_is_marked_synthetic_and_uses_other_namespace(priced_bytes):
    assert NAMESPACE_DA86.encode() in priced_bytes
    assert priced_bytes.startswith(b"<!-- SYNTHETIC TEST FIXTURE - not real BoQ data -->")


def test_defects_fixture_is_marked_synthetic(defects_bytes):
    assert defects_bytes.startswith(b"<!-- SYNTHETIC TEST FIXTURE - not real BoQ data -->")


def test_partial_and_unpriced_status():
    unpriced = parse_gaeb_xml(
        minimal_xml(category_xml("01", itemlist(item_xml("0010")))), "a.xml"
    )
    assert unpriced.import_log.total_status == "unpriced"
    assert unpriced.import_log.total_amount is None

    priced_item = item_xml("0010", extra="<UP>2</UP><IT>2.00</IT>")
    partial = parse_gaeb_xml(
        minimal_xml(category_xml("01", itemlist(priced_item, item_xml("0020")))), "b.xml"
    )
    assert partial.import_log.total_status == "partial"
    assert partial.import_log.total_amount == Decimal("2.00")


def test_only_without_total_items_means_unpriced_total():
    only_contingency = item_xml("0010", extra="<Provis>WithoutTotal</Provis><IT>5.00</IT>")
    document = parse_gaeb_xml(
        minimal_xml(category_xml("01", itemlist(only_contingency))), "c.xml"
    )
    assert document.items[0].in_total is False
    assert document.import_log.total_status == "unpriced"
    assert document.import_log.total_amount is None


def test_lot_level_is_only_used_when_declared():
    inner = category_xml("01", category_xml("01", itemlist(item_xml("0010")), "Unter"), "Mitte")
    lot_xml = category_xml("1", inner, "Los")
    with_lot = parse_gaeb_xml(
        minimal_xml(lot_xml, bkdn="<BoQBkdn><Type>Lot</Type><Length>1</Length></BoQBkdn>"),
        "lot.xml",
    )
    assert [node.kind for node in with_lot.nodes] == [
        NodeKind.LOT,
        NodeKind.TITLE,
        NodeKind.SUBTITLE,
    ]
    assert [node.id for node in with_lot.nodes] == ["1", "1.01", "1.01.01"]
    assert [node.parent_id for node in with_lot.nodes] == [None, "1", "1.01"]
    assert with_lot.items[0].oz == "1.01.01.0010"

    without_lot = parse_gaeb_xml(minimal_xml(lot_xml), "nolot.xml")
    assert [node.kind for node in without_lot.nodes] == [
        NodeKind.TITLE,
        NodeKind.SUBTITLE,
        NodeKind.SUBTITLE,
    ]


def test_remarks_in_body_and_top_level_go_to_the_right_place():
    remark = (
        '<Remark ID="r"><Description><CompleteText><DetailTxt><Text><p><span>{}</span></p></Text>'
        "</DetailTxt></CompleteText></Description></Remark>"
    )
    inner = remark.format("Titelhinweis") + itemlist(item_xml("0010"))
    body = remark.format("Dokumenthinweis") + category_xml("01", inner)
    document = parse_gaeb_xml(minimal_xml(body), "remarks.xml")
    assert document.nodes[0].preliminary_remarks == ["Titelhinweis"]
    assert "Dokumenthinweis" in document.preliminary_remarks


def test_unreadable_numbers_are_recorded_and_import_continues():
    body = category_xml(
        "01",
        itemlist(
            item_xml("0010", qty="abc"),
            item_xml("0020", qty="NaN"),
            item_xml("0030", qty="1e999"),
            item_xml("0040", qty="1,5"),
            item_xml("0050", extra="<UP>zwei</UP>"),
            item_xml("0060", qty=None, qu=None),
        ),
    )
    document = parse_gaeb_xml(minimal_xml(body), "bad-numbers.xml")
    items = {item.oz.split(".")[-1]: item for item in document.items}
    assert len(items) == 6
    assert items["0010"].quantity is None and items["0010"].quantity_text == "abc"
    assert items["0020"].quantity is None and items["0030"].quantity is None
    assert items["0040"].quantity == Decimal("1.5")
    assert items["0050"].unit_price is None and items["0050"].unit_price_text == "zwei"
    # Missing (not unreadable) values stay unknown without an import issue.
    assert items["0060"].quantity is None and items["0060"].unit is None
    flagged = {issue.item_number.split(".")[-1] for issue in document.import_log.unreadable}
    assert flagged == {"0010", "0020", "0030", "0050"}
    assert all(issue.message for issue in document.import_log.unreadable)


def test_missing_prices_are_never_zero():
    document = parse_gaeb_xml(
        minimal_xml(category_xml("01", itemlist(item_xml("0010")))), "p.xml"
    )
    assert document.items[0].unit_price is None
    assert document.items[0].total_price is None


@pytest.mark.parametrize("phase", ["81", "83", "84", "86"])
def test_accepted_phases_have_no_warning(phase):
    body = category_xml("01", itemlist(item_xml("0010")))
    document = parse_gaeb_xml(minimal_xml(body, phase=phase), "phase.xml")
    assert document.exchange_phase == phase
    assert document.import_log.warnings == []


def test_unknown_phase_warns_but_continues():
    body = category_xml("01", itemlist(item_xml("0010")))
    document = parse_gaeb_xml(minimal_xml(body, phase="93"), "phase.xml")
    assert len(document.items) == 1
    assert len(document.import_log.warnings) == 1
    assert "93" in document.import_log.warnings[0].message


def test_entities_are_not_resolved():
    xml = (
        b'<!DOCTYPE GAEB [<!ENTITY secret "GEHEIM">]>'
        b'<GAEB><Award><DP>83</DP><BoQ><BoQInfo/><BoQBody><BoQCtgy RNoPart="01"><LblTx>'
        b"&secret;</LblTx><BoQBody/></BoQCtgy></BoQBody></BoQ></Award></GAEB>"
    )
    document = parse_gaeb_xml(xml, "entity.xml")
    assert "GEHEIM" not in document.nodes[0].name


# ------------------------------------------------------------- broken inputs


def assert_german_error(error: ImportError_) -> None:
    message = error.message_de
    assert str(error) == message
    assert len(message) > 20
    assert message.startswith("Die Datei")


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"   \n  ",
        b"Das ist keine XML-Datei.",
        b"<GAEB><Award>",
        b"<Dokument><Award><BoQ/></Award></Dokument>",
        b"<GAEB><Award><DP>83</DP></Award></GAEB>",
        b"<GAEB/>",
    ],
    ids=["empty", "whitespace", "text", "unclosed", "wrong-root", "no-boq", "no-award"],
)
def test_fatal_inputs_raise_german_import_error(data):
    with pytest.raises(ImportError_) as raised:
        parse_gaeb_xml(data, "kaputt.x83")
    assert_german_error(raised.value)


def test_truncation_before_the_first_item_is_still_fatal(real_file):
    truncated = real_file(PROJEKT_004).read_bytes()[:2000]
    with pytest.raises(ImportError_) as raised:
        parse_gaeb_xml(truncated, PROJEKT_004)
    assert_german_error(raised.value)
    assert "abgeschnitten" in raised.value.message_de


def is_damage_entry(issue) -> bool:
    return "abgeschnitten" in issue.message or "beschädigt" in issue.message


def test_truncated_real_file_imports_the_readable_part_and_reports_the_damage(real_file):
    data = real_file(PROJEKT_004).read_bytes()
    document = parse_gaeb_xml(data[: len(data) // 2], PROJEKT_004)
    assert 1 <= len(document.items) <= 49
    assert document.import_log.item_count == len(document.items)
    assert document.import_log.title_count == len(document.nodes) >= 1
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert f"({len(document.items)} Positionen)" in damage.message
    assert "erneut exportieren" in damage.message
    # PROJEKT_004 is a single-line file: there is no meaningful line to name. Without a line
    # the file is only reported as damaged: no claim of truncation and no OZ is named.
    assert damage.line is None and "Zeile" not in damage.message
    assert "abgeschnitten" not in damage.message and "OZ" not in damage.message
    assert [item.possibly_incomplete for item in document.items][-1] is True


def test_truncated_multi_line_real_file_names_the_error_line(real_file):
    data = real_file(SAS_501).read_bytes()
    document = parse_gaeb_xml(data[: len(data) // 2], SAS_501)
    assert 1 <= len(document.items) < 296
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert damage.line is not None and damage.line > 10
    assert damage.message.startswith(f"Die Datei ist ab Zeile {damage.line} beschädigt")


def damaged_synthetic(count: int = 5) -> bytes:
    """Synthetic file with `count` items on several lines (so that line numbers are meaningful)."""
    items = [item_xml(f"{number:04d}") for number in range(1, count + 1)]
    return minimal_xml(category_xml("01", itemlist(*items))).replace(b"><", b">\n<")


def test_truncation_in_the_last_item_keeps_the_truncation_wording_and_names_the_item():
    full = damaged_synthetic()
    cut = full[: full.index(b'<Item ID="i0005"') + 60]
    document = parse_gaeb_xml(cut, "abgeschnitten.x83")
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    last = document.items[-1]
    assert last.oz == "01.0005"
    assert "beschädigt oder abgeschnitten" in damage.message
    assert f"die letzte Position (OZ {last.oz}) kann unvollständig sein" in damage.message
    assert damage.message.startswith(f"Die Datei ist ab Zeile {damage.line} beschädigt")
    assert [item.oz for item in document.items if item.possibly_incomplete] == ["01.0005"]


def test_mid_file_damage_does_not_claim_truncation_or_name_the_last_item():
    full = damaged_synthetic()
    # A mismatched closing tag in the first item; recovery still reads all five items.
    damaged = full.replace(b"<Qty>1</Qty>\n<QU>m</QU>", b"<Qty>1</Qt>\n<QU>m</QU>", 1)
    document = parse_gaeb_xml(damaged, "mitten.x83")
    assert [item.oz for item in document.items][-1] == "01.0005"
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert damage.line is not None
    assert damage.message == (
        f"Die Datei ist ab Zeile {damage.line} beschädigt. Importiert wurden die lesbaren Teile "
        "(5 Positionen); Teile ab dieser Stelle können fehlen oder unvollständig sein. "
        "Bitte die GAEB-Datei erneut exportieren."
    )
    assert "abgeschnitten" not in damage.message and "OZ" not in damage.message
    # Only the item at the damage (the last one at or before the error line) is marked.
    assert [item.oz for item in document.items if item.possibly_incomplete] == ["01.0001"]


def test_damage_without_line_references_says_damaged_and_marks_the_last_item():
    full = minimal_xml(category_xml("01", itemlist(item_xml("0001"), item_xml("0002"))))
    document = parse_gaeb_xml(full[: full.index(b'<Item ID="i0002"') + 40], "einzeilig.x83")
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert damage.line is None
    assert "beschädigt" in damage.message
    assert "abgeschnitten" not in damage.message and "OZ" not in damage.message
    assert document.items[-1].possibly_incomplete is True
    assert not any(item.possibly_incomplete for item in document.items[:-1])


def test_complete_real_files_have_no_damage_entry(real_documents):
    for document in real_documents.values():
        assert not [i for i in document.import_log.unreadable if is_damage_entry(i)]
        assert not any(item.possibly_incomplete for item in document.items)


def test_truncation_inside_a_synthetic_item_keeps_the_items_before_it():
    full = minimal_xml(
        category_xml("01", itemlist(item_xml("0001"), item_xml("0002"), item_xml("0003"))),
        phase="83",
    ).replace(b"><", b">\n<")  # several lines, so that line numbers are meaningful
    start = full.index(b'<Item ID="i0003"')
    document = parse_gaeb_xml(full[: start + 60], "abgeschnitten.x83")
    assert [item.oz for item in document.items][:2] == ["01.0001", "01.0002"]
    assert len(document.items) in (2, 3)
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert damage.line is not None


def test_recovered_file_without_any_item_is_fatal_with_the_original_message():
    full = minimal_xml(category_xml("01", itemlist(item_xml("0001"))))
    with pytest.raises(ImportError_) as raised:
        parse_gaeb_xml(full[: full.index(b"<Itemlist>")], "leer.x83")
    assert_german_error(raised.value)
    assert "abgeschnitten" in raised.value.message_de


def test_truncation_after_one_item_uses_the_singular_in_the_damage_entry():
    full = damaged_synthetic(2)
    document = parse_gaeb_xml(full[: full.index(b'<Item ID="i0002"')], "eine.x83")
    (damage,) = [i for i in document.import_log.unreadable if is_damage_entry(i)]
    assert [item.oz for item in document.items] == ["01.0001"]
    assert "(1 Position)" in damage.message and "OZ 01.0001" in damage.message
    # Without line references the singular is used as well, but nothing else is claimed.
    single_line = minimal_xml(category_xml("01", itemlist(item_xml("0001"), item_xml("0002"))))
    short = parse_gaeb_xml(single_line[: single_line.index(b'<Item ID="i0002"')], "eine.x83")
    (entry,) = [i for i in short.import_log.unreadable if is_damage_entry(i)]
    assert "(1 Position)" in entry.message and "OZ" not in entry.message


def test_recovery_keeps_entities_unresolved():
    xml = (
        b'<!DOCTYPE GAEB [<!ENTITY secret "GEHEIM">]>'
        b'<GAEB><Award><DP>83</DP><BoQ><BoQInfo/><BoQBody><BoQCtgy RNoPart="01"><LblTx>'
        b'&secret;</LblTx><BoQBody><Itemlist><Item ID="a" RNoPart="0001"><Qty>1</Qty>'
        b"<QU>m</QU><Description><CompleteText><OutlineText><OutlTxt><TextOutlTxt>&secret;"
    )
    document = parse_gaeb_xml(xml, "entity-abgeschnitten.xml")
    assert len(document.items) == 1
    assert "GEHEIM" not in document.nodes[0].name + document.items[0].short_text


# ------------------------------------------------------------ lump sum (R10)

# Items with <LumpSumItem>Yes</LumpSumItem>, counted from the supplied files.
EXPECTED_LUMP_SUMS = {PROJEKT_004: 6, NUMMER_8209: 14, NUMMER_001: 5, SAS_501: 0}


@pytest.mark.parametrize("name", EXPECTED_LUMP_SUMS)
def test_real_files_lump_sum_counts(real_documents, name):
    document = real_documents[name]
    assert sum(item.lump_sum for item in document.items) == EXPECTED_LUMP_SUMS[name]


def test_lump_sum_item_yes_sets_the_flag_and_other_items_stay_false():
    body = category_xml(
        "01",
        itemlist(
            item_xml("0001", extra="<LumpSumItem>Yes</LumpSumItem>"),
            item_xml("0002", extra="<LumpSumItem> yes </LumpSumItem>"),
            item_xml("0003", extra="<LumpSumItem>No</LumpSumItem>"),
            item_xml("0004"),
        ),
    )
    document = parse_gaeb_xml(minimal_xml(body), "lump.x83")
    assert [item.lump_sum for item in document.items] == [True, True, False, False]
