"""
Map AISHE institutions to ROR IDs via affiliated university.

Strategy:
  1. Get 480 unique AffiliatedUniversityName values
  2. Query ROR API for each university name (fast — only 480 queries)
  3. Accept if fuzzy name score >= 90
  4. For each AISHE row, assign the parent university's ROR ID
     as affiliated_university_ror_id
  5. Also directly map universities/institutes that have their own ROR ID
     (from aishe_ror_mapped.csv if available)

Output: data/aishe_affiliated_ror.csv
"""

import re
import asyncio
import aiohttp
import pandas as pd
from rapidfuzz import fuzz

ROR_URL         = 'https://api.ror.org/v2/organizations'
CONCURRENCY     = 20
SCORE_THRESHOLD = 90


def normalize_name(s: str) -> str:
    return re.sub(r'\s+', ' ', s.lower().strip())


def strip_location(name: str) -> str:
    """Remove trailing location suffix: 'Pondicherry University, Puducherry' -> 'Pondicherry University'"""
    parts = name.rsplit(',', 1)
    return parts[0].strip() if len(parts) > 1 else name


async def query_ror(session: aiohttp.ClientSession, sem: asyncio.Semaphore,
                    name: str) -> tuple:
    """Return (ror_id, ror_name, score) or ('','',0)."""
    params = {'query': name, 'filter': 'country.country_code:IN'}
    async with sem:
        for attempt in range(3):
            try:
                async with session.get(ROR_URL, params=params,
                                       timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status == 429:
                        await asyncio.sleep(10 * (attempt + 1))
                        continue
                    if resp.status != 200:
                        return ('', '', 0)
                    data = await resp.json()
                    for top in data.get('items', [])[:3]:
                        ror_id = top.get('id', '')
                        ror_name = ''
                        for n in top.get('names', []):
                            if 'ror_display' in n.get('types', []):
                                ror_name = n.get('value', '')
                                break
                        if not ror_name and top.get('names'):
                            ror_name = top['names'][0].get('value', '')
                        score = fuzz.token_sort_ratio(
                            normalize_name(name), normalize_name(ror_name)
                        )
                        if score >= SCORE_THRESHOLD:
                            return (ror_id, ror_name, score)
                    return ('', '', 0)
            except Exception:
                await asyncio.sleep(2)
        return ('', '', 0)


async def map_universities(names: list) -> dict:
    """Query ROR for each university name. Returns name -> (ror_id, ror_name, score)."""
    sem = asyncio.Semaphore(CONCURRENCY)
    connector = aiohttp.TCPConnector(limit=CONCURRENCY)
    results = {}

    async def fetch(name):
        # Try original name first, then location-stripped fallback
        result = await query_ror(session, sem, name)
        if not result[0]:
            stripped = strip_location(name)
            if stripped != name:
                result = await query_ror(session, sem, stripped)
        results[name] = result

    async with aiohttp.ClientSession(connector=connector) as session:
        await asyncio.gather(*[fetch(n) for n in names])

    return results


def main():
    print("Loading AISHE_MASTERDATA.xlsx ...")
    df = pd.read_excel('data/AISHE_MASTERDATA.xlsx')
    print(f"  Total rows                    : {len(df)}")
    print(f"  Rows with affiliated university: {df['AffiliatedUniversityName'].notna().sum()}")

    # Get unique affiliated university names
    univ_names = df['AffiliatedUniversityName'].dropna().unique().tolist()
    print(f"  Unique affiliated universities : {len(univ_names)}")
    print(f"\nQuerying ROR API for {len(univ_names)} university names ...")

    ror_map = asyncio.run(map_universities(univ_names))

    matched = sum(1 for v in ror_map.values() if v[0])
    print(f"  Universities matched: {matched} / {len(univ_names)}")

    # Map ROR IDs back to AISHE rows via AffiliatedUniversityName
    df['affiliated_university_ror_id']   = df['AffiliatedUniversityName'].map(
        lambda n: ror_map.get(str(n), ('', '', 0))[0] if pd.notna(n) else ''
    )
    df['affiliated_university_ror_name'] = df['AffiliatedUniversityName'].map(
        lambda n: ror_map.get(str(n), ('', '', 0))[1] if pd.notna(n) else ''
    )

    out_path = 'data/aishe_affiliated_ror.csv'
    df.to_csv(out_path, index=False, encoding='utf-8')

    has_ror = df[df['affiliated_university_ror_id'] != '']
    print(f"\nSaved -> {out_path}")
    print(f"  AISHE rows with affiliated university ROR ID: {len(has_ror)}")
    print(f"  Unique ROR IDs assigned                     : {has_ror['affiliated_university_ror_id'].nunique()}")

    print("\nSample:")
    cols = ['Aishe Code','Name','AffiliatedUniversityName','affiliated_university_ror_id','affiliated_university_ror_name']
    print(has_ror[cols].head(8).to_string(index=False))


if __name__ == '__main__':
    main()
