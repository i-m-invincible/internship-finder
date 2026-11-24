import html
import re
from collections.abc import Iterator

import httpx

from app.normalize import SKILLS

GREENHOUSE = "greenhouse:cloudflare"
LEVER = "lever:zoox"


def lever_stipend(salary: dict) -> str | None:
    period = {"per-year-salary": "year", "per-month-salary": "month"}.get(
        salary.get("interval", "")
    )
    if salary.get("currency") != "INR" or period is None:
        return None
    low, high = salary.get("min"), salary.get("max")
    if low is None or high is None:
        return None
    return f"INR {low}–{high}/{period}"


def fetch(source: str, http: httpx.Client) -> Iterator[dict]:
    if source == GREENHOUSE:
        response = http.get(
            "https://boards-api.greenhouse.io/v1/boards/cloudflare/jobs",
            params={"content": "true"},
        )
        response.raise_for_status()
        for job in response.json()["jobs"]:
            yield {
                "external_id": str(job["id"]),
                "title": job["title"],
                "company": "Cloudflare",
                "location": job["location"]["name"],
                "apply_url": job["absolute_url"],
                "description": re.sub("<[^>]+>", " ", html.unescape(job["content"])),
            }
    elif source == LEVER:
        offset = 0
        seen = set()
        while True:
            response = http.get(
                "https://api.lever.co/v0/postings/zoox",
                params={"mode": "json", "skip": offset, "limit": 100},
            )
            response.raise_for_status()
            page = response.json()
            for job in page:
                external_id = job["id"]
                if external_id in seen:
                    raise ValueError("Lever changed while fetching the source snapshot")
                seen.add(external_id)
                yield {
                    "external_id": external_id,
                    "title": job["text"],
                    "company": "Zoox",
                    "location": job["categories"].get("location"),
                    "apply_url": job["applyUrl"],
                    "work_mode": job.get("workplaceType"),
                    "stipend": lever_stipend(job.get("salaryRange") or {}),
                    "description": job["descriptionPlain"],
                }
            if len(page) < 100:
                break
            offset += len(page)
    else:
        raise ValueError(f"Unknown internship source: {source}")


def technical_intern(title: str) -> bool:
    return bool(
        re.search(r"\b(intern(ship)?s?|co-op)\b", title, re.IGNORECASE)
        and re.search(
            r"\b(software|backend|frontend|full.stack|data|machine learning|"
            r"artificial intelligence|ai|ml|developer|swe|platform|computer vision)\b",
            title,
            re.IGNORECASE,
        )
    )


def extract_skills(description: str) -> list[str]:
    return [
        s
        for s in SKILLS
        if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", description, re.IGNORECASE)
    ]
