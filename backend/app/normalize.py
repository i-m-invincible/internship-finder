import re
from decimal import Decimal

ALIASES = {
    "bangalore": "bengaluru",
    "js": "javascript",
    "ml": "machine learning",
    "on-site": "onsite",
    "on site": "onsite",
    "wfh": "remote",
}
SKILLS = (
    "python",
    "java",
    "javascript",
    "typescript",
    "sql",
    "go",
    "c++",
    "react",
    "pytorch",
    "machine learning",
    "kubernetes",
    "rust",
    "tensorflow",
)


def key(value: str) -> str:
    clean = " ".join(value.lower().split())
    return ALIASES.get(clean, clean)


def keys(values: list[str]) -> list[str]:
    return sorted({key(v) for v in values if v.strip()})


def stipend(value: str) -> tuple[int | None, int | None]:
    """Accept explicit INR and period. Round annual amounts down to whole rupees."""
    if value.lower().strip() == "unpaid":
        return 0, 0
    number = r"([\d,]+(?:\.\d+)?)\s*(k|lakh)?"
    match = re.fullmatch(
        r"(?:₹|inr|rs\.?)\s*"
        + number
        + r"(?:\s*[-–]\s*(?:₹|inr|rs\.?)?\s*"
        + number
        + r")?\s*(?:/|per\s+)(month|mo|year|annum)",
        value.strip(),
        re.I,
    )
    if not match:
        return None, None
    period = 12 if match[5].lower() in {"year", "annum"} else 1

    def amount(raw: str, scale: str | None) -> int:
        return int(
            Decimal(raw.replace(",", ""))
            * {"k": 1000, "lakh": 100000}.get((scale or "").lower(), 1)
            / period
        )

    low = amount(match[1], match[2])
    high = amount(match[3], match[4]) if match[3] else low
    return (low, high) if 0 <= low <= high <= 2147483647 else (None, None)
