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
    number = r"([0-9]+(?:,[0-9]+)*(?:\.[0-9]+)?)\s*(k|lakh)?"
    match = re.fullmatch(
        r"(?:₹|inr|rs\.?)\s*"
        + number
        + r"(?:\s*[-–—]\s*(?:₹|inr|rs\.?)?\s*"
        + number
        + r")?\s*(?:/|per\s+)(month|mo|year|annum)",
        value.strip(),
        re.IGNORECASE,
    )
    if not match:
        return None, None
    period = 12 if match[5].lower() in {"year", "annum"} else 1

    low = Decimal(match[1].replace(",", ""))
    high = Decimal(match[3].replace(",", "")) if match[3] else low
    low_unit = (match[2] or "").lower()
    high_unit = (match[4] or "").lower() if match[3] else low_unit
    if not low_unit and high_unit and low <= high:
        low_unit = high_unit  # A shared suffix in a range such as INR 15–20k/month.
    scale = {"": 1, "k": 1000, "lakh": 100000}
    monthly_low = low * scale[low_unit] / period
    monthly_high = high * scale[high_unit] / period
    if not 0 <= monthly_low <= monthly_high < 2_147_483_648:
        return None, None
    return int(monthly_low), int(monthly_high)
