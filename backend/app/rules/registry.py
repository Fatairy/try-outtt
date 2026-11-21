from collections.abc import Callable

from ..schemas import BoQDocument, Finding

Rule = Callable[[BoQDocument], list[Finding]]
_REGISTRY: dict[str, Rule] = {}
_REQUIREMENTS: dict[str, frozenset[str]] = {}


def register_rule(check_id: str, requires: frozenset[str] = frozenset()):
    """Register a rule. `requires` names the document fields the rule needs (see
    BoQDocument.missing_fields): a document that lacks one of them does not run the rule."""

    def decorator(function: Rule) -> Rule:
        if check_id in _REGISTRY:
            raise ValueError(f"Regel {check_id} ist bereits registriert")
        _REGISTRY[check_id] = function
        _REQUIREMENTS[check_id] = frozenset(requires)
        return function

    return decorator


def registered_rules() -> dict[str, Rule]:
    return dict(_REGISTRY)


def rule_requirements() -> dict[str, frozenset[str]]:
    return dict(_REQUIREMENTS)
