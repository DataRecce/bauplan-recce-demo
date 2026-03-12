#!/usr/bin/env python3
# ABOUTME: Reads bauplan pipeline Python source files and calls Claude to generate lineage JSON.
# ABOUTME: Outputs bauplan_lineage.json with nodes, sources, and parent_map for Recce integration.

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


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
    prompt_path = Path(__file__).parent.parent / "prompts" / "lineage_prompt.md"
    prompt_template = prompt_path.read_text()

    # Build source section
    source_section = ""
    for f in source_files:
        source_section += (
            f"\n### {f['path']} (SHA-256: {f['checksum']})\n\n"
            f"```python\n{f['source']}\n```\n\n"
        )

    # Fill template
    format_json = json.dumps({
        "nodes": {f"model.{project_name}.<name>": {"...": "see format spec"}},
        "sources": {f"source.{project_name}.<name>": {"...": "see format spec"}},
        "parent_map": {f"model.{project_name}.<name>": [f"source.{project_name}.<parent>"]},
    }, indent=2)

    prompt = prompt_template.replace("{source_files}", source_section)
    prompt = prompt.replace("{format_json_here}", format_json)
    prompt = prompt.replace("<project>", project_name)
    return prompt


def parse_json_response(response_text: str) -> dict:
    """Extract and parse JSON from Claude's response, handling markdown code blocks."""
    if "```json" in response_text:
        json_str = response_text.split("```json")[1].split("```")[0].strip()
    elif "```" in response_text:
        json_str = response_text.split("```")[1].split("```")[0].strip()
    else:
        json_str = response_text.strip()
    return json.loads(json_str)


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

    print("\nCalling claude -p ...")
    result = subprocess.run(
        ["claude", "-p", "--output-format", "text"],
        input=prompt,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        print(f"claude -p failed: {result.stderr}", file=sys.stderr)
        sys.exit(1)

    response_text = result.stdout
    lineage = parse_json_response(response_text)

    output_path = Path(output)
    output_path.write_text(json.dumps(lineage, indent=2))
    print(f"\nLineage written to {output_path}")
    print(f"  Nodes: {len(lineage.get('nodes', {}))}")
    print(f"  Sources: {len(lineage.get('sources', {}))}")
    print(f"  Parent map entries: {len(lineage.get('parent_map', {}))}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate bauplan lineage JSON")
    parser.add_argument("pipeline_dir", help="Path to bauplan pipeline directory")
    parser.add_argument(
        "--project",
        default="engagement_segments",
        help="Project name for node IDs",
    )
    parser.add_argument(
        "--output",
        default="bauplan_lineage.json",
        help="Output file path",
    )
    args = parser.parse_args()
    generate_lineage(args.pipeline_dir, args.project, args.output)
