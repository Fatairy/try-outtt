"""The only bridge from the existing data model to the agent contracts."""

from __future__ import annotations

from ..schemas import AnalysisResult
from .contracts import ItemView, ProjectBrief, TitleView


def titles_of(result: AnalysisResult) -> dict[str, TitleView]:
    return {
        node.id: TitleView(title_id=node.id, parent_id=node.parent_id, name=node.name,
                           remarks=tuple(node.preliminary_remarks))
        for node in result.nodes
    }


def items_of(result: AnalysisResult) -> list[ItemView]:
    names = {node.id: node.name for node in result.nodes}
    return [
        ItemView(
            item_id=item.id, oz=item.oz, title_id=item.node_id, title_name=names.get(item.node_id or "", ""),
            short_text=item.short_text, long_text=item.long_text, unit=item.unit, quantity=item.quantity,
            in_total=item.in_total, uploaded_ep=item.unit_price,
        )
        for item in result.items
    ]


def remarks_for(title_id: str | None, titles: dict[str, TitleView], document: list[str]) -> list[str]:
    remarks: list[str] = []
    guard = 0
    while title_id and title_id in titles and guard < 16:
        remarks.extend(titles[title_id].remarks)
        title_id = titles[title_id].parent_id
        guard += 1
    return remarks + list(document)


def brief_of(result: AnalysisResult, trades: tuple[str, ...] = ()) -> ProjectBrief:
    name, client, description = result.project.filename, "", ""
    try:
        from .. import project_details

        details = project_details.get_details(result.project.id)
        if details is not None:
            name = details.fields.name.value or name
            client = details.fields.client.value
            description = details.fields.description.value
    except Exception:  # noqa: BLE001 - details are optional context
        pass
    titles = tuple(node.name for node in result.nodes if node.parent_id is None)[:20]
    return ProjectBrief(
        project_name=name[:120], client=client[:120], description=description[:300], trades=trades, titles=titles,
        item_count=len(result.items), priced_upload=any(item.unit_price is not None for item in result.items),
    )
