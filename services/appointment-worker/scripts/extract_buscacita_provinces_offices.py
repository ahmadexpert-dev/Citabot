#!/usr/bin/env python3
"""
Extract BuscaCita province -> appointment type -> office mappings.

Outputs:
  - buscacita_provinces_offices.json
  - buscacita_provinces_offices.csv

Install:
  pip install requests beautifulsoup4

Run:
  python extract_buscacita_provinces_offices.py
"""

from __future__ import annotations

import csv
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://www.buscacita.es"
PROVINCES_URL = f"{BASE_URL}/provincias"
DELAY_SECONDS = 0.35

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; ProvinceOfficeExtractor/1.0; "
        "+https://example.com/contact)"
    ),
    "Accept-Language": "es-ES,es;q=0.9,en;q=0.7",
}


@dataclass(frozen=True)
class LinkItem:
    name: str
    url: str


def build_session() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        connect=4,
        read=4,
        backoff_factor=0.8,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update(HEADERS)
    return session


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def unique_items(items: Iterable[LinkItem]) -> list[LinkItem]:
    seen: set[str] = set()
    output: list[LinkItem] = []
    for item in items:
        key = item.url.rstrip("/")
        if key not in seen:
            seen.add(key)
            output.append(item)
    return output


def get_soup(session: requests.Session, url: str) -> BeautifulSoup:
    response = session.get(url, timeout=35)
    response.raise_for_status()
    time.sleep(DELAY_SECONDS)
    return BeautifulSoup(response.text, "html.parser")


def extract_province_links(soup: BeautifulSoup) -> list[LinkItem]:
    items: list[LinkItem] = []
    for anchor in soup.select('a[href*="/extranjeria/"]'):
        href = anchor.get("href", "")
        full_url = urljoin(BASE_URL, href)
        path = urlparse(full_url).path.rstrip("/")

        # Province pages have exactly /extranjeria/<province-slug>
        if re.fullmatch(r"/extranjeria/[^/]+", path):
            name = clean_text(anchor.get_text(" ", strip=True))
            if name:
                items.append(LinkItem(name=name, url=full_url))
    return unique_items(items)


def extract_procedure_links(soup: BeautifulSoup, province_url: str) -> list[LinkItem]:
    items: list[LinkItem] = []
    province_path = urlparse(province_url).path.rstrip("/")

    for anchor in soup.select('a[href*="/tramites/"]'):
        href = anchor.get("href", "")
        full_url = urljoin(BASE_URL, href)
        path = urlparse(full_url).path.rstrip("/")

        if path.startswith(province_path + "/tramites/"):
            name = clean_text(anchor.get_text(" ", strip=True))
            if name:
                items.append(LinkItem(name=name, url=full_url))
    return unique_items(items)


def extract_offices(soup: BeautifulSoup) -> list[str]:
    """
    Find the heading containing 'Oficinas disponibles' and collect list/link text
    until the next heading. Includes fallbacks for CSS-heavy rendered HTML.
    """
    heading = None
    for candidate in soup.find_all(re.compile(r"^h[1-6]$")):
        if "oficinas disponibles" in clean_text(candidate.get_text(" ", strip=True)).lower():
            heading = candidate
            break

    offices: list[str] = []

    if heading:
        for node in heading.next_elements:
            if node is heading:
                continue
            if isinstance(node, Tag) and re.fullmatch(r"h[1-6]", node.name or ""):
                break
            if isinstance(node, Tag) and node.name in {"li", "a"}:
                text = clean_text(node.get_text(" ", strip=True))
                if looks_like_office(text):
                    offices.append(text)

    # Fallback: inspect all list items on the page.
    if not offices:
        for node in soup.select("li, main a"):
            text = clean_text(node.get_text(" ", strip=True))
            if looks_like_office(text):
                offices.append(text)

    # Stable deduplication.
    seen: set[str] = set()
    deduped: list[str] = []
    for office in offices:
        key = office.casefold()
        if key not in seen:
            seen.add(key)
            deduped.append(office)
    return deduped


def looks_like_office(text: str) -> bool:
    if not text or len(text) < 8:
        return False

    lowered = text.casefold()
    markers = (
        "cnp ",
        "comisaría",
        "comisaria",
        "policía",
        "policia",
        "oficina de extranjería",
        "oficina de extranjeria",
        "oex ",
        "brigada provincial",
        "unidad de extranjería",
        "unidad de extranjeria",
        "dependencia de trabajo e inmigración",
        "dependencia de trabajo e inmigracion",
        "subdelegación del gobierno",
        "subdelegacion del gobierno",
    )
    if not any(marker in lowered for marker in markers):
        return False

    # Office entries are addresses (comma-separated, with a street number or "s/n");
    # trámite/procedure names that happen to start with "policía" have neither.
    looks_like_address = "," in text and (re.search(r"\d", text) is not None or "s/n" in lowered)
    return looks_like_address


def main() -> None:
    session = build_session()
    province_soup = get_soup(session, PROVINCES_URL)
    provinces = extract_province_links(province_soup)

    if not provinces:
        raise RuntimeError("No province links found. The site structure may have changed.")

    dataset = []
    csv_rows = []

    for p_index, province in enumerate(provinces, start=1):
        print(f"[{p_index}/{len(provinces)}] {province.name}")
        province_soup = get_soup(session, province.url)
        procedures = extract_procedure_links(province_soup, province.url)

        procedure_records = []
        all_offices: list[str] = []

        for t_index, procedure in enumerate(procedures, start=1):
            print(f"  [{t_index}/{len(procedures)}] {procedure.name}")
            try:
                procedure_soup = get_soup(session, procedure.url)
                offices = extract_offices(procedure_soup)
            except requests.RequestException as exc:
                print(f"    ERROR: {exc}")
                offices = []

            procedure_records.append(
                {
                    "appointment_type": procedure.name,
                    "appointment_type_url": procedure.url,
                    "offices": offices,
                }
            )

            all_offices.extend(offices)

            for office in offices:
                csv_rows.append(
                    {
                        "province": province.name,
                        "appointment_type": procedure.name,
                        "office": office,
                        "source_url": procedure.url,
                    }
                )

        unique_offices = []
        seen = set()
        for office in all_offices:
            key = office.casefold()
            if key not in seen:
                seen.add(key)
                unique_offices.append(office)

        dataset.append(
            {
                "province": province.name,
                "province_url": province.url,
                "appointment_types": procedure_records,
                "deduplicated_offices": unique_offices,
            }
        )

    Path("buscacita_provinces_offices.json").write_text(
        json.dumps(
            {
                "source": PROVINCES_URL,
                "province_count": len(dataset),
                "data": dataset,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with Path("buscacita_provinces_offices.csv").open(
        "w", newline="", encoding="utf-8-sig"
    ) as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=("province", "appointment_type", "office", "source_url"),
        )
        writer.writeheader()
        writer.writerows(csv_rows)

    print("Created:")
    print("  buscacita_provinces_offices.json")
    print("  buscacita_provinces_offices.csv")


if __name__ == "__main__":
    main()
