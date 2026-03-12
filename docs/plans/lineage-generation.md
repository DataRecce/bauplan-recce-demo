# Lineage Generation Plan

> **For Claude:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate `bauplan_lineage.json` from bauplan Python pipeline source files, in the format Recce's BauplanAdapter expects.

**Architecture:** An LLM reads the pipeline's Python source files and produces a JSON file describing the DAG: source tables, model tables, parent relationships, column-level lineage with transformation types. A validation script checks the JSON against the actual bauplan table schemas.

**Tech Stack:** Python, bauplan SDK (for validation), LLM (Claude) for generation

**Prerequisite:** The demo pipeline must be built and merged to main first. This plan runs after the pipeline exists.

---

## Context: The Lineage Format

Recce's BauplanAdapter reads a `bauplan_lineage.json` file. The format maps to Recce's internal types (`CllNode`, `CllColumn`, `CllColumnDep`).

```json
{
  "nodes": {
    "model.<project>.<model_name>": {
      "name": "<table_name_in_sql>",
      "resource_type": "model",
      "package_name": "<project_name>",
      "checksum": "<sha256 of source file>",
      "raw_code": "<full function source>",
      "columns": {
        "<column_name>": {
          "type": "<arrow/sql type>",
          "transformation_type": "passthrough|renamed|derived|source|unknown",
          "depends_on": [
            {"node": "<parent_node_id>", "column": "<parent_column_name>"}
          ]
        }
      }
    }
  },
  "sources": {
    "source.<project>.<table_name>": {
      "name": "<table_name_in_sql>",
      "resource_type": "source",
      "columns": {
        "<column_name>": {"type": "<type>"}
      }
    }
  },
  "parent_map": {
    "model.<project>.<model_name>": ["source.<project>.<parent_table>"]
  }
}
```

**Key fields:**
- `name`: must match the table name exactly as used in bauplan SQL queries
- `checksum`: SHA-256 of the Python source file (for change detection between branches)
- `transformation_type`: one of `source` (raw data), `passthrough` (column copied as-is), `renamed` (column renamed), `derived` (computed from other columns), `unknown`
- `depends_on`: which input columns feed into this output column
- `parent_map`: table-level dependencies (which models read from which sources/models)

---

## Context: How Bauplan Pipelines Declare Dependencies

```python
@bauplan.model()
@bauplan.python('3.11', pip={'pandas': '2.0.0'})
def stg_users(
    raw_data=bauplan.Model('instagram_engagement_data', columns=['user_id', 'likes', 'shares']),
):
    df = raw_data.to_pandas()
    df['engagement_score'] = df['likes'] + df['shares']
    return df
```

From this source:
- **Table-level lineage:** `stg_users` depends on `instagram_engagement_data` (from `bauplan.Model()` arg)
- **Column-level (input):** uses `user_id`, `likes`, `shares` (from `columns=[...]` parameter)
- **Column-level (output):** produces `user_id` (passthrough), `likes` (passthrough), `shares` (passthrough), `engagement_score` (derived from `likes` + `shares`)

---

## File Structure

| File | Action | Responsibility |
|---|---|---|
| `scripts/generate_lineage.py` | Create | Reads pipeline source, calls LLM, writes JSON |
| `scripts/validate_lineage.py` | Create | Checks lineage JSON against bauplan table schemas |
| `prompts/lineage_prompt.md` | Create | The LLM prompt template |
| `bauplan_lineage.json` | Generated | Output consumed by Recce |

---

## Chunk 1: LLM Prompt

### Task 1: Write the lineage generation prompt

**Files:**
- Create: `prompts/lineage_prompt.md`

- [ ] **Step 1: Write the prompt template**

```markdown
# prompts/lineage_prompt.md

You are analyzing a bauplan data pipeline to extract lineage metadata for Recce.

Read the Python source files below. For each `@bauplan.model()` function, extract:

1. **Table-level lineage**: which tables does it read from? (from `bauplan.Model('table_name')` arguments)
2. **Output columns**: what columns does the function return? (from the transformation logic and return statement)
3. **Column-level lineage**: for each output column, which input columns does it depend on?
4. **Transformation type**: is each output column `passthrough` (copied as-is), `renamed`, `derived` (computed), or `unknown`?

Also identify source tables — tables referenced by `bauplan.Model()` that are NOT defined as `@bauplan.model()` functions in the source. These are raw data sources.

Output format (JSON):

<format>
{format_json_here}
</format>

Rules:
- `name` must be the function name (which becomes the bauplan table name)
- `checksum` must be the SHA-256 hash of the function's source code (provided below each function)
- For `transformation_type`:
  - `passthrough`: column is selected without modification (e.g., `df['col']` or `df[['col1', 'col2']]`)
  - `renamed`: column is renamed (e.g., `df.rename(columns={'old': 'new'})`)
  - `derived`: column is computed (e.g., `df['new'] = df['a'] + df['b']`)
  - `unknown`: transformation is too complex to determine
- For `depends_on`: list ALL input columns that contribute to the output column
- Node IDs use the format `model.<project>.<name>` or `source.<project>.<name>`

Source files:

{source_files}
```

- [ ] **Step 2: Commit**

```bash
git add prompts/lineage_prompt.md
git commit -m "feat: add lineage generation prompt template"
```

---

## Chunk 2: Generation Script

### Task 2: Write the generation script

**Files:**
- Create: `scripts/generate_lineage.py`

- [ ] **Step 1: Write the script**

The script:
1. Reads all `.py` files in the pipeline directory (`models.py` or `models/`)
2. For each file, extracts the source code and computes SHA-256
3. Fills in the prompt template with the source code
4. Calls Claude API to generate the lineage JSON
5. Writes `bauplan_lineage.json`

```python
#!/usr/bin/env python3
"""Generate bauplan_lineage.json from pipeline Python source files."""

import hashlib
import json
import sys
from pathlib import Path

import anthropic


def read_source_files(pipeline_dir: Path) -> list[dict]:
    """Read all Python files and compute checksums."""
    files = []
    for py_file in sorted(pipeline_dir.glob("**/*.py")):
        if py_file.name.startswith("__"):
            continue
        source = py_file.read_text()
        checksum = hashlib.sha256(source.encode()).hexdigest()
        files.append({
            "path": str(py_file.relative_to(pipeline_dir)),
            "source": source,
            "checksum": checksum,
        })
    return files


def build_prompt(source_files: list[dict], project_name: str) -> str:
    """Build the LLM prompt from template and source files."""
    prompt_template = Path("prompts/lineage_prompt.md").read_text()

    # Build source section
    source_section = ""
    for f in source_files:
        source_section += f"\n### {f['path']} (SHA-256: {f['checksum']})\n\n```python\n{f['source']}\n```\n\n"

    # Fill template
    format_json = json.dumps({
        "nodes": {"model.<project>.<name>": {"...": "see format spec"}},
        "sources": {"source.<project>.<name>": {"...": "see format spec"}},
        "parent_map": {"model.<project>.<name>": ["source.<project>.<parent>"]}
    }, indent=2)

    prompt = prompt_template.replace("{source_files}", source_section)
    prompt = prompt.replace("{format_json_here}", format_json)
    prompt = prompt.replace("<project>", project_name)
    return prompt


def generate_lineage(pipeline_dir: str, project_name: str, output: str):
    """Main generation flow."""
    pipeline_path = Path(pipeline_dir)
    source_files = read_source_files(pipeline_path)

    if not source_files:
        print(f"No Python files found in {pipeline_dir}")
        sys.exit(1)

    print(f"Found {len(source_files)} source files:")
    for f in source_files:
        print(f"  {f['path']} ({f['checksum'][:12]}...)")

    prompt = build_prompt(source_files, project_name)

    client = anthropic.Anthropic()
    message = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    # Extract JSON from response
    response_text = message.content[0].text
    # Find JSON block in response
    if "```json" in response_text:
        json_str = response_text.split("```json")[1].split("```")[0].strip()
    elif "```" in response_text:
        json_str = response_text.split("```")[1].split("```")[0].strip()
    else:
        json_str = response_text.strip()

    lineage = json.loads(json_str)

    output_path = Path(output)
    output_path.write_text(json.dumps(lineage, indent=2))
    print(f"\nLineage written to {output_path}")
    print(f"  Nodes: {len(lineage.get('nodes', {}))}")
    print(f"  Sources: {len(lineage.get('sources', {}))}")
    print(f"  Parent map entries: {len(lineage.get('parent_map', {}))}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generate bauplan lineage JSON")
    parser.add_argument("pipeline_dir", help="Path to bauplan pipeline directory")
    parser.add_argument("--project", default="demo", help="Project name for node IDs")
    parser.add_argument("--output", default="bauplan_lineage.json", help="Output file path")
    args = parser.parse_args()
    generate_lineage(args.pipeline_dir, args.project, args.output)
```

- [ ] **Step 2: Commit**

```bash
git add scripts/generate_lineage.py
git commit -m "feat: add lineage generation script using Claude API"
```

---

## Chunk 3: Validation Script

### Task 3: Write the validation script

**Files:**
- Create: `scripts/validate_lineage.py`

- [ ] **Step 1: Write the validation script**

The script checks that the generated lineage JSON is:
1. **Structurally valid** — correct format, required fields present
2. **Consistent with bauplan** — table names and columns match actual bauplan schemas
3. **Internally consistent** — parent_map references valid node IDs, depends_on references valid columns

```python
#!/usr/bin/env python3
"""Validate bauplan_lineage.json against bauplan table schemas."""

import json
import sys
from pathlib import Path


def validate_structure(lineage: dict) -> list[str]:
    """Check JSON structure has required fields."""
    errors = []

    for section in ["nodes", "sources", "parent_map"]:
        if section not in lineage:
            errors.append(f"Missing top-level key: {section}")

    all_node_ids = set(lineage.get("nodes", {}).keys()) | set(lineage.get("sources", {}).keys())

    for node_id, node in lineage.get("nodes", {}).items():
        if "name" not in node:
            errors.append(f"{node_id}: missing 'name'")
        if "resource_type" not in node:
            errors.append(f"{node_id}: missing 'resource_type'")
        if "columns" not in node:
            errors.append(f"{node_id}: missing 'columns'")
        if "checksum" not in node:
            errors.append(f"{node_id}: missing 'checksum'")

        for col_name, col in node.get("columns", {}).items():
            if "type" not in col:
                errors.append(f"{node_id}.{col_name}: missing 'type'")
            if "transformation_type" in col:
                valid_types = {"source", "passthrough", "renamed", "derived", "unknown"}
                if col["transformation_type"] not in valid_types:
                    errors.append(f"{node_id}.{col_name}: invalid transformation_type '{col['transformation_type']}'")
            for dep in col.get("depends_on", []):
                if "node" not in dep or "column" not in dep:
                    errors.append(f"{node_id}.{col_name}: depends_on entry missing 'node' or 'column'")
                elif dep["node"] not in all_node_ids:
                    errors.append(f"{node_id}.{col_name}: depends_on references unknown node '{dep['node']}'")

    for node_id, parents in lineage.get("parent_map", {}).items():
        if node_id not in all_node_ids:
            errors.append(f"parent_map references unknown node: {node_id}")
        for parent in parents:
            if parent not in all_node_ids:
                errors.append(f"parent_map: {node_id} references unknown parent '{parent}'")

    return errors


def validate_against_bauplan(lineage: dict, branch: str) -> list[str]:
    """Check that table names and columns match actual bauplan schemas."""
    errors = []
    warnings = []

    try:
        import bauplan
        client = bauplan.Client()
    except Exception as e:
        return [f"Cannot connect to bauplan: {e}"]

    all_nodes = {**lineage.get("sources", {}), **lineage.get("nodes", {})}

    for node_id, node in all_nodes.items():
        table_name = node.get("name")
        if not table_name:
            continue

        try:
            # Query table schema
            df = client.query(
                query=f"SELECT * FROM {table_name} LIMIT 0",
                ref=branch,
            ).to_pandas()
            actual_columns = set(df.columns)
            declared_columns = set(node.get("columns", {}).keys())

            missing = actual_columns - declared_columns
            extra = declared_columns - actual_columns

            if missing:
                warnings.append(f"{node_id}: columns in bauplan but not in lineage: {missing}")
            if extra:
                errors.append(f"{node_id}: columns in lineage but not in bauplan: {extra}")

        except Exception as e:
            errors.append(f"{node_id}: cannot query table '{table_name}' on branch '{branch}': {e}")

    return errors + [f"WARNING: {w}" for w in warnings]


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Validate bauplan lineage JSON")
    parser.add_argument("lineage_file", help="Path to bauplan_lineage.json")
    parser.add_argument("--branch", default="main", help="Bauplan branch to validate against")
    parser.add_argument("--skip-bauplan", action="store_true", help="Skip bauplan schema validation")
    args = parser.parse_args()

    lineage = json.loads(Path(args.lineage_file).read_text())

    print(f"Validating {args.lineage_file}...")
    print(f"  Nodes: {len(lineage.get('nodes', {}))}")
    print(f"  Sources: {len(lineage.get('sources', {}))}")
    print()

    # Structure validation
    print("=== Structure validation ===")
    errors = validate_structure(lineage)
    if errors:
        for e in errors:
            print(f"  ERROR: {e}")
    else:
        print("  All checks passed.")

    # Bauplan schema validation
    if not args.skip_bauplan:
        print(f"\n=== Bauplan schema validation (branch: {args.branch}) ===")
        schema_errors = validate_against_bauplan(lineage, args.branch)
        if schema_errors:
            for e in schema_errors:
                print(f"  {e}")
        else:
            print("  All tables and columns match.")
        errors.extend([e for e in schema_errors if not e.startswith("WARNING")])

    # Summary
    print(f"\n{'PASSED' if not errors else 'FAILED'}: {len(errors)} errors")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Commit**

```bash
git add scripts/validate_lineage.py
git commit -m "feat: add lineage validation script"
```

---

## Chunk 4: End-to-End Validation

### Task 4: Generate and validate lineage for the demo pipeline

**Prerequisite:** Demo pipeline must be built and merged to main.

- [ ] **Step 1: Verify the pipeline source exists**

```bash
ls models.py  # or wherever the pipeline code lives
```

**Paste the output** — should show the bauplan model files.

- [ ] **Step 2: Run the generation script**

```bash
python scripts/generate_lineage.py . --project demo --output bauplan_lineage.json
```

Expected output:
```
Found N source files:
  models.py (abc123def456...)

Lineage written to bauplan_lineage.json
  Nodes: <number>
  Sources: <number>
  Parent map entries: <number>
```

**Paste the output.**

- [ ] **Step 3: Inspect the generated JSON**

```bash
cat bauplan_lineage.json | python -m json.tool
```

Manually verify:
- Source table `instagram_engagement_data` is listed in `sources`
- All model functions are listed in `nodes`
- `parent_map` connects models to their inputs
- Column types look reasonable
- `transformation_type` makes sense (passthrough for copied columns, derived for computed)

**Paste the JSON and any observations.**

- [ ] **Step 4: Run structural validation**

```bash
python scripts/validate_lineage.py bauplan_lineage.json --skip-bauplan
```

Expected: `PASSED: 0 errors`. **Paste the output.** If errors, fix the generation prompt and re-run Step 2.

- [ ] **Step 5: Run full validation against bauplan**

```bash
python scripts/validate_lineage.py bauplan_lineage.json --branch main
```

Expected: `PASSED: 0 errors` (warnings about missing columns are OK — lineage may not declare every column). **Paste the output.** If column mismatch errors, either:
- Fix the lineage JSON manually, or
- Adjust the generation prompt to be more thorough

- [ ] **Step 6: Generate lineage for the dev branch**

If the dev branch has different pipeline code (e.g., the "exclude lurkers" change), generate a second lineage file:

```bash
# Check out the dev branch code (or read from bauplan)
python scripts/generate_lineage.py . --project demo --output bauplan_lineage_dev.json
```

The dev lineage should have different checksums for modified models.

- [ ] **Step 7: Validate the dev lineage**

```bash
python scripts/validate_lineage.py bauplan_lineage_dev.json --branch <username>.dev
```

**Paste the output.**

- [ ] **Step 8: Verify change detection works**

Compare the two lineage files — modified models should have different checksums:

```bash
python -c "
import json
base = json.load(open('bauplan_lineage.json'))
dev = json.load(open('bauplan_lineage_dev.json'))
for node_id in base.get('nodes', {}):
    base_checksum = base['nodes'][node_id].get('checksum', '')
    dev_node = dev.get('nodes', {}).get(node_id, {})
    dev_checksum = dev_node.get('checksum', '')
    status = 'CHANGED' if base_checksum != dev_checksum else 'unchanged'
    print(f'  {node_id}: {status}')
"
```

Expected: the model with the "exclude lurkers" filter shows as `CHANGED`, other models show `unchanged`. **Paste the output.**

- [ ] **Step 9: Commit lineage files**

```bash
git add bauplan_lineage.json scripts/ prompts/
git commit -m "feat: generate and validate lineage for demo pipeline"
```

---

## Chunk 5: Integration with Recce

### Task 5: Test lineage renders in Recce

**Prerequisite:** BauplanAdapter must be implemented (see `~/git/recce/docs/plans/bauplan-adapter.md`).

- [ ] **Step 1: Start Recce with generated lineage**

```bash
cd ~/git/recce
uv run recce server \
  --bauplan \
  --bauplan-refs "main:<username>.dev" \
  --bauplan-lineage ~/git/bauplan-recce/bauplan_lineage.json
```

- [ ] **Step 2: Verify lineage graph in Recce UI**

Open the Recce UI. The lineage graph should show:
- Source table(s) as source nodes
- Model tables as model nodes
- Edges connecting parents to children
- Modified models highlighted (different checksum between branches)

**Describe what you see.** If nodes are missing or edges are wrong, check node IDs in the lineage JSON match what the adapter expects.

- [ ] **Step 3: Run diffs and verify data matches**

- Row count diff: numbers should match what `bauplan table get` shows
- Profile diff: column statistics should be reasonable
- Query diff: `SELECT * FROM <table> LIMIT 10` should return real data

**Paste results for at least one diff.**

- [ ] **Step 4: Document any issues**

If the lineage doesn't render correctly or diffs fail, document:
- What the expected behavior was
- What actually happened
- The error message or screenshot
- Whether the issue is in the lineage JSON or the adapter

---

## Notes

**Iterating on the prompt:** The generation prompt will likely need 2-3 iterations. Common issues:
- LLM misses columns that are added during transformation (not in `columns=[]` parameter)
- LLM gets transformation_type wrong for complex pandas operations
- LLM uses wrong table name format (missing namespace)

Fix by adjusting the prompt and re-running. The validation script catches these issues.

**Manual fallback:** If the LLM consistently gets column-level lineage wrong for complex transformations, you can generate table-level lineage with the LLM and add column details manually. Table-level lineage (parent_map + basic columns) is sufficient for the Recce demo — column-level lineage is a bonus.

**Two lineage files:** For the demo, you need lineage for both branches. If the pipeline code is the same on both branches (only the data differs due to a filter change), the lineage files will be identical except for the checksum of the modified model. If you modify the staging model's source code, the checksums will naturally differ.
