from collections.abc import Callable

from ..schemas import BoQDocument, Finding

Rule = Callable[[BoQDocument], list[Finding]]
_REGISTRY: dict[str, Rule] = {}


def register_rule(check_id: str):
    def decorator(function: Rule) -> Rule:
        if check_id in _REGISTRY:
            raise ValueError(f"Regel {check_id} ist bereits registriert")
        _REGISTRY[check_id] = function
        return function

    return decorator


def registered_rules() -> dict[str, Rule]:
    return dict(_REGISTRY)
