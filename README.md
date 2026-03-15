# Bauplan + Recce Demo: Instagram Engagement Segmentation

This repo demonstrates building a data pipeline with [Bauplan](https://www.bauplanlabs.com/) and using [Recce](https://github.com/DataRecce/recce) to compare pipeline changes across branches.

The demo walks through two stages of building an Instagram user engagement segmentation pipeline, each on its own branch:

| Branch | Description |
|--------|-------------|
| `main` | Setup: data ingestion script and lineage tooling |
| `stage-1` | Naive 4-segment engagement pipeline |
| `stage-2` | Adds bot detection as a 5th segment |

## Prerequisites

- [Bauplan CLI](https://docs.bauplanlabs.com/) installed and configured
- Python 3.11+
- A Bauplan account with access to the shared lakehouse

## Setup

### 1. Ingest the source data

The ingestion script imports Instagram engagement data from S3 into the Bauplan lakehouse using the Write-Audit-Publish (WAP) pattern:

```bash
python ingest_instagram_data.py
```

This creates the `bauplan.instagram_engagement_data` table (~1.5M rows, 58 columns) on an isolated branch, validates it's non-empty, and leaves the branch open for inspection. Follow the printed instructions to merge to main.

## Stage 2: Bot Detection

This stage adds bot detection to the engagement segmentation pipeline. Users exhibiting 2+ of 3 bot-like signals are classified as **Bot** before the remaining users are segmented by engagement percentiles.

### Bot detection signals

| Signal | Metric | Threshold |
|--------|--------|-----------|
| High activity rate | (likes + comments) / active minutes | > 95th percentile |
| High DM send ratio | DMs sent / DMs received | > 95th percentile |
| High post frequency | Posts created per week | > 95th percentile |

### Changes from Stage 1

- **`engagement_features`** now computes `activity_rate` and `dm_send_receive_ratio` as additional columns, pulling in `dms_received_per_week` and `average_session_length_minutes` from the source
- **`user_engagement_segments`** classifies bots first, then applies percentile-based segmentation to non-bot users only

### Results

| Segment | Users | Avg Score | Notes |
|---------|------:|----------:|-------|
| Power User | 154,001 | 528.7 | |
| Bot | 9,094 | 513.0 | 69% were previously Power Users |
| Active | 461,696 | 395.5 | |
| Casual | 615,618 | 238.5 | |
| Dormant | 307,487 | 96.1 | |

### Comparing with Recce

Use `bauplan_lineage.json` (current) and `bauplan_lineage_base.json` (stage-1 baseline) to compare column-level lineage changes between stages with Recce.

## Lineage Tools

The `scripts/` directory contains tools for generating and validating column-level lineage metadata:

- `scripts/generate_lineage.py` — Reads pipeline source and calls Claude to extract lineage JSON
- `scripts/validate_lineage.py` — Validates lineage JSON structure and checks against live Bauplan schemas
- `prompts/lineage_prompt.md` — The LLM prompt template used for lineage extraction
