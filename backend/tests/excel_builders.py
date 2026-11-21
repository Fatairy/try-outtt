"""Synthetic/derived test input, built at test time; never committed.

`make_xlsx` writes workbooks from plain rows. `document_rows` turns a parsed GAEB document into
the rows of a typical Excel export, so the Excel importer can be checked against the XML importer
on the same content. Nothing built here is stored in the repository.
"""

from io import BytesIO

from openpyxl import Workbook

from app.formatting import decimal_de
from app.schemas import BoQDocument, ItemType

# An Excel cell holds at most 32,767 characters; longer GAEB texts (the real SAS file has an item
# with 193,264) cannot be expressed in a cell and are cut here, explicitly, instead of by openpyxl.
EXCEL_CELL_LIMIT = 32_767
HEADER = ["OZ", "Kurztext", "Langtext", "Menge", "Einheit", "EP", "GP", "Positionsart"]
# Excel row of the header after the two preamble rows of `document_rows`.
HEADER_ROW_WITH_PREAMBLE = 3


def make_xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    """Workbook bytes. `None` is an empty cell; each dict key becomes a sheet in this order."""
    workbook = Workbook(write_only=True)
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(title=name)
        for row in rows:
            sheet.append(row)
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _node_oz(node_id: str) -> str:
    """Node ids of repeated numbers carry a '#n' suffix that is no part of the number."""
    return node_id.split("#", 1)[0]


def _text_cell(text: str) -> str | None:
    return text[:EXCEL_CELL_LIMIT] or None


def _number_cell(value) -> str | None:
    # Text in German format keeps the exact decimals and exercises the text-number path.
    return decimal_de(value) if value is not None else None


def _item_type_cell(item_type: ItemType) -> str | None:
    if item_type is ItemType.CONTINGENCY:
        return "Bedarfsposition"
    if item_type is ItemType.ALTERNATIVE:
        return "Wahlposition"
    return None


def document_rows(document: BoQDocument, preamble: bool = True) -> list[list[object]]:
    """Rows of an Excel export of `document`: optional preamble, header, notes, titles, items."""
    rows: list[list[object]] = []
    if preamble:
        rows.extend([["Leistungsverzeichnis"], []])
    rows.append(list(HEADER))
    rows.extend([None, _text_cell(remark)] for remark in document.preliminary_remarks)
    items_by_node: dict[str | None, list] = {}
    for item in document.items:
        items_by_node.setdefault(item.node_id, []).append(item)

    def item_rows(node_id: str | None) -> None:
        for item in items_by_node.get(node_id, []):
            rows.append(
                [
                    item.oz,
                    item.short_text,
                    _text_cell(item.long_text),
                    _number_cell(item.quantity),
                    item.unit,
                    _number_cell(item.unit_price),
                    _number_cell(item.total_price),
                    _item_type_cell(item.item_type),
                ]
            )

    item_rows(None)
    for node in document.nodes:
        rows.append([_node_oz(node.id), node.name])
        rows.extend([None, _text_cell(remark)] for remark in node.preliminary_remarks)
        item_rows(node.id)
    return rows
