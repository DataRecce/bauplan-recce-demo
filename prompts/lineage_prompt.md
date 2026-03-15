<!-- ABOUTME: LLM prompt template for extracting lineage metadata from bauplan pipeline source code. -->
<!-- ABOUTME: Instructs the LLM to produce a JSON manifest of table and column dependencies for Recce. -->

You are analyzing a bauplan data pipeline to extract lineage metadata for Recce.

Read the Python source files below. For each `@bauplan.model()` function, extract:

1. **Table-level lineage**: which tables does it read from? (from `bauplan.Model('table_name')` arguments)
2. **Output columns**: what columns does the function produce? (from the `@bauplan.model(columns=[...])` decorator and transformation logic)
3. **Column-level lineage**: for each output column, which input columns does it depend on?
4. **Transformation type**: classify each output column as `passthrough`, `renamed`, `derived`, or `unknown`

Also identify **source tables** — tables referenced by `bauplan.Model()` that are NOT defined as `@bauplan.model()` functions in the provided source. These are raw data sources.

## How bauplan pipelines declare dependencies

Each `@bauplan.model()` function declares its inputs as default arguments using `bauplan.Model()`:

```python
@bauplan.model(columns=['user_id', 'score', 'category'])
@bauplan.python('3.11', pip={'polars': '1.15.0'})
def my_model(
    data=bauplan.Model('source_table', columns=['user_id', 'raw_score', 'type']),
):
    ...
```

From this:
- **Table dependency**: `my_model` reads from `source_table`
- **Input columns**: `user_id`, `raw_score`, `type` (from the `columns=[...]` in `bauplan.Model()`)
- **Output columns**: `user_id`, `score`, `category` (from the `columns=[...]` in `@bauplan.model()`)

## Classification rules for transformation_type

- **passthrough**: the output column has the same name as an input column and is selected without modification. For example, a column listed in both the input `bauplan.Model(columns=[...])` and the output `@bauplan.model(columns=[...])` that is not reassigned or transformed in the function body.
- **renamed**: the output column is an input column that has been explicitly renamed (e.g., `.alias('new_name')` or `.rename()`).
- **derived**: the output column is computed from one or more input columns (e.g., arithmetic, string operations, conditional logic, aggregations). The `depends_on` list must include ALL input columns that contribute to the computation.
- **unknown**: the transformation is too complex to determine confidently.

## Rules

- `name` must be the Python function name (which becomes the bauplan table name).
- `checksum` must be the SHA-256 hash of the function's source code. The hash is provided below each source file — use it directly.
- Node IDs use the format `model.<project>.<name>` or `source.<project>.<name>`.
- For source tables (raw data not defined as `@bauplan.model()`), list columns from what is referenced in the downstream `bauplan.Model(columns=[...])` arguments. Columns in source nodes do not have `transformation_type` or `depends_on`.
- The `parent_map` must list ALL direct parents for each model node. Parents can be either source or model nodes.
- Every column in a model node must have a `transformation_type` and a `depends_on` list.
- For passthrough columns, `depends_on` should reference the same-named column in the parent node.
- For derived columns, `depends_on` must list every input column that participates in the computation.

## Output format

Respond with ONLY a JSON code block. No commentary before or after.

```json
{format_json_here}
```

## Source files

{source_files}
