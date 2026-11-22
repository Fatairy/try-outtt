"""Zeuthen monotonic concession protocol (docs/agents/README.md section 6). Pure code.

Openings, risk, who concedes and how far are computed here. The conceding side (a model or
the deterministic fallback) only names levers it gives up and levers it holds with evidence.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from ..agents.contracts import (
    ChallengeAnswer,
    Component,
    ConcessionAnswer,
    Hold,
    Interval,
    LeverGrid,
    PriceInputs,
    Side,
    Step,
    quote_found,
)
from ..pricing.engine import round_money
from . import price_model
from .price_model import Position

MAX_STEPS = 12
ZERO = Decimal("0")
CODE_ATTESTS = ("input", "index")


@dataclass(frozen=True)
class View:
    """What a negotiator is shown. Positions are grid indices; prices are code results."""

    inputs: PriceInputs
    side: Side
    own: Position
    other: Position
    p_own: Decimal
    p_other: Decimal
    L: Decimal
    H: Decimal
    step: int
    other_holds: tuple[Hold, ...] = ()


ConcedeFn = Callable[[View], ConcessionAnswer | None]
ChallengeFn = Callable[[View], ChallengeAnswer | None]


def hold_valid(grid: LeverGrid, index: int, hold: Hold, texts: list[str]) -> bool:
    attest = grid.attest[index]
    if attest in CODE_ATTESTS:
        return True
    if attest and attest in hold.evidence_ids:
        return True
    return bool(hold.quote) and quote_found(hold.quote, texts)


def auto_holds(inputs: PriceInputs, position: Position, banned: set[str]) -> list[Hold]:
    """Fallback holds: only values attested in code (evidence, estimator input, index bound)."""
    holds = []
    for grid in inputs.grids:
        attest = grid.attest[position[grid.lever_id]]
        if attest and grid.lever_id not in banned:
            evidence = () if attest in CODE_ATTESTS else (attest,)
            holds.append(Hold(lever_id=grid.lever_id, evidence_ids=evidence))
    return holds


def deterministic_concession(view: View) -> ConcessionAnswer:
    """No-model negotiator: give up every unattested lever, hold every attested one."""
    holds = auto_holds(view.inputs, view.own, set())
    held = {h.lever_id for h in holds}
    give_up = [g.lever_id for g in view.inputs.grids if g.lever_id not in held]
    return ConcessionAnswer(give_up=give_up, holds=holds, argument="Regelbasiert: nur belegte Werte gehalten.")


@dataclass
class _State:
    inputs: PriceInputs
    texts: list[str]
    pos: dict[Side, Position]
    banned: dict[Side, set[str]] = field(default_factory=lambda: {Side.SELLER: set(), Side.BUYER: set()})
    holds: dict[Side, list[Hold]] = field(default_factory=lambda: {Side.SELLER: [], Side.BUYER: []})
    arguments: dict[Side, list[str]] = field(default_factory=lambda: {Side.SELLER: [], Side.BUYER: []})

    def p(self, side: Side) -> Decimal:
        return price_model.price(self.inputs, self.pos[side])


def _other(side: Side) -> Side:
    return Side.BUYER if side is Side.SELLER else Side.SELLER


def _risks(p_s: Decimal, p_b: Decimal, low: Decimal, high: Decimal) -> tuple[Decimal, Decimal]:
    gap = p_s - p_b
    r_s = gap / (p_s - low) if p_s != low else ZERO
    r_b = gap / (high - p_b) if high != p_b else ZERO
    return r_s, r_b


def _can_move(grid: LeverGrid, index: int, side: Side) -> bool:
    return index > 0 if side is Side.SELLER else index < len(grid.values) - 1


def _movable(state: _State, side: Side, answer: ConcessionAnswer | None) -> list[LeverGrid]:
    grids = {g.lever_id: g for g in state.inputs.grids}
    position = state.pos[side]
    if answer is None:
        holds = auto_holds(state.inputs, position, state.banned[side])
        order: list[str] = []
    else:
        holds = [
            h for h in answer.holds
            if h.lever_id in grids and h.lever_id not in state.banned[side]
            and hold_valid(grids[h.lever_id], position[h.lever_id], h, state.texts)
        ]
        order = [lever for lever in answer.give_up if lever in grids]
        state.arguments[side].append(answer.argument)
    state.holds[side] = holds
    held = {h.lever_id for h in holds}
    ranked = order + [g.lever_id for g in state.inputs.grids if g.lever_id not in order]
    return [grids[lever] for lever in dict.fromkeys(ranked)
            if lever not in held and _can_move(grids[lever], position[lever], side)]


def _move(state: _State, side: Side, grid: LeverGrid) -> None:
    state.pos[side][grid.lever_id] += -1 if side is Side.SELLER else 1


def _view(state: _State, side: Side, step: int, low: Decimal, high: Decimal) -> View:
    other = _other(side)
    return View(
        inputs=state.inputs, side=side, own=dict(state.pos[side]), other=dict(state.pos[other]),
        p_own=state.p(side), p_other=state.p(other), L=low, H=high, step=step,
        other_holds=tuple(state.holds[other]),
    )


def negotiate(
    inputs: PriceInputs,
    concede: dict[Side, ConcedeFn],
    texts: list[str],
    challenge: dict[Side, ChallengeFn] | None = None,
    max_steps: int = MAX_STEPS,
) -> Interval:
    low_pos, high_pos = price_model.lowest(inputs), price_model.highest(inputs)
    low, high = price_model.price(inputs, low_pos), price_model.price(inputs, high_pos)
    state = _State(inputs=inputs, texts=texts, pos={Side.SELLER: dict(high_pos), Side.BUYER: dict(low_pos)})
    steps: list[Step] = []
    outcome = "point" if high == low else "holds"
    agreed: Decimal | None = None
    resumed = False

    while outcome != "point":
        result = _run(state, steps, low, high, concede, max_steps)
        outcome, agreed = result
        if outcome in ("holds", "cap"):
            before = {side: dict(state.pos[side]) for side in Side}
            _sweep(state)
            swept = [g.lever_id for g in inputs.grids
                     if any(before[side][g.lever_id] != state.pos[side][g.lever_id] for side in Side)]
            if swept:
                # Record the defensibility sweep as a step so a replay ends at the final interval.
                p_s, p_b = state.p(Side.SELLER), state.p(Side.BUYER)
                r_s, r_b = _risks(p_s, p_b, low, high) if p_s > p_b else (ZERO, ZERO)
                steps.append(Step(step=len(steps) + 1, conceder="both", r_seller=r_s.quantize(Decimal("0.0001")),
                                  r_buyer=r_b.quantize(Decimal("0.0001")), moved=tuple(swept),
                                  p_seller=p_s, p_buyer=p_b))
            if state.p(Side.BUYER) >= state.p(Side.SELLER):
                outcome, agreed = "agreement", state.p(Side.SELLER)
        if outcome != "holds" or challenge is None or resumed:
            break
        resumed = True
        if not _final_challenge(state, challenge, len(steps), low, high):
            break

    for side in Side:
        if not state.holds[side]:
            state.holds[side] = auto_holds(inputs, state.pos[side], state.banned[side])
    p_s, p_b = state.p(Side.SELLER), state.p(Side.BUYER)
    if agreed is not None:
        p_s = p_b = agreed
    if outcome == "point":
        p_s = p_b = low
    fair = round_money(min(max((low + high) / 2, p_b), p_s))
    comp_s = price_model.components(inputs, state.pos[Side.SELLER])
    comp_b = price_model.components(inputs, state.pos[Side.BUYER])
    return Interval(
        group_id=inputs.group_id,
        low_ep=p_b, high_ep=p_s, fair_ep=fair, L=low, H=high,
        outcome=outcome,
        positions={side: dict(state.pos[side]) for side in Side},
        holds={side: tuple(state.holds[side]) for side in Side},
        # Only components with a lever: an absent component is unknown, never 0.
        component_bounds={
            c: (min(comp_b[c], comp_s[c]), max(comp_b[c], comp_s[c]))
            for c in Component if any(g.component is c for g in inputs.grids)
        },
        steps=tuple(steps),
        arguments={side: tuple(state.arguments[side]) for side in Side},
    )


def _run(state, steps, low, high, concede, max_steps) -> tuple[str, Decimal | None]:
    while True:
        p_s, p_b = state.p(Side.SELLER), state.p(Side.BUYER)
        if p_b >= p_s:
            return "agreement", p_s
        if len(steps) >= max_steps:
            return "cap", None
        r_s, r_b = _risks(p_s, p_b, low, high)
        sides = [Side.SELLER, Side.BUYER] if r_s == r_b else [Side.SELLER if r_s < r_b else Side.BUYER]
        movable = {side: _movable(state, side, concede[side](_view(state, side, len(steps), low, high)))
                   for side in sides}
        moved: list[str] = []
        if len(sides) == 2:
            # Tie: both concede one grid step on their first movable lever.
            for side in sides:
                if movable[side]:
                    _move(state, side, movable[side][0])
                    moved.append(movable[side][0].lever_id)
        else:
            side = sides[0]
            for grid in movable[side]:
                flipped = False
                while _can_move(grid, state.pos[side][grid.lever_id], side):
                    _move(state, side, grid)
                    if grid.lever_id not in moved:
                        moved.append(grid.lever_id)
                    new_s, new_b = state.p(Side.SELLER), state.p(Side.BUYER)
                    if new_b >= new_s:
                        flipped = True
                        break
                    r_new = _risks(new_s, new_b, low, high)
                    mine, theirs = (r_new[0], r_new[1]) if side is Side.SELLER else (r_new[1], r_new[0])
                    if mine > theirs:
                        flipped = True
                        break
                    if grid.attest[state.pos[side][grid.lever_id]]:
                        break  # reached a defensible value; the next step decides whether to hold it
                if flipped:
                    break
        if not moved:
            return "holds", None
        new_s, new_b = state.p(Side.SELLER), state.p(Side.BUYER)
        r_s2, r_b2 = _risks(new_s, new_b, low, high) if new_s > new_b else (ZERO, ZERO)
        steps.append(Step(
            step=len(steps) + 1,
            conceder="both" if len(sides) == 2 else sides[0].value,
            r_seller=r_s2.quantize(Decimal("0.0001")), r_buyer=r_b2.quantize(Decimal("0.0001")),
            moved=tuple(moved), p_seller=new_s, p_buyer=new_b,
        ))


def _sweep(state: _State) -> None:
    """At a stop every lever must be defensible: levers without a valid hold move towards the
    other side until they reach an attested value or the other side's position (code only)."""
    for side in Side:
        holds = state.holds[side] or auto_holds(state.inputs, state.pos[side], state.banned[side])
        held = {h.lever_id for h in holds} - state.banned[side]
        other = state.pos[_other(side)]
        direction = -1 if side is Side.SELLER else 1
        for grid in state.inputs.grids:
            if grid.lever_id in held:
                continue
            index = state.pos[side][grid.lever_id]
            if grid.attest[index] and grid.lever_id not in state.banned[side]:
                continue
            target = other[grid.lever_id]
            while (index - target) * direction < 0:
                index += direction
                if grid.attest[index]:
                    break
            state.pos[side][grid.lever_id] = index


def _final_challenge(state: _State, challenge, step: int, low: Decimal, high: Decimal) -> bool:
    """One challenge per side against opposing holds. Returns True if any hold was released."""
    grids = {g.lever_id: g for g in state.inputs.grids}
    released = False
    for side in Side:
        fn = challenge.get(side)
        if fn is None:
            continue
        answer = fn(_view(state, side, step, low, high))
        if answer is None:
            continue
        other = _other(side)
        held = {h.lever_id for h in state.holds[other]}
        for item in answer.challenges:
            if item.lever_id not in held or item.lever_id not in grids:
                continue
            grid, index = grids[item.lever_id], state.pos[other][item.lever_id]
            # Contrary evidence must attest a value on the challenger's side of the hold.
            better = range(0, index) if other is Side.SELLER else range(index + 1, len(grid.values))
            by_evidence = any(grid.attest[i] in item.evidence_ids for i in better if grid.attest[i])
            by_quote = bool(item.quote) and quote_found(item.quote, state.texts)
            if by_evidence or by_quote:
                state.banned[other].add(item.lever_id)
                released = True
    return released
