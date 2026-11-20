from decimal import Decimal


def decimal_de(value: Decimal, places: int | None = None) -> str:
    """Format a Decimal with German separators without using float arithmetic."""
    if places is not None:
        text = f"{value:,.{places}f}"
    else:
        text = f"{value:,f}"
        if "." in text:
            text = text.rstrip("0").rstrip(".")
    return text.replace(",", "\N{NO-BREAK SPACE}").replace(".", ",").replace("\N{NO-BREAK SPACE}", ".")


def money_de(value: Decimal) -> str:
    return f"{decimal_de(value, 2)} €"
