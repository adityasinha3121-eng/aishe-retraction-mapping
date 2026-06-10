"""
Map Indian institution names from retraction_watch_aishe.csv to ROR IDs.

Flow:
  1. Extract unique Indian institution names from Institution column
  2. Query ROR API /organizations?query=<name>&filter=country.country_code:IN
  3. Accept top result only if name fuzzy-matches >= 90 (token_sort_ratio)
  4. Output: data/retraction_watch_ror.csv  — original RW columns + ror_id column

Uses async HTTP (aiohttp) with concurrency=20 for speed.
"""

import re
import asyncio
import aiohttp
import pandas as pd
from rapidfuzz import fuzz

from extract_scopus_institutions import _extract_institution_from_tokens

INDIA_RE   = re.compile(r'\bindia\b', re.IGNORECASE)
AISHE_RE   = re.compile(r'\s*\|.*$')          # strip | aishe_code suffix
ROR_URL    = 'https://api.ror.org/v2/organizations'
CONCURRENCY = 20
SCORE_THRESHOLD = 90


def normalize(s: str) -> str:
    return re.sub(r'\s+', ' ', s.lower().strip())


async def fetch_ror(session: aiohttp.ClientSession, sem: asyncio.Semaphore, name: str) -> tuple:
    """Return (name, ror_id, ror_name) or (name, '', '') if no confident match."""
    params = {'query': name, 'filter': 'country.country_code:IN'}
    async with sem:
        try:
            async with session.get(ROR_URL, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return (name, '', '')
                data = await resp.json()
                items = data.get('items', [])
                if not items:
                    return (name, '', '')
                top = items[0]
                # Extract name from v2 response
                ror_id = top.get('id', '')
                names_list = top.get('names', [])
                ror_name = ''
                for n in names_list:
                    if n.get('types') and 'ror_display' in n['types']:
                        ror_name = n.get('value', '')
                        break
                if not ror_name and names_list:
                    ror_name = names_list[0].get('value', '')
                score = fuzz.token_sort_ratio(normalize(name), normalize(ror_name))
                if score >= SCORE_THRESHOLD:
                    return (name, ror_id, ror_name)
                return (name, '', '')
        except Exception:
            return (name, '', '')


async def map_all(names: list) -> dict:
    """Return dict: institution_name -> (ror_id, ror_name)."""
    sem = asyncio.Semaphore(CONCURRENCY)
    connector = aiohttp.TCPConnector(limit=CONCURRENCY)
    results = {}
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [fetch_ror(session, sem, n) for n in names]
        total = len(tasks)
        done = 0
        for coro in asyncio.as_completed(tasks):
            name, ror_id, ror_name = await coro
            results[name] = (ror_id, ror_name)
            done += 1
            if done % 200 == 0:
                print(f'  {done}/{total} done ...', flush=True)
    return results


def extract_inst_name(seg: str) -> str:
    seg = AISHE_RE.sub('', seg).strip()
    tokens = [t.strip() for t in seg.split(',')]
    return _extract_institution_from_tokens(tokens) or ''


def main():
    print("Loading retraction_watch_aishe.csv ...")
    rw = pd.read_csv('data/retraction_watch_aishe.csv', encoding='utf-8', on_bad_lines='skip')
    print(f"  Rows: {len(rw)}")

    # Collect unique Indian institution names
    all_names = set()
    for inst in rw['Institution'].fillna(''):
        for seg in inst.split(';'):
            seg = seg.strip()
            if not INDIA_RE.search(seg):
                continue
            name = extract_inst_name(seg)
            if name:
                all_names.add(name)

    print(f"  Unique Indian institution names: {len(all_names)}")
    print("Querying ROR API ...")

    ror_map = asyncio.run(map_all(list(all_names)))

    matched = sum(1 for v in ror_map.values() if v[0])
    print(f"  Matched: {matched} / {len(all_names)}")

    # Build output: one row per Indian institution segment per RW row
    records = []
    for _, row in rw.iterrows():
        inst = str(row['Institution'])
        added = False
        for seg in inst.split(';'):
            seg = seg.strip()
            if not INDIA_RE.search(seg):
                continue
            name = extract_inst_name(seg)
            ror_id, ror_name = ror_map.get(name, ('', ''))
            records.append({
                'Record ID':    row['Record ID'],
                'OriginalPaperDOI': row['OriginalPaperDOI'],
                'institution_segment': seg,
                'extracted_name': name,
                'ror_id':        ror_id,
                'ror_name':      ror_name,
            })
            added = True

    out = pd.DataFrame(records, columns=[
        'Record ID', 'OriginalPaperDOI',
        'institution_segment', 'extracted_name',
        'ror_id', 'ror_name'
    ])

    out_path = 'data/retraction_watch_ror.csv'
    out.to_csv(out_path, index=False, encoding='utf-8')
    print(f"\nSaved -> {out_path}")
    print(f"  Total rows        : {len(out)}")
    print(f"  Rows with ROR ID  : {out[out['ror_id'] != '']['Record ID'].nunique()} unique records")
    print(f"  Unique insts mapped: {out[out['ror_id'] != '']['extracted_name'].nunique()}")

    print("\nSample matches:")
    print(out[out['ror_id'] != ''][['extracted_name','ror_id','ror_name']].drop_duplicates().head(8).to_string(index=False))


if __name__ == '__main__':
    main()
