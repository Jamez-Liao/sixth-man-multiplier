# Data Pipeline

## Overview

The reproducible workflow is:

Organizer-provided event data
→ possession and lineup reconstruction
→ reserve-game identification
→ player ON/OFF classification
→ Basic two-way ON/OFF
→ Same-Four matching
→ contextual models
→ bootstrap and evidence checks
→ aggregate dashboard outputs
→ Candidate Board

Raw competition data and possession-level derived files are intentionally not committed to this repository.

## Private analysis inputs

The two-way analysis expects the validated private handoff package containing the upstream P1, P2 and P3 materials used by the team.

Key private inputs include:

- possession-level scoring and eligibility records
- possession lineup exposure
- reserve-appearance player-game records
- Basic screening results
- original advanced-analysis reference outputs

These files are excluded from GitHub.

## Analysis code

The `analysis/` directory contains the reproducible two-way analysis source:

- `analyze_two_way.py` — main entry point
- `possession_io.py` — private package and possession loading
- `same_four.py` — Same-Four matching logic
- `reconcile.py` — Basic and advanced reconciliation
- `two_way_evidence.py` — two-way evidence construction
- `verification.py` — independent validation checks
- `handoff.py` — output tables and dashboard handoff
- `reporting.py` — methodology and validation reporting

## Running the analysis

Install the analysis dependencies:

```bash
python -m pip install -r requirements-analysis.txt
```

Run:

```bash
python analysis/analyze_two_way.py --package PATH_TO_PRIVATE_HANDOFF_PACKAGE.zip --output two_way_analysis_outputs --workers 2
```

The output directory must not already exist.

The script validates the source package, reproduces the supplied offensive analysis, constructs the defensive perspective, recomputes two-way estimates, applies uncertainty and evidence checks, and writes aggregate release tables.

## Dashboard build

The dashboard source lives in:

- `ui/`
- `build_dashboard.py`
- `app.py`

With approved aggregate analysis exports available locally, rebuild the offline board with:

```bash
python build_dashboard.py
```

The same board can be served through Streamlit:

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

## Repository boundary

This repository intentionally excludes:

- organizer-provided raw data
- possession-level derived data
- event-to-possession mappings
- player-possession status files
- private handoff archives
- aggregate release CSV/JSON files unless explicitly authorized
- private validation packages

The committed repository contains source code and documentation needed to explain and reproduce the workflow when the authorized private inputs are available.

