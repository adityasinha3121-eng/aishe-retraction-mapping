"""
Build a structured institution comparison file.

Column structure (one row per institution, max of Scopus/NIRF count per EID):
  EID | rw_id | raw_scopus_affiliation | raw_nirf_affiliation |
  extracted_scopus_institution | extracted_nirf_institution | inst_matched

Row logic per EID:
  - rows = max(scopus_inst_count, nirf_inst_count)
  - row i gets scopus institution i (blank if i >= scopus count)
  - row i gets nirf institution i   (blank if i >= nirf count)
  - inst_matched: Yes if both cells non-blank and fuzzy match, No otherwise

Input:  data/scopus_nirf_institution_comparison.csv
        data/scopus_extract.csv
        data/NIRF_data_withAff&aishe (1).xlsx  (Sheet1)
        data/rw_scopus_merged.csv

Output: data/scopus_nirf_rw_institution_expanded.csv
"""

import re
import pandas as pd
from extract_scopus_institutions import (
    _extract_institution_from_tokens, INDIA_RE, fuzzy_match
)


def parse_indian_segments(raw: str) -> list:
    """
    Return list of (raw_segment, extracted_institution) for Indian segments only.
    Deduplicates by institution name.
    """
    if not isinstance(raw, str) or not raw.strip():
        return []
    raw = re.sub(r'&\s*amp\s*;', '&', raw)
    results = []
    seen = set()
    for seg in [s.strip() for s in raw.split(';') if s.strip()]:
        if not INDIA_RE.search(seg):
            continue
        tokens = [t.strip() for t in seg.split(',')]
        inst = _extract_institution_from_tokens(tokens)
        if inst and inst not in seen:
            seen.add(inst)
            results.append((seg, inst))
    return results


def parse_nirf_institutions(row, inst_cols: list) -> list:
    """
    Return list of (raw_code_name, clean_name) from NIRF IrInstituteid columns.
    """
    pairs = []
    for c in inst_cols:
        val = row[c]
        if pd.isna(val):
            continue
        val = str(val).strip()
        name = val.split('|', 1)[1].strip() if '|' in val else val
        name = name.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        pairs.append((val, name))
    return pairs


def main():
    print("Loading datasets...")
    comp   = pd.read_csv('data/scopus_nirf_institution_comparison.csv')
    scopus = pd.read_csv('data/scopus_extract.csv')
    nirf   = pd.read_excel('data/NIRF_data_withAff&aishe (1).xlsx', sheet_name='Sheet1')
    rw     = pd.read_csv('data/rw_scopus_merged.csv')

    print(f"  Comparison rows : {len(comp)}")
    print(f"  Scopus rows     : {len(scopus)}")
    print(f"  NIRF rows       : {len(nirf)}")
    print(f"  RW-Scopus rows  : {len(rw)}")

    inst_cols = [c for c in nirf.columns if c.startswith('IrInstituteid')]

    # Deduplicate NIRF on EID
    nirf = nirf.drop_duplicates(subset='EID', keep='first')
    print(f"  NIRF rows after dedup: {len(nirf)}")

    # Build lookups
    rw_lookup   = rw[rw['rw_id'].notna()].set_index('scopus_id')['rw_id'].to_dict()
    aff_lookup  = scopus.set_index('EID')['Affiliations'].to_dict()
    doi_lookup  = scopus.set_index('EID')['DOI'].to_dict()
    nirf_lookup = nirf.set_index('EID')

    print("Building rows...")
    records = []

    for _, row in comp.iterrows():
        eid   = row['EID']
        rw_id = rw_lookup.get(eid, None)
        doi   = doi_lookup.get(eid, None)

        # Scopus: list of (raw_segment, extracted_institution)
        scopus_pairs = parse_indian_segments(aff_lookup.get(eid, ''))

        # NIRF: list of (raw_code_name, clean_name)
        if eid in nirf_lookup.index:
            nirf_pairs = parse_nirf_institutions(nirf_lookup.loc[eid], inst_cols)
        else:
            nirf_pairs = []

        # Pass 1: pair each Scopus inst with its best fuzzy-matching NIRF inst
        nirf_used = set()
        scopus_unmatched = []  # Scopus insts that found no fuzzy match
        paired_rows = []

        for s_raw, s_name in scopus_pairs:
            best_idx, best_nirf_raw, best_nirf_name = None, '', ''
            for j, (n_raw, n_name) in enumerate(nirf_pairs):
                if j not in nirf_used and fuzzy_match(s_name, n_name):
                    best_idx, best_nirf_raw, best_nirf_name = j, n_raw, n_name
                    break
            if best_idx is not None:
                nirf_used.add(best_idx)
                aishe_code = best_nirf_raw.split('|', 1)[0].strip() if '|' in best_nirf_raw else ''
                paired_rows.append((s_raw, s_name, best_nirf_raw, best_nirf_name, 'Matched', aishe_code))
            else:
                scopus_unmatched.append((s_raw, s_name))

        # Pass 2: pair leftover unmatched Scopus with leftover unmatched NIRF positionally
        nirf_unmatched = [(j, n_raw, n_name) for j, (n_raw, n_name) in enumerate(nirf_pairs) if j not in nirf_used]

        for i, (s_raw, s_name) in enumerate(scopus_unmatched):
            if i < len(nirf_unmatched):
                _, n_raw, n_name = nirf_unmatched[i]
                aishe_code = n_raw.split('|', 1)[0].strip() if '|' in n_raw else ''
                paired_rows.append((s_raw, s_name, n_raw, n_name, 'Mismatch', aishe_code))
            else:
                paired_rows.append((s_raw, s_name, '', '', 'Mismatch', ''))

        # Pass 3: any remaining NIRF insts beyond Scopus count get blank Scopus rows
        for i in range(len(scopus_unmatched), len(nirf_unmatched)):
            _, n_raw, n_name = nirf_unmatched[i]
            aishe_code = n_raw.split('|', 1)[0].strip() if '|' in n_raw else ''
            paired_rows.append(('', '', n_raw, n_name, 'Mismatch', aishe_code))

        if not paired_rows:
            paired_rows = [('', '', '', '', '', '')]

        for s_raw, s_name, n_raw, n_name, row_status, aishe_code in paired_rows:
            records.append({
                'EID':                          eid,
                'rw_id':                        rw_id,
                'doi':                          doi,
                'raw_scopus_affiliation':       s_raw,
                'raw_nirf_affiliation':         n_raw,
                'extracted_scopus_institution': s_name,
                'extracted_nirf_institution':   n_name,
                'aishe_code':                   aishe_code,
                'match_status':                 row_status,
            })

    out = pd.DataFrame(records, columns=[
        'EID', 'rw_id', 'doi',
        'raw_scopus_affiliation', 'raw_nirf_affiliation',
        'extracted_scopus_institution', 'extracted_nirf_institution',
        'aishe_code', 'match_status'
    ])

    out_path = 'data/scopus_nirf_rw_expanded_v5.csv'
    out.to_csv(out_path, index=False)

    print(f"\nSaved -> {out_path}")
    print(f"  Total rows  : {len(out)}")
    print(f"  Unique EIDs : {out['EID'].nunique()}")
    print(f"  With rw_id  : {out[out['rw_id'].notna()]['EID'].nunique()}")

    print("\nSample — EID with 4 Scopus and 3 NIRF institutions (4 rows):")
    sample_eid = '2-s2.0-85136132026'
    cols = ['EID','rw_id','extracted_scopus_institution','extracted_nirf_institution','match_status']
    print(out[out['EID'] == sample_eid][cols].to_string(index=False))


if __name__ == '__main__':
    main()
