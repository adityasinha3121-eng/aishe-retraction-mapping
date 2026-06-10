"""
Append AISHE codes to the Institution column of retraction_watch_aishe.csv.

Two-pass strategy:
  Pass 1 (DOI-based): match RW OriginalPaperDOI to v5 doi, then for each
    Indian segment in RW Institution, normalize and compare against
    raw_scopus_affiliation for that DOI. If matched, append | aishe_code after India.
  Pass 2 (flat lookup): for any Indian segment still without a code,
    check against the full flat raw_scopus_affiliation -> aishe_code dict.

Input:  data/retraction_watch_aishe.csv
        data/scopus_nirf_rw_expanded_v5.csv

Output: data/retraction_watch_aishe.csv  (overwritten)
"""

import re
import pandas as pd

INDIA_RE = re.compile(r'\bindia\b', re.IGNORECASE)


_PIN_RE  = re.compile(r'\b\d{5,6}\b')   # strip 5/6-digit pincodes
_SPACE_RE = re.compile(r'\s+')


def norm_seg(s: str) -> str:
    """Normalize: strip pincodes, lowercase, collapse spaces, sort comma-tokens."""
    s = _PIN_RE.sub('', s)
    tokens = sorted(
        _SPACE_RE.sub(' ', t).strip().lower()
        for t in s.split(',')
        if _SPACE_RE.sub(' ', t).strip()
    )
    return '|'.join(tokens)


def append_aishe(segment: str, aishe_code: str) -> str:
    """Append | aishe_code after the word 'India' in a segment."""
    return INDIA_RE.sub(lambda m: m.group(0) + ' | ' + aishe_code, segment, count=1)


def main():
    print("Loading datasets...")
    rw  = pd.read_csv('data/retraction_watch_aishe.csv', encoding='utf-8', on_bad_lines='skip')
    exp = pd.read_csv('data/scopus_nirf_rw_expanded_v5.csv')

    print(f"  RW rows      : {len(rw)}")
    print(f"  Expanded rows: {len(exp)}")

    # ── Build DOI-scoped lookup: doi_lower -> {norm_seg -> aishe_code} ──────────
    has_aishe = exp[
        exp['aishe_code'].notna() & (exp['aishe_code'] != '') &
        exp['doi'].notna() &
        exp['raw_scopus_affiliation'].notna()
    ].copy()
    has_aishe['doi_lower'] = has_aishe['doi'].str.strip().str.lower()
    has_aishe['norm']      = has_aishe['raw_scopus_affiliation'].apply(norm_seg)

    doi_map = {}
    for _, row in has_aishe.iterrows():
        d = row['doi_lower']
        if d not in doi_map:
            doi_map[d] = {}
        doi_map[d][row['norm']] = row['aishe_code']

    print(f"  DOIs with AISHE mappings : {len(doi_map)}")

    # ── Build flat fallback lookup: norm_seg -> aishe_code ──────────────────────
    all_aishe = exp[
        exp['aishe_code'].notna() & (exp['aishe_code'] != '') &
        exp['raw_scopus_affiliation'].notna()
    ].copy()
    all_aishe['norm'] = all_aishe['raw_scopus_affiliation'].apply(norm_seg)
    flat_map = dict(zip(all_aishe['norm'], all_aishe['aishe_code']))

    print(f"  Flat affiliation entries : {len(flat_map)}")

    # ── Process RW rows ──────────────────────────────────────────────────────────
    modified = 0
    new_institutions = []

    for _, row in rw.iterrows():
        inst    = str(row['Institution']) if pd.notna(row['Institution']) else ''
        raw_doi = str(row['OriginalPaperDOI']).strip().lower() if pd.notna(row['OriginalPaperDOI']) else ''
        doi_seg_map = doi_map.get(raw_doi, {})

        if not inst:
            new_institutions.append(inst)
            continue

        segments = inst.split(';')
        new_segs = []
        row_modified = False

        for seg in segments:
            seg_stripped = seg.strip()

            # Only process Indian segments not already tagged
            if not INDIA_RE.search(seg_stripped) or '|' in seg_stripped:
                new_segs.append(seg)
                continue

            norm = norm_seg(seg_stripped)
            aishe_code = doi_seg_map.get(norm) or flat_map.get(norm)

            if aishe_code:
                new_seg = append_aishe(seg_stripped, aishe_code)
                new_segs.append(' ' + new_seg)
                row_modified = True
            else:
                new_segs.append(seg)

        new_institutions.append(';'.join(new_segs))
        if row_modified:
            modified += 1

    rw['Institution'] = new_institutions

    out_path = 'data/retraction_watch_aishe.csv'
    rw.to_csv(out_path, index=False, encoding='utf-8')

    print(f"\nSaved -> {out_path}")
    print(f"  Rows modified : {modified}")
    print(f"  Total RW rows : {len(rw)}")

    # Sample
    print("\nSample modified segments:")
    count = 0
    for _, row in rw.iterrows():
        inst = str(row['Institution'])
        if '|' in inst and INDIA_RE.search(inst):
            for seg in inst.split(';'):
                if '|' in seg and INDIA_RE.search(seg):
                    print(' ', seg.strip())
                    count += 1
                    break
        if count >= 3:
            break


if __name__ == '__main__':
    main()
