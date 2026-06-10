"""
Compare Indian institutions per EID across:
  - Scopus (extracted from Affiliations column)
  - NIRF_data_withAff&aishe Sheet1 (IrInstituteid_1..7 columns)

India filter: only process EIDs where the Correspondence Address contains India.

Output: data/scopus_nirf_institution_comparison.csv
Columns:
  EID, scopus_count, nirf_count,
  scopus_institutions, nirf_institutions,
  match_status,          # "Matched" | "Mismatch"
  missing_in_scopus,     # institutions in NIRF but not in Scopus
  missing_in_nirf        # institutions in Scopus but not in NIRF

Input:  data/scopus_extract.csv
        data/NIRF_data_withAff&aishe (1).xlsx  (Sheet1)
"""

import re
import pandas as pd
from rapidfuzz import fuzz

# ── Country detection ────────────────────────────────────────────────────────
INDIA_RE = re.compile(r'\bindia\b', re.IGNORECASE)

# ── Institution keyword detector ─────────────────────────────────────────────
INST_KW = re.compile(
    r'\b('
    r'university|institute|institution|college|academy|'
    r'mahavidyalaya|vidyamandira|vidyapeetham|peetham|vidyalaya|peeth|'
    r'school|iit|nit|iim|iiit|iiser|iisc|bits|vit|aiims|csir|icar|drdo|isro|barc|tifr|'
    r'hospital|medical|polytechnic|technology|research|'
    r'foundation|laboratory|laboratories|centre|center'
    r')\b',
    re.IGNORECASE
)

PIN_RE = re.compile(r'^\s*[\d\s\-]+\s*$')

DEPT_PREFIX_RE = re.compile(
    r'^(department of|dept\.?\s*(of)?|division of|laboratory of|'
    r'school of|faculty of|centre for|center for|unit of)\b',
    re.IGNORECASE
)

NOISE_RE = re.compile(
    r'^\s*(affiliated to|affil\.|p\.?o\.?\s*box|plot no\.?'
    r'|deemed(\s+to\s+be)?\s+university)\s*$',
    re.IGNORECASE
)

# Fuzzy match threshold for deduplication / comparison (0–100)
FUZZY_THRESHOLD = 85


def _is_skip_token(t: str) -> bool:
    return bool(PIN_RE.match(t)) or bool(NOISE_RE.match(t))


def _extract_institution_from_tokens(tokens: list):
    """Return best institution name from comma-split tokens of one affiliation segment."""
    inst_tokens = []
    for t in tokens:
        t = t.strip()
        if not t or _is_skip_token(t):
            continue
        # Skip department/division descriptions — they are never the institution name
        if DEPT_PREFIX_RE.match(t):
            continue
        if INST_KW.search(t):
            t_clean = re.sub(r'^\s*\(?\s*affiliated to\s+', '', t, flags=re.IGNORECASE).strip('(').strip()
            if t_clean:
                inst_tokens.append(t_clean)

    if inst_tokens:
        best = inst_tokens[-1]
        # Reject only standalone generic English words (not institution abbreviations like VIT, IIT)
        _GENERIC_ONLY_RE = re.compile(
            r'^\s*(university|institute|institution|college|academy|school|'
            r'hospital|medical|polytechnic|technology|research|'
            r'foundation|laboratory|laboratories|centre|center|'
            r'mahavidyalaya|vidyamandira|vidyapeetham|peetham|vidyalaya|peeth)\s*$',
            re.IGNORECASE
        )
        if _GENERIC_ONLY_RE.match(best):
            return None
        return best

    # Fallback for acronym-only institutions (GITAM, KLEF, etc.)
    skipped_dept = False
    for t in tokens:
        t = t.strip()
        if not t or _is_skip_token(t):
            continue
        if INDIA_RE.match(t.strip()):
            continue
        if not skipped_dept and DEPT_PREFIX_RE.match(t):
            skipped_dept = True
            continue
        return t

    return None


def extract_scopus_institutions(affiliations_raw: str) -> list:
    """
    Extract Indian institution names from the Affiliations column.
    Each affiliation entry is separated by '; ' and contains comma-separated tokens.
    Returns deduplicated list of institution names for Indian affiliations only.
    """
    if not isinstance(affiliations_raw, str) or not affiliations_raw.strip():
        return []

    # Normalize HTML entity variants before any splitting
    # Handles: "& amp;" (space variant) and "&amp;" (compact variant)
    affiliations_raw = re.sub(r'&\s*amp\s*;', '&', affiliations_raw)

    results = []
    # Affiliations are semicolon-separated entries
    segments = [s.strip() for s in affiliations_raw.split(';') if s.strip()]

    for seg in segments:
        tokens = [t.strip() for t in seg.split(',')]
        # Only include Indian affiliations
        if not any(INDIA_RE.search(t) for t in tokens):
            continue
        inst = _extract_institution_from_tokens(tokens)
        if inst and inst not in results:
            results.append(inst)

    return results


def extract_nirf_institutions(row, inst_cols: list) -> list:
    """
    Extract institution names from NIRF IrInstituteid columns.
    Values are in format 'CODE|Name' — we want the Name part.
    """
    names = []
    for col in inst_cols:
        val = row[col]
        if pd.isna(val):
            continue
        val = str(val).strip()
        if '|' in val:
            name = val.split('|', 1)[1].strip()
        else:
            name = val.strip()
        # Decode HTML entities (e.g., &amp; → &)
        name = name.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        if name:
            names.append(name)
    return names


ABBR_MAP = {
    'iit':   'indian institute of technology',
    'nit':   'national institute of technology',
    'iim':   'indian institute of management',
    'iiit':  'indian institute of information technology',
    'iiser': 'indian institute of science education and research',
    'iisc':  'indian institute of science',
    'bits':  'birla institute of technology and science',
    'vit':   'vellore institute of technology',
    'aiims': 'all india institute of medical sciences',
}

# Matches a standalone abbreviation token (whole word, case-insensitive)
_ABBR_RE = re.compile(
    r'\b(' + '|'.join(re.escape(k) for k in ABBR_MAP) + r')\b',
    re.IGNORECASE
)


def normalize(name: str, expand_abbr: bool = True) -> str:
    """Lowercase, strip punctuation, expand known abbreviations for fuzzy comparison."""
    name = name.lower()
    # Remove dots adjacent to single letters (with or without surrounding space)
    # Handles: "a.p.j." → "a p j", "C. V." → "c v", "J.C.College" → "j c college"
    name = re.sub(r'(?<=[a-z])\. (?=[a-z])', ' ', name)   # "a. b" → "a b"
    name = re.sub(r'(?<=[a-z])\.(?=[a-z])',   ' ', name)   # "a.b"  → "a b"
    # Strip remaining non-alphanumeric chars
    name = re.sub(r'[^a-z0-9 ]', ' ', name)
    # Collapse runs of space-separated single letters into one token: "a p j" → "apj"
    name = re.sub(r'\b([a-z])(?: ([a-z]))+\b', lambda m: m.group(0).replace(' ', ''), name)
    # Collapse multiple spaces
    name = re.sub(r' +', ' ', name).strip()
    if expand_abbr:
        name = _ABBR_RE.sub(lambda m: ABBR_MAP[m.group(1).lower()], name)
    return name


def fuzzy_match(a: str, b: str) -> bool:
    """True if two institution names are fuzzy-equivalent."""
    na, nb = normalize(a, expand_abbr=False), normalize(b, expand_abbr=False)
    if na in nb or nb in na:
        return True
    if fuzz.token_sort_ratio(na, nb) >= FUZZY_THRESHOLD:
        return True
    # Try abbreviation expansion only when sides are asymmetric:
    # one has the short form, the other has the full name.
    # Avoids "NIT Durgapur" vs "NIT Agartala" false match (both expand, no new signal).
    nae = normalize(a, expand_abbr=True)
    nbe = normalize(b, expand_abbr=True)
    if (nae != na) != (nbe != nb):  # exactly one side was expanded
        return fuzz.token_sort_ratio(nae, nbe) >= FUZZY_THRESHOLD
    return False


def find_missing(list_a: list, list_b: list) -> list:
    """Return items from list_a that have no fuzzy match in list_b."""
    missing = []
    for a in list_a:
        if not any(fuzzy_match(a, b) for b in list_b):
            missing.append(a)
    return missing


def compare_institutions(scopus_insts: list, nirf_insts: list) -> dict:
    """Compare two institution lists and return comparison metrics."""
    missing_in_scopus = find_missing(nirf_insts, scopus_insts)
    missing_in_nirf = find_missing(scopus_insts, nirf_insts)

    matched = not missing_in_scopus and not missing_in_nirf

    return {
        'scopus_count': len(scopus_insts),
        'nirf_count': len(nirf_insts),
        'scopus_institutions': ' | '.join(scopus_insts) if scopus_insts else '',
        'nirf_institutions': ' | '.join(nirf_insts) if nirf_insts else '',
        'match_status': 'Matched' if matched else 'Mismatch',
        'missing_in_scopus': ' | '.join(missing_in_scopus) if missing_in_scopus else '',
        'missing_in_nirf': ' | '.join(missing_in_nirf) if missing_in_nirf else '',
    }


def main():
    print("Loading datasets...")
    scopus = pd.read_csv('data/scopus_extract.csv')
    nirf = pd.read_excel('data/NIRF_data_withAff&aishe (1).xlsx', sheet_name='Sheet1')

    print(f"  Scopus rows: {len(scopus)}")
    print(f"  NIRF rows:   {len(nirf)}")

    nirf_inst_cols = [c for c in nirf.columns if c.startswith('IrInstituteid')]

    # Step 1: Filter Scopus to rows that have at least one Indian affiliation
    india_mask = scopus['Affiliations'].fillna('').apply(
        lambda x: bool(INDIA_RE.search(x))
    )
    scopus_india = scopus[india_mask].copy()
    print(f"  Scopus rows with at least one Indian affiliation: {len(scopus_india)}")

    # Step 2: Find EIDs present in both filtered Scopus and NIRF
    nirf_eids = set(nirf['EID'])
    both_mask = scopus_india['EID'].isin(nirf_eids)
    scopus_both = scopus_india[both_mask].copy()
    print(f"  EIDs in both Scopus (India affiliation) and NIRF: {len(scopus_both)}")

    # Build NIRF lookup by EID
    nirf_lookup = {}
    for _, row in nirf.iterrows():
        nirf_lookup[row['EID']] = extract_nirf_institutions(row, nirf_inst_cols)

    # Step 3: Process each EID
    records = []
    for _, row in scopus_both.iterrows():
        eid = row['EID']
        scopus_insts = extract_scopus_institutions(row.get('Affiliations', ''))
        nirf_insts = nirf_lookup.get(eid, [])

        result = compare_institutions(scopus_insts, nirf_insts)
        result['EID'] = eid
        records.append(result)

    out = pd.DataFrame(records, columns=[
        'EID', 'scopus_count', 'nirf_count',
        'scopus_institutions', 'nirf_institutions',
        'match_status', 'missing_in_scopus', 'missing_in_nirf'
    ])
    out['count_equal'] = out.apply(
        lambda r: 'Yes' if r['scopus_count'] == r['nirf_count'] else 'No', axis=1
    )

    # Summary stats
    total = len(out)
    matched = (out['match_status'] == 'Matched').sum()
    mismatch = (out['match_status'] == 'Mismatch').sum()
    print(f"\nResults:")
    print(f"  Total EIDs compared: {total}")
    print(f"  Matched:  {matched} ({matched/total*100:.1f}%)")
    print(f"  Mismatch: {mismatch} ({mismatch/total*100:.1f}%)")

    out_path = 'data/scopus_nirf_institution_comparison.csv'
    out.to_csv(out_path, index=False)
    print(f"\nSaved -> {out_path}")

    print("\nSample mismatches (first 5):")
    sample = out[out['match_status'] == 'Mismatch'].head(5)
    for _, r in sample.iterrows():
        print(f"  EID: {r['EID']}")
        print(f"    Scopus ({r['scopus_count']}): {r['scopus_institutions']}")
        print(f"    NIRF   ({r['nirf_count']}): {r['nirf_institutions']}")
        if r['missing_in_scopus']:
            print(f"    Missing in Scopus: {r['missing_in_scopus']}")
        if r['missing_in_nirf']:
            print(f"    Missing in NIRF:   {r['missing_in_nirf']}")
        print()


if __name__ == '__main__':
    main()
