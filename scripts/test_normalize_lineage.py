#!/usr/bin/env python3
# ABOUTME: Tests for the normalize_lineage function in generate_lineage.py.
# ABOUTME: Covers all known LLM output deviations and verifies correct normalization.

import json
import pytest
from generate_lineage import normalize_lineage


PROJECT = "engagement_segments"


def test_depends_on_string_converted_to_dict():
    """String depends_on like 'source.proj.table:col' becomes {"node": ..., "column": ...}."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                        "depends_on": [
                            "source.engagement_segments.bar:user_id"
                        ],
                    }
                },
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    deps = result["nodes"]["model.engagement_segments.foo"]["columns"]["user_id"]["depends_on"]
    assert deps == [{"node": "source.engagement_segments.bar", "column": "user_id"}]


def test_depends_on_dot_separator_converted_to_dict():
    """Dot-separated depends_on like 'source.proj.table.col' becomes {"node": ..., "column": ...}."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                        "depends_on": [
                            "source.engagement_segments.bar.user_id"
                        ],
                    }
                },
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    deps = result["nodes"]["model.engagement_segments.foo"]["columns"]["user_id"]["depends_on"]
    assert deps == [{"node": "source.engagement_segments.bar", "column": "user_id"}]


def test_depends_on_already_correct_format_unchanged():
    """If depends_on is already dict format, leave it alone."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                        "depends_on": [
                            {"node": "source.engagement_segments.bar", "column": "user_id"}
                        ],
                    }
                },
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    deps = result["nodes"]["model.engagement_segments.foo"]["columns"]["user_id"]["depends_on"]
    assert deps == [{"node": "source.engagement_segments.bar", "column": "user_id"}]


def test_missing_resource_type_added_to_nodes():
    """Nodes get resource_type 'model' if missing."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {},
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["nodes"]["model.engagement_segments.foo"]["resource_type"] == "model"


def test_existing_resource_type_on_node_preserved():
    """If resource_type already set on a node, don't overwrite."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "resource_type": "model",
                "columns": {},
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["nodes"]["model.engagement_segments.foo"]["resource_type"] == "model"


def test_missing_resource_type_added_to_sources():
    """Sources get resource_type 'source' if missing."""
    lineage = {
        "nodes": {},
        "sources": {
            "source.engagement_segments.bar": {
                "name": "bar",
                "columns": {},
            }
        },
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["sources"]["source.engagement_segments.bar"]["resource_type"] == "source"


def test_missing_package_name_added_to_nodes():
    """Nodes get package_name set to project_name if missing."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {},
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["nodes"]["model.engagement_segments.foo"]["package_name"] == PROJECT


def test_existing_package_name_preserved():
    """If package_name already set, don't overwrite."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "package_name": "custom",
                "columns": {},
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["nodes"]["model.engagement_segments.foo"]["package_name"] == "custom"


def test_missing_type_on_node_columns():
    """Columns missing 'type' get type='unknown'."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                    }
                },
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    col = result["nodes"]["model.engagement_segments.foo"]["columns"]["user_id"]
    assert col["type"] == "unknown"


def test_existing_type_on_node_columns_preserved():
    """Columns with 'type' already set keep their value."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                        "type": "int64",
                    }
                },
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    col = result["nodes"]["model.engagement_segments.foo"]["columns"]["user_id"]
    assert col["type"] == "int64"


def test_node_columns_array_converted_to_dict():
    """Node columns as ['col1', 'col2'] become dicts with type='unknown'."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": ["user_id", "age"],
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["nodes"]["model.engagement_segments.foo"]["columns"]
    assert isinstance(cols, dict)
    assert cols == {
        "user_id": {"type": "unknown", "depends_on": []},
        "age": {"type": "unknown", "depends_on": []},
    }


def test_node_columns_array_of_dicts_converted():
    """Node columns as [{'name': 'col1', ...}] become {'col1': {...}}."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": [
                    {
                        "name": "user_id",
                        "transformation_type": "passthrough",
                        "depends_on": ["source.engagement_segments.bar:user_id"],
                    },
                    {
                        "name": "score",
                        "transformation_type": "derived",
                    },
                ],
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["nodes"]["model.engagement_segments.foo"]["columns"]
    assert isinstance(cols, dict)
    assert "user_id" in cols
    assert "score" in cols
    # name key should be stripped from the column dict
    assert "name" not in cols["user_id"]
    assert cols["user_id"]["type"] == "unknown"
    assert cols["user_id"]["depends_on"] == [
        {"node": "source.engagement_segments.bar", "column": "user_id"}
    ]


def test_source_columns_array_of_dicts_converted():
    """Source columns as [{'name': 'col1', ...}] become {'col1': {...}}."""
    lineage = {
        "nodes": {},
        "sources": {
            "source.engagement_segments.bar": {
                "name": "bar",
                "columns": [
                    {"name": "user_id", "type": "string"},
                    {"name": "age"},
                ],
            }
        },
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["sources"]["source.engagement_segments.bar"]["columns"]
    assert isinstance(cols, dict)
    assert cols["user_id"] == {"type": "string"}
    assert cols["age"] == {"type": "unknown"}


def test_source_columns_array_converted_to_dict():
    """Source columns as ['col1', 'col2'] become {'col1': {'type': 'unknown'}, ...}."""
    lineage = {
        "nodes": {},
        "sources": {
            "source.engagement_segments.bar": {
                "name": "bar",
                "columns": ["user_id", "age", "gender"],
            }
        },
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["sources"]["source.engagement_segments.bar"]["columns"]
    assert isinstance(cols, dict)
    assert cols == {
        "user_id": {"type": "unknown"},
        "age": {"type": "unknown"},
        "gender": {"type": "unknown"},
    }


def test_source_columns_dict_format_unchanged():
    """Source columns already in dict format are left alone."""
    lineage = {
        "nodes": {},
        "sources": {
            "source.engagement_segments.bar": {
                "name": "bar",
                "columns": {
                    "user_id": {"type": "string"},
                },
            }
        },
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["sources"]["source.engagement_segments.bar"]["columns"]
    assert cols == {"user_id": {"type": "string"}}


def test_source_columns_dict_missing_type():
    """Source columns in dict format but missing type get type='unknown'."""
    lineage = {
        "nodes": {},
        "sources": {
            "source.engagement_segments.bar": {
                "name": "bar",
                "columns": {
                    "user_id": {},
                },
            }
        },
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    cols = result["sources"]["source.engagement_segments.bar"]["columns"]
    assert cols == {"user_id": {"type": "unknown"}}


def test_raw_code_not_added_if_missing():
    """If raw_code not present, don't add it."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {},
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert "raw_code" not in result["nodes"]["model.engagement_segments.foo"]


def test_raw_code_preserved_if_present():
    """If raw_code is present, keep it."""
    lineage = {
        "nodes": {
            "model.engagement_segments.foo": {
                "name": "foo",
                "columns": {},
                "raw_code": "SELECT * FROM bar",
            }
        },
        "sources": {},
        "parent_map": {},
    }
    result = normalize_lineage(lineage, PROJECT)
    assert result["nodes"]["model.engagement_segments.foo"]["raw_code"] == "SELECT * FROM bar"


def test_full_normalization_of_actual_llm_output():
    """Integration test: normalize the actual kind of output the LLM produces."""
    lineage = {
        "nodes": {
            "model.engagement_segments.engagement_features": {
                "name": "engagement_features",
                "checksum": "abc123",
                "columns": {
                    "user_id": {
                        "transformation_type": "passthrough",
                        "depends_on": [
                            "source.engagement_segments.instagram_engagement_data:user_id"
                        ],
                    },
                    "score": {
                        "transformation_type": "derived",
                        "depends_on": [
                            "source.engagement_segments.instagram_engagement_data:likes",
                            "source.engagement_segments.instagram_engagement_data:comments",
                        ],
                    },
                },
            },
        },
        "sources": {
            "source.engagement_segments.instagram_engagement_data": {
                "name": "instagram_engagement_data",
                "columns": ["user_id", "likes", "comments"],
            }
        },
        "parent_map": {
            "model.engagement_segments.engagement_features": [
                "source.engagement_segments.instagram_engagement_data"
            ]
        },
    }
    result = normalize_lineage(lineage, PROJECT)

    node = result["nodes"]["model.engagement_segments.engagement_features"]
    assert node["resource_type"] == "model"
    assert node["package_name"] == PROJECT
    assert node["columns"]["user_id"]["type"] == "unknown"
    assert node["columns"]["user_id"]["depends_on"] == [
        {"node": "source.engagement_segments.instagram_engagement_data", "column": "user_id"}
    ]
    assert node["columns"]["score"]["depends_on"] == [
        {"node": "source.engagement_segments.instagram_engagement_data", "column": "likes"},
        {"node": "source.engagement_segments.instagram_engagement_data", "column": "comments"},
    ]

    source = result["sources"]["source.engagement_segments.instagram_engagement_data"]
    assert source["resource_type"] == "source"
    assert isinstance(source["columns"], dict)
    assert source["columns"]["user_id"] == {"type": "unknown"}
