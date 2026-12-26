import os
import re
import requests
import pandas as pd
from datetime import datetime
from bs4 import BeautifulSoup
from urllib.parse import urljoin


BASE_URL = "https://www.wipo.int"
USER_AGENT = "datahub-commons-refresh/1.0 (+https://github.com/datasets; hello@datahub.io)"
MIN_TREATIES = 17


# Names used in the Treaty column; other treaties keep the first word of the name on WIPO's page
def treaty_label(name):
    return name if "WIPO" in name else name.split()[0]


def get(url):
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60)
    response.raise_for_status()
    return BeautifulSoup(response.content, "html.parser")


def get_treaty_links():
    """The treaties under /treaties/ip/ on WIPO's list, as (name, page link)."""
    found = {}
    for a_tag in get("https://www.wipo.int/treaties/en/").find_all("a", href=True):
        name = a_tag.get_text(" ", strip=True)
        path = str(a_tag["href"]).rstrip("/")
        if re.search(r"/treaties/(en/)?ip/[a-z_]+$", path) and path not in found:
            found[path] = name
    if len(found) < MIN_TREATIES:
        raise SystemExit(f"Only {len(found)} treaties found on WIPO's list; expected {MIN_TREATIES} or more")
    os.makedirs("cache", exist_ok=True)
    with open("cache/treaties.txt", "w") as f:
        f.writelines(name + "\n" for name in found.values())
    return [(name, urljoin(BASE_URL, path)) for path, name in found.items()]


def convert_date(date_str):
    """Convert date from 'Month day, Year' to 'YYYY-MM-DD' format if valid."""
    try:
        return datetime.strptime(date_str.strip(), "%B %d, %Y").strftime("%Y-%m-%d")
    except ValueError:
        return date_str


def clean_data(data):
    cleaned_data = []

    for row in data:
        if len(row) < 5:
            continue  # Skip invalid rows

        country, city, date1, col4_data, date3 = row[0], row[1], row[2], row[3], row[4]

        # Split the fourth column
        col4_parts = col4_data.split(": ")
        if len(col4_parts) == 2:
            column4, date2 = col4_parts
        else:
            column4, date2 = col4_data, ""  # Handle unexpected cases

        date1 = convert_date(date1)
        date2 = convert_date(date2)
        date3 = convert_date(date3)

        cleaned_data.append([country, city, date1, column4, date2, date3])

    return cleaned_data


def get_members(treaties):
    data = []
    for name, page in treaties:
        # "search_what=C" is the list of contracting parties to the treaty as a whole
        link = next(
            (a["href"] for a in get(page).find_all("a", href=True) if "ShowResults" in a["href"] and "search_what=C" in a["href"]),
            None,
        )
        if not link:
            raise SystemExit(f"No list of contracting parties linked from {page}")
        rows = []
        for row in get(urljoin(BASE_URL, link)).find("tbody").find_all("tr"):
            cells = [(td.find("div") or td).get_text().strip() for td in row.find_all("td")]
            if cells:
                rows.append([cells[0], treaty_label(name)] + cells[1:-1])
        if not rows:
            raise SystemExit(f"No contracting parties read for {name}")
        data.extend(rows)

    data = clean_data(data)
    df = pd.DataFrame(
        data,
        columns=[
            "Contracting Party",
            "Treaty",
            "Signature Date",
            "Instrument Type",
            "Instrument Date",
            "Entry Into Force Date",
        ],
    )
    df.to_csv("data/membership-to-copyright-treaties.csv", index=False)


if __name__ == "__main__":
    get_members(get_treaty_links())
