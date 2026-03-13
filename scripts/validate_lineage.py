#!/usr/bin/env python3
# ABOUTME: Validates bauplan_lineage.json for structural correctness and schema accuracy.
# ABOUTME: Checks required fields, column types, dependency references, and optionally compares against live bauplan tables.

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


def validate_against_bauplan(lineage: dict, branch: str, namespace: str = "bauplan") -> list[str]:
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

        fq_table = f"{namespace}.{table_name}"
        try:
            df = client.query(
                query=f"SELECT * FROM {fq_table} LIMIT 0",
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
            errors.append(f"{node_id}: cannot query table '{fq_table}' on branch '{branch}': {e}")

    return errors + [f"WARNING: {w}" for w in warnings]


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Validate bauplan lineage JSON")
    parser.add_argument("lineage_file", help="Path to bauplan_lineage.json")
    parser.add_argument("--branch", default="main", help="Bauplan branch to validate against")
    parser.add_argument("--namespace", default="bauplan", help="Bauplan namespace for table queries")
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
        schema_errors = validate_against_bauplan(lineage, args.branch, args.namespace)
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
