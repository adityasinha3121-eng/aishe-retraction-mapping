# AISHE Retraction Mapping: Multi-Dataset Institution Reconciliation

**A comprehensive data engineering pipeline to map retracted research papers to Indian institutions and their AISHE codes across 5 heterogeneous datasets.**

---

## 📋 Project Overview

This project reconciles retracted academic papers with Indian research institutions using intelligent multi-level data mapping and fuzzy string matching. The pipeline integrates data from 5 authoritative sources and successfully maps 6,745 institution pairs with their corresponding AISHE (All India Survey on Higher Education) codes.

**Key Achievement:** Processed 12,700+ Indian institutions, matched 6,745 across Scopus and NIRF datasets using fuzzy matching, and automated AISHE code extraction.

---

## 🎯 Problem Statement

Indian research institutions appear under different naming conventions across multiple academic databases:
- Scopus: "IIT Bombay"
- NIRF: "Indian Institute of Technology Bombay"
- AISHE: "IIT-B"

**Challenge:** Automatically reconcile these inconsistent names to create a unified, enriched dataset linking retracted papers → institutions → AISHE codes.

---

## 🏗️ Architecture & Data Flow
┌─────────────────────────────────────────────────────────────────┐
│                    DATA INGESTION LAYER                         │
├─────────────────────────────────────────────────────────────────┤
│  Retraction Watch        Scopus Database      ROR Registry       │
│  (API + Dump File)       (Licensed)           (Open Data)        │
│         │                     │                    │             │
│         └─────────────────────┼────────────────────┘             │
│                               │                                 │
│                        Extract via Python                       │
│                                │                                 │
├─────────────────────────────────────────────────────────────────┤
│                    DATA PROCESSING LAYER                         │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  1. Data Cleaning & Standardization (Pandas)                    │
│     - Remove duplicates, handle missing values                  │
│     - Normalize institution names                               │
│                                                                  │
│  2. Multi-Level Mapping                                          │
│     - Link via DOI ID → Retraction Watch to Scopus             │
│     - Link via Scopus ID → Scopus to ROR Registry              │
│     - Link via ROR ID → ROR to AISHE Dataset                   │
│                                                                  │
│  3. Fuzzy Matching (RapidFuzz)                                   │
│     - Reconcile Scopus ↔ NIRF institution names                │
│     - Multi-pass matching algorithm                             │
│     - Flag mismatches for manual review                         │
│                                                                  │
│  4. AISHE Code Extraction & Enrichment                          │
│     - Append AISHE codes to matched institutions                │
│     - Add match status (Matched / Mismatch)                     │
│                                                                  │
├─────────────────────────────────────────────────────────────────┤
│                    DATA OUTPUT LAYER                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  final_output.csv                                               │
│  ├── 6,500+ institutions with AISHE codes                       │
│  ├── DOI linkage for traceability                               │
│  └── Ready for downstream analysis                              │
│                                                                  │
│  scopus_nirf_comparison.csv                                     │
│  ├── 6,745 matched institution pairs                            │
│  ├── Match status flags                                         │
│  └── Cross-validation results                                   │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘

---

## 📊 Project Statistics

| Metric | Value |
|--------|-------|
| **Datasets Integrated** | 5 (Retraction Watch, Scopus, ROR, AISHE, NIRF) |
| **Bridge Keys Used** | 3 (DOI ID, Scopus ID, ROR ID) |
| **Indian Institutions Processed** | 12,700+ |
| **Successfully Matched Pairs** | 6,745 |
| **Match Success Rate** | ~53% |
| **Unique Research Papers** | 3,000+ retracted papers |

---

## 🛠️ Tech Stack

### Core Technologies
- **Python 3.8+** — Data processing and orchestration
- **Pandas** — Data manipulation and cleaning
- **RapidFuzz** — Fuzzy string matching (faster than FuzzyWuzzy)
- **REST API** — Retraction Watch data ingestion

### Data Sources
- **Retraction Watch** — Retracted papers database (API + bulk dump)
- **Scopus** — Scientific publication and citation index (licensed)
- **ROR (Research Organization Registry)** — Global open research institution directory
- **AISHE** — All India Survey on Higher Education (government dataset)
- **NIRF** — National Institutional Ranking Framework (government dataset)

---

## 📁 Project Structure
aishe-retraction-mapping/
│
├── README.md
├── requirements.txt
├── expand_institutions.py
│
└── output/
├── final_output.csv
└── scopus_nirf_comparison.csv

---

## 🚀 How to Run

### Prerequisites
```bash
python --version  # Python 3.8 or higher
pip install -r requirements.txt
```

### Installation
```bash
git clone https://github.com/YourUsername/aishe-retraction-mapping.git
cd aishe-retraction-mapping
pip install -r requirements.txt
python expand_institutions.py
```

---

## 📈 Key Features

1. **Multi-Source Data Integration** — Combines 5 different data sources with different schemas
2. **Intelligent Fuzzy Matching** — RapidFuzz library with two-pass matching algorithm
3. **Multi-Level Entity Resolution** — Resolves institutions across 3 identifier systems (DOI, Scopus ID, ROR ID)
4. **Data Quality Assurance** — Cross-validates results and flags mismatches for manual review
5. **Enriched Output** — Final CSV includes original affiliations + extracted institutions + AISHE codes

---

## 🔍 Example Output

**Input:** Scopus paper with affiliation "IIT Bombay, Department of Computer Science, Mumbai"

**Output:**
```csv
EID,rw_id,doi,extracted_scopus_institution,extracted_nirf_institution,aishe_code,match_status
2-s2.0-85136132026,RW-12345,10.xxxx/yyyy,IIT Bombay,Indian Institute of Technology Bombay,C-13201,Matched
```

---

## 🎓 About This Project

**Developed at:** INFLIBNET Centre, Gandhinagar  
**Organization:** Information & Library Network Centre (UGC, Ministry of Education, Govt. of India)  
**Focus Area:** Data Engineering & Academic Data Integration  

This project demonstrates ETL pipeline design, fuzzy matching, data validation, and producing publication-ready datasets.

---

## 📚 References

- [Retraction Watch Database](https://retractionwatch.com/)
- [Scopus](https://www.scopus.com/)
- [ROR Registry](https://ror.org/)
- [AISHE Survey](https://aishe.gov.in/)
- [NIRF Rankings](https://www.nirfindia.org/)
- [RapidFuzz Documentation](https://rapidfuzz.readthedocs.io/)

---

**Status:** Active Development  
**Last Updated:** June 2026  
**Version:** 1.0
