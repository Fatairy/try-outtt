"""Ledger: settled groups inform later ones (docs/agents/README.md section 7). Code only."""

from __future__ import annotations

from decimal import Decimal

from ..agents.contracts import Group, Interval, LedgerSummary, PriceInputs, Side

#: Levers that must stay consistent across groups once settled.
SHARED_LEVERS = ("manpower:rate", "inflation:g")


class Ledger:
    def __init__(self) -> None:
        self.settled: list[tuple[Group, str, Interval]] = []
        self.anchors: dict[str, tuple[Decimal, Decimal]] = {}
        self.total_low = Decimal("0")
        self.total_high = Decimal("0")

    def record(self, group: Group, label: str, interval: Interval, inputs: PriceInputs, quantity: Decimal) -> None:
        self.settled.append((group, label, interval))
        self.total_low += interval.low_ep * quantity
        self.total_high += interval.high_ep * quantity
        grids = {g.lever_id: g for g in inputs.grids}
        for lever in SHARED_LEVERS:
            if lever in grids and lever not in self.anchors:
                low = grids[lever].values[interval.positions[Side.BUYER][lever]]
                high = grids[lever].values[interval.positions[Side.SELLER][lever]]
                self.anchors[lever] = (min(low, high), max(low, high))

    def summary(self, group: Group) -> LedgerSummary:
        same = [(g, label, i) for g, label, i in self.settled if g.domain is group.domain][-3:]
        return LedgerSummary(
            similar=tuple((label, i.low_ep, i.high_ep, i.outcome) for _, label, i in same),
            total_low=self.total_low.quantize(Decimal("0.01")),
            total_high=self.total_high.quantize(Decimal("0.01")),
            anchors=dict(self.anchors),
        )

    def constrain(self, inputs: PriceInputs) -> PriceInputs:
        """Consistency rule: shared levers stay inside their settled band when the bands overlap."""
        grids = []
        for grid in inputs.grids:
            band = self.anchors.get(grid.lever_id)
            if band:
                keep = [k for k, v in enumerate(grid.values) if band[0] <= v <= band[1]]
                if keep:
                    grid = grid.model_copy(update={
                        "values": tuple(grid.values[k] for k in keep),
                        "attest": tuple(grid.attest[k] or "input" for k in keep[:1]) +
                        tuple(grid.attest[k] for k in keep[1:-1]) +
                        (tuple(grid.attest[k] or "input" for k in keep[-1:]) if len(keep) > 1 else ()),
                    })
            grids.append(grid)
        return inputs.model_copy(update={"grids": tuple(grids)})
