import html
import re
from collections.abc import Iterator

import httpx

from app.normalize import SKILLS

GREENHOUSE = "greenhouse:cloudflare"
LEVER = "lever:zoox"


def fetch(source: str, http: httpx.Client) -> Iterator[dict]:
    if source == GREENHOUSE:
        response = http.get(
            "https://boards-api.greenhouse.io/v1/boards/cloudflare/jobs",
            params={"content": "true"},
        )
        response.raise_for_status()
        for job in response.json()["jobs"]:
            yield dict(
                external_id=str(job["id"]),
                title=job["title"],
                company="Cloudflare",
                location=job["location"]["name"],
                apply_url=job["absolute_url"],
                description=re.sub("<[^>]+>", " ", html.unescape(job["content"])),
            )
    else:
        offset = 0
        while True:
            response = http.get(
                "https://api.lever.co/v0/postings/zoox",
                params={"mode": "json", "skip": offset, "limit": 100},
            )
            response.raise_for_status()
            page = response.json()
            for job in page:
                yield dict(
                    external_id=job["id"],
                    title=job["text"],
                    company="Zoox",
                    location=job["categories"].get("location"),
                    apply_url=job["applyUrl"],
                    work_mode=job.get("workplaceType"),
                    description=job["descriptionPlain"],
                )
            if len(page) < 100:
                break
            offset += len(page)


def technical_intern(title: str) -> bool:
    return bool(
        re.search(r"\b(intern(ship)?s?|co-op)\b", title, re.I)
        and re.search(
            r"\b(software|backend|frontend|full.stack|data|machine learning|"
            r"artificial intelligence|ai|ml|developer|swe|platform|computer vision)\b",
            title,
            re.I,
        )
    )


def extract_skills(description: str) -> list[str]:
    return [
        s
        for s in SKILLS
        if re.search(r"(?<!\w)" + re.escape(s) + r"(?!\w)", description, re.I)
    ]
