"""Four-component unit price per lever position (docs/agents/README.md section 4). Code only.

EP = round((M + L + T) * (1 + g)^h * (1 + overhead) * (1 + risk) / (1 - margin), 2)
  M = sum_i consumption_i * anchor_i       material
  L = hours * rate                          manpower (both levers needed)
  T = transport + equipment                 logistics
Missing levers contribute nothing; the caller reports the missing component.
"""

from __future__ import annotations

from decimal import Decimal

from ..agents.contracts import Component, PriceInputs
from ..pricing.engine import bid_unit_price

ONE = Decimal("1")
ZERO = Decimal("0")

Position = dict[str, int]


def lowest(inputs: PriceInputs) -> Position:
    return {grid.lever_id: 0 for grid in inputs.grids}


def highest(inputs: PriceInputs) -> Position:
    return {grid.lever_id: len(grid.values) - 1 for grid in inputs.grids}


def lever_values(inputs: PriceInputs, position: Position) -> dict[str, Decimal]:
    return {grid.lever_id: grid.values[position[grid.lever_id]] for grid in inputs.grids}


def components(inputs: PriceInputs, position: Position) -> dict[Component, Decimal]:
    """Direct cost per BoQ unit by component, inflation shown as the escalation amount."""
    values = lever_values(inputs, position)
    material = sum(
        (inputs.consumption[i] * values[f"material:{i}:anchor"] for i in range(len(inputs.consumption))
         if f"material:{i}:anchor" in values),
        ZERO,
    )
    manpower = (
        values["manpower:hours"] * values["manpower:rate"]
        if "manpower:hours" in values and "manpower:rate" in values
        else ZERO
    )
    logistics = values.get("logistics:transport", ZERO) + values.get("logistics:equipment", ZERO)
    base = material + manpower + logistics
    factor = (ONE + values.get("inflation:g", ZERO)) ** inputs.years if inputs.years else ONE
    return {
        Component.MATERIAL: material,
        Component.MANPOWER: manpower,
        Component.LOGISTICS: logistics,
        Component.INFLATION: base * factor - base,
    }


def price(inputs: PriceInputs, position: Position) -> Decimal:
    direct = sum(components(inputs, position).values(), ZERO)
    company = inputs.company
    return bid_unit_price(direct, company.overhead, company.risk, company.margin)
