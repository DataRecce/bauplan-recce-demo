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

## Stage 1: Engagement Segmentation Pipeline

This stage adds a two-model pipeline that segments Instagram users by engagement level:

```
[instagram_engagement_data] → [engagement_features] → [user_engagement_segments]
```

- **`engagement_features`** — Computes a composite engagement score from activity, interaction, and reach signals
- **`user_engagement_segments`** — Classifies users into 4 segments by percentile thresholds:
  - **Power User** (top 10%), **Active** (next 30%), **Casual** (next 40%), **Dormant** (bottom 20%)

### Run the pipeline

```bash
cd engagement-pipeline
bauplan checkout -b <username>.engagement-segments
bauplan run --ref <username>.engagement-segments
```

### Results

| Segment | Users | Avg Score | Avg Daily Minutes |
|---------|------:|----------:|------------------:|
| Power User | 154,947 | 532.1 | 374.5 min |
| Active | 464,331 | 397.3 | 273.4 min |
| Casual | 619,346 | 239.5 | 153.1 min |
| Dormant | 309,272 | 96.4 | 37.4 min |

---

## Prompt: Stage 2

> We want to detect bots as an additional segment. Use these bot signals:
> - Abnormally high activity rate (likes + comments per minute of active time)
> - Very high DM send-to-receive ratio
> - Extremely high posts per week relative to session length
>
> Flag users meeting 2+ of 3 signals as Bot before applying the engagement percentile segmentation.

## Lineage Tools

The `scripts/` directory contains tools for generating and validating column-level lineage metadata:

- `scripts/generate_lineage.py` — Reads pipeline source and calls Claude to extract lineage JSON
- `scripts/validate_lineage.py` — Validates lineage JSON structure and checks against live Bauplan schemas
- `prompts/lineage_prompt.md` — The LLM prompt template used for lineage extraction
