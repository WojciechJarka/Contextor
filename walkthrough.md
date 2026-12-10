# MCP-22-D1 — get_report_diff

Discovery only, 2026-12-10. DIRECT_EVIDENCE: current read-only MCP/report files. CODE_PATH_PROVED: inspected source. CONTRACT_PROVED: existing tests. No production/test edits, analyses, report generation, profiler, or restart. `audyt MCP.txt` untouched.

## INPUT_CONTRACT

`repo_path` is required as a string by MCP schema; function resolves expanduser/absolute path and uses only its basename for report lookup. It does not check whether directory exists or matches report identity. Missing report, including nonexistent repo, returns prose guidance to run analyze_project twice. Corrupt JSON or invalid shape within try returns prose `Error reading diff report: ...`; missing `report_diff` and `layers` default to empty dict and are projected as zero changed layers, potentially implying no known layer changes from absent knowledge. If top-level JSON is not a dict, `.get` raises and is caught. If `report_diff.layers` is malformed, `.items` raises and is caught. Missing metric/debt/layer fields inside otherwise valid diff are passed through unvalidated.

`max_items` default 20, None all stored changed layers, 0/negative zero entries through `bounded_items`. Compact default true adds evidence cap 3; false uses bounded `items`. `fields=None` returns all report keys after shaping, `[]` yields empty native JSON object but wrapper injects current diagnostics, selected fields only selected top-level keys, unknown fields rejected *after* full report read and shaping. Allowed fields are `set(diff_data)` from the concrete file, so incomplete/extended file changes validation contract. No stable schema or early validation. Errors are mixed prose and JSON; arbitrary extra top-level file keys pass through.

## HELPER_INVENTORY

Producer: `reporting_engine.pipeline` builds current summary, `io_manager.write_global_reports` calls `_automatic_report_diff`, `core.git.diff_engine.diff_reports`, `detect_regression`, `formatting.save_json` and `paths.atomic_write`. Consumer: `get_report_diff` does lookup/read/JSON/shaping; `get_project_architecture._load_report_bundle` independently reads the same report file as one bundle member. `query_helpers.bounded_items` bounds only changed layer rows.

## REPORT_PRODUCER

CODE_PATH_PROVED: during global reporting, current summary is constructed in RAM. `write_global_reports` calls `_automatic_report_diff` when `reports_data.diff_report` is absent/None. It reads existing canonical `<repo_basename>_summary.json` before writing current summary, compares via `diff_reports`, classifies, then writes structure/collisions/artifacts/graph, diff canonical and optional timestamped snapshot, finally current summary canonical and snapshot. Thus selected pair is prior readable canonical summary and current in-memory summary, not necessarily last two *completed* analyses. A first run with no prior summary yields no new diff, but an older diff file is not removed; subsequent query may show stale diff. If prior summary corrupt/unreadable, no new diff. A failure before diff write leaves prior diff; a failure after diff write but before summary write can leave new diff with old canonical summary. Atomic write protects individual file replacement, not bundle transaction. Concurrent writers have no compare-and-swap at this level; global coordinator may serialize ordinary analyses, but this function alone does not bind report generations. An explicitly supplied diff_report bypasses automatic computation. If two runs share commit, summaries still compared by counts (test in `tests/test_pipeline.py`); uncommitted workspace differences can affect counts. Exclude-path or parse-coverage differences can change summary counts and be called regression, without source cause recorded. Syntax-skipped files may appear in summary but are not compared. No schema compatibility check. Basename lookup can select reports from unrelated repo or historical output.

## COMPARISON_AUTHORITY

Produced keys: `classification`, `baseline`, `current`, `comparison_basis="consecutive_canonical_runs"`, `report_diff`. Baseline/current are copied *only* from each summary's `report_header`: schema_version, generated_at, data_source, Git commit_sha and branch (or empty/partial dict if absent). They contain no repo_id, canonical revision/state_id, workspace fingerprint, job ID, source coverage, excludes, report content hash, or LIVE publication receipt. The diff algorithm does not use either header for matching; it compares selected numeric fields from summary payloads. Same Git HEAD does not mean same model or workspace. Different excludes can lower/increase counts and trigger apparent architectural regression. `get_report_diff` never checks current LIVE/snapshot, so report_diff may describe historical reports unrelated to current authority. Runtime Contextor baseline/header 2026-12-07 and current/header 2026-12-09; experimental pair 2026-12-09 01:47:42/01:47:47 with null Git commits. Current canonical summary snapshots with corresponding dates were visible; this does not prove LIVE parity.

## SEMANTIC_DIFF_COVERAGE

| Fact / canonical owner | Comparison input and identity | Delta semantics | Coverage and limits |
|---|---|---|---|
| Module set / summary graph metrics | `metrics.nodes` count only | new-old | Renames, replacements and same-count add/remove invisible; no module IDs. |
| Dependency topology / summary metrics | `edges_total`, `edges_hard`, `edges_soft`, `in_degree_max`, `out_degree_max` | new-old | Same-count rewiring and import target changes invisible; soft/hard counts are not artifact usage facts. |
| Layer structure / summary `layer_index` | layer string key, then `module_count` | new-old, absent side 0 | Same-size membership changes invisible; duplicate layer names collapse by dict overwrite. |
| Layer cycles/hotspots / summary `layer_index` | layer string, `cycles_count`, `hotspot_count` | new-old | Cycle/hotspot identity and membership invisible. |
| Debt / summary `debt_summary` | `hotspot_count`, `isolated_count`, `total_score` | new-old; score delta rounded to 4 decimals if new value float | Does not list new/resolved hotspots or debt contributors. |
| Global cycles, collisions, artifacts, tests, coverage, other metrics | available elsewhere in summary/reports | not compared | Global `cycle_count`, `collision_count`, skipped files, top_hotspots, action_items, density/PageRank/graph analytics and artifact sets ignored. |

Every changed tracked scalar has `old/new/delta`; unchanged scalars are omitted rather than enumerated. Different cycle identities with equal count, different edge topology with equal edge count, renamed modules and changed hotspot membership with equal count yield no corresponding diff. New/removed layer is represented only by nonzero count differences; a zero-count layer's appearance can be invisible. `get(...,0)` treats missing field as zero, masking missing data and potentially manufacturing a delta. Null/non-numeric values can raise during subtraction; no schema guard. Comparison uses exact stored values for `!=`; only *delta* for float total_score is rounded to four places, so a tiny nonzero difference may report delta 0.0 while `is_empty=false`. Producer summary may have upstream rounded values; this tool does not recover precision.

Classification algorithm: `is_empty=true` => UNCHANGED; otherwise positive total_score or hotspot_count => REGRESSION; else negative score/hotspot_count or negative isolated_count => IMPROVED; else UNCHANGED. A positive hotspot count overrides lower debt score (observed Contextor: +5 and -733.5 => REGRESSION). Changes only in nodes/edges/layers/cycles/collisions can produce `is_empty=false` with classification UNCHANGED. Increased isolated_count alone also yields UNCHANGED. These labels are heuristic debt classification, not general architectural regression verdict.

## HARDCODE_INVENTORY

No Contextor package/module names inside diff_engine. Hardcoded comparison key lists: six graph metrics, three debt, three per-layer; missing values default 0. No configurable weighting or threshold beyond sign test; score delta precision 4 is fixed. `total_score` comes from upstream debt heuristics, so its score semantics are external to this comparator. No persisted hotspot/cycle list in diff; top_hotspots in summary is capped at five by summary producer, but diff does not even compare those five. MCP-21 hardcoded category classification may affect some source reports, yet this diff consumes summary layer_index keyed by directory/top-level layer, not `_LAYER_RULES` categories directly. No claim of direct inheritance of MCP-21 policy.

## CROSS_TOOL_COMPARISON

`get_report_diff` and `get_project_architecture.reports.report_diff` read the same basename-matched JSON file. The latter wraps raw payload in report bundle metadata, availability and live overlay; the former mutates in-memory copy to bound `report_diff.layers` and may add global diagnostics. Thus same stored report, different presentation and completeness; no independent comparison. `update_file.semantic_diff` compares one module's symbol names/signatures/body fingerprints between pre/post engine artifacts and is unrelated in scope/algorithm to summary count diff. `get_live_events` gives per-revision mutation events/origin and can establish recent LIVE propagation, but is not a persisted two-summary comparison and cannot reconstruct omitted metrics. Git diff helpers or Git commit/branch identify source changes; report header Git SHA is context only and diff does not compare source patches. No equivalence of semantic coverage.

## RUNTIME_EVIDENCE

DIRECT_EVIDENCE: eight read-only MCP calls below. Contextor report: REGRESSION, baseline 932ef6ff... (2026-12-07), current 5571172c... (2026-12-09), hotspot +5, total_score -733.5, nodes +9, hard edges +66, soft +31, layer contextor cycles -34. Experimental report: UNCHANGED/is_empty=true for two reports generated five seconds apart with null commits. Existing timestamped summary snapshots at both sides were readable and show cited summary counts; no source/LIVE binding proven. Default/full return 2 changed layer rows; max_items=0 returns total=2/truncated=true/expand. `fields=[]` returns only current diagnostics. Missing nonexistent repo returns same no-report prose as existing repo without report. No report was modified or generated.

## OUTPUT_FIELD_INVENTORY

Stable current producer top-level: classification, comparison_basis, baseline, current, report_diff. Header fields are branch, commit_sha, data_source, generated_at, schema_version but producer copies whatever header dict exists; no validation. `report_diff`: metrics/debt/layers maps, is_empty boolean. Each tracked changed metric/debt/layer scalar is `{old,new,delta}`; unchanged scalar absent. Layers are reprojected to `{total,truncated,evidence|items,expand?}`; all other nested maps passed through. Missing report_diff/layers is converted to empty collection without `available=false`. `classification=UNCHANGED` can coexist with nonempty diff. `comparison_basis` is a label, not a proof of adjacent completed jobs. `allowed_fields` derives from concrete file keys, so extra/missing fields change API validation. No report path, repo identity, source generation, comparison coverage list, or reason for classification. Fields can project out classification or baseline, leaving uninterpretable deltas; no required minimal envelope.

## OUTPUT_BUDGET

Only changed `report_diff.layers` is bounded (default 20, compact evidence 3); sorted alphabetically before prefix selection. `total` is number of changed layer names *stored in report*, `truncated` reflects MCP presentation cut, and expand `compact=false,max_items=None` recovers all stored changed layers if payload fits. Metrics/debt maps, baseline/current, arbitrary extra report keys and global diagnostics are unbounded by this parameter. Producer persists all changed layer rows but only tracked scalar deltas; omitted semantic facts cannot be recovered via expand. All JSON is read/decoded and layer map sorted/shaped before fields projection. No allow_large_output or pagination. Global injector adds current diagnostics to default/empty fields, not narrow nonempty fields. Generic guard may return confirmation_required above threshold; without allow_large_output, large complete report may not be retrievable through this tool. Separate raw report access via project architecture may have its own budget/selection, but not a completeness guarantee here.

## PROFILER_COVERAGE

Producer during FULL: `pipeline` emits `ANALYSIS/FULL_ANALYSIS_STAGE_COMPONENT_END` for component `global_report_write`, spanning `write_global_reports` (automatic previous summary read, diff computation/classification, multiple report serializations/writes), and broader report pipeline stages. No isolated timers for baseline lookup/read/decode, scalar/layer comparison, classification or diff serialization/persistence. Consumer `get_report_diff.py` has no local events/timers. Generic MCP wrapper emits CALL_START, IMPLEMENTATION_END, DIAGNOSTICS_END, TELEMETRY_END, CALL_END/FAIL, but does not separate lookup, read/decode, sort/bound, fields validation/projection and JSON serialization. Producer and consumer costs occur at different times; client timings below are read-only response latency, not report generation time. Profiler not run.

## AGENT_EXPERIENCE

Agent can see count changes and heuristic debt label, but cannot identify which modules/edges/cycles/hotspots/artifacts changed, prove unchanged semantics, establish equal analysis coverage, or attribute changes to code versus excludes/configuration. It cannot infer model adjacency from Git SHA or `comparison_basis`. Historical report may be stale relative to LIVE. A nonempty diff with UNCHANGED classification and an empty tracked diff with source changes are both possible by code path. Decisions requiring actual regression cause need source/revision/coverage evidence beyond this output.

## RAW_RESPONSES

### default

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo"}`  
Client start/end: 2026-12-10T09:16:47.284Z / 2026-12-10T09:16:47.744Z; elapsed 460 ms; UTF-8 bytes 3199.

```json
{
  "baseline": {
    "branch": "main",
    "commit_sha": "932ef6ff375069163bb03fec8232e6d9ad9c562d",
    "data_source": "global",
    "generated_at": "2026-12-07T13:07:56.162357",
    "schema_version": "1.0"
  },
  "classification": "REGRESSION",
  "comparison_basis": "consecutive_canonical_runs",
  "current": {
    "branch": "main",
    "commit_sha": "5571172c0a7aec55f7bc2fc98c551bdd1644cd58",
    "data_source": "global",
    "generated_at": "2026-12-09T01:14:07.237417",
    "schema_version": "1.0"
  },
  "report_diff": {
    "debt": {
      "hotspot_count": {
        "delta": 5,
        "new": 111,
        "old": 106
      },
      "total_score": {
        "delta": -733.5,
        "new": 446.5,
        "old": 1180.0
      }
    },
    "is_empty": false,
    "layers": {
      "total": 2,
      "truncated": false,
      "evidence": {
        "contextor": {
          "cycles_count": {
            "delta": -34,
            "new": 18,
            "old": 52
          },
          "module_count": {
            "delta": 2,
            "new": 334,
            "old": 332
          }
        },
        "tests": {
          "module_count": {
            "delta": 7,
            "new": 381,
            "old": 374
          }
        }
      }
    },
    "metrics": {
      "edges_hard": {
        "delta": 66,
        "new": 2786,
        "old": 2720
      },
      "edges_soft": {
        "delta": 31,
        "new": 390,
        "old": 359
      },
      "edges_total": {
        "delta": 97,
        "new": 3176,
        "old": 3079
      },
      "nodes": {
        "delta": 9,
        "new": 716,
        "old": 707
      }
    }
  },
  "diagnostics_summary": {
    "syntax_errors": {
      "count": 0,
      "availability": "fresh"
    },
    "name_collisions": {
      "count": 30,
      "critical": null,
      "warning": null,
      "info": null,
      "availability": "fresh"
    },
    "cycles": {
      "count": 18,
      "availability": "fresh",
      "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES",
      "active_warning_count": 18,
      "model_pass_count": 0,
      "warning_availability": "fresh",
      "warning_semantics": "INSTALLED_STATIC_MODEL_ACCEPTANCE_NOT_RUNTIME_SAFETY",
      "builtin_environment_precondition": "CONVENTIONAL_BUILTINS_ASSUMED_NOT_RUNTIME_ATTESTED"
    },
    "soft_dependent_potential_cycles": {
      "count": 1,
      "components": [
        {
          "kind": "SOFT_DEPENDENT_POTENTIAL_CYCLE",
          "members": [
            "contextor.mcp.analysis_jobs",
            "contextor.mcp.query_helpers"
          ],
          "soft_only_internal_edges": [
            [
              "contextor.mcp.query_helpers",
              "contextor.mcp.analysis_jobs"
            ]
          ]
        }
      ],
      "availability": "fresh",
      "evidence_scope": "RESTRICTED_HARD_UNION_SOFT_IMPORT_GRAPH_POTENTIAL_ONLY",
      "runtime_execution_proven": false
    },
    "attention_required": true,
    "availability": {
      "syntax_errors": "fresh",
      "name_collisions": "fresh",
      "cycles": "fresh",
      "soft_dependent_potential_cycles": "fresh"
    }
  },
  "diagnostics_attention_required": true
}
```

### full

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","compact":false,"max_items":null}`  
Client start/end: 2026-12-10T09:16:47.744Z / 2026-12-10T09:16:48.148Z; elapsed 404 ms; UTF-8 bytes 3196.

```json
{
  "baseline": {
    "branch": "main",
    "commit_sha": "932ef6ff375069163bb03fec8232e6d9ad9c562d",
    "data_source": "global",
    "generated_at": "2026-12-07T13:07:56.162357",
    "schema_version": "1.0"
  },
  "classification": "REGRESSION",
  "comparison_basis": "consecutive_canonical_runs",
  "current": {
    "branch": "main",
    "commit_sha": "5571172c0a7aec55f7bc2fc98c551bdd1644cd58",
    "data_source": "global",
    "generated_at": "2026-12-09T01:14:07.237417",
    "schema_version": "1.0"
  },
  "report_diff": {
    "debt": {
      "hotspot_count": {
        "delta": 5,
        "new": 111,
        "old": 106
      },
      "total_score": {
        "delta": -733.5,
        "new": 446.5,
        "old": 1180.0
      }
    },
    "is_empty": false,
    "layers": {
      "total": 2,
      "truncated": false,
      "items": {
        "contextor": {
          "cycles_count": {
            "delta": -34,
            "new": 18,
            "old": 52
          },
          "module_count": {
            "delta": 2,
            "new": 334,
            "old": 332
          }
        },
        "tests": {
          "module_count": {
            "delta": 7,
            "new": 381,
            "old": 374
          }
        }
      }
    },
    "metrics": {
      "edges_hard": {
        "delta": 66,
        "new": 2786,
        "old": 2720
      },
      "edges_soft": {
        "delta": 31,
        "new": 390,
        "old": 359
      },
      "edges_total": {
        "delta": 97,
        "new": 3176,
        "old": 3079
      },
      "nodes": {
        "delta": 9,
        "new": 716,
        "old": 707
      }
    }
  },
  "diagnostics_summary": {
    "syntax_errors": {
      "count": 0,
      "availability": "fresh"
    },
    "name_collisions": {
      "count": 30,
      "critical": null,
      "warning": null,
      "info": null,
      "availability": "fresh"
    },
    "cycles": {
      "count": 18,
      "availability": "fresh",
      "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES",
      "active_warning_count": 18,
      "model_pass_count": 0,
      "warning_availability": "fresh",
      "warning_semantics": "INSTALLED_STATIC_MODEL_ACCEPTANCE_NOT_RUNTIME_SAFETY",
      "builtin_environment_precondition": "CONVENTIONAL_BUILTINS_ASSUMED_NOT_RUNTIME_ATTESTED"
    },
    "soft_dependent_potential_cycles": {
      "count": 1,
      "components": [
        {
          "kind": "SOFT_DEPENDENT_POTENTIAL_CYCLE",
          "members": [
            "contextor.mcp.analysis_jobs",
            "contextor.mcp.query_helpers"
          ],
          "soft_only_internal_edges": [
            [
              "contextor.mcp.query_helpers",
              "contextor.mcp.analysis_jobs"
            ]
          ]
        }
      ],
      "availability": "fresh",
      "evidence_scope": "RESTRICTED_HARD_UNION_SOFT_IMPORT_GRAPH_POTENTIAL_ONLY",
      "runtime_execution_proven": false
    },
    "attention_required": true,
    "availability": {
      "syntax_errors": "fresh",
      "name_collisions": "fresh",
      "cycles": "fresh",
      "soft_dependent_potential_cycles": "fresh"
    }
  },
  "diagnostics_attention_required": true
}
```

### zero

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","max_items":0}`  
Client start/end: 2026-12-10T09:16:48.149Z / 2026-12-10T09:16:48.481Z; elapsed 332 ms; UTF-8 bytes 2873.

```json
{
  "baseline": {
    "branch": "main",
    "commit_sha": "932ef6ff375069163bb03fec8232e6d9ad9c562d",
    "data_source": "global",
    "generated_at": "2026-12-07T13:07:56.162357",
    "schema_version": "1.0"
  },
  "classification": "REGRESSION",
  "comparison_basis": "consecutive_canonical_runs",
  "current": {
    "branch": "main",
    "commit_sha": "5571172c0a7aec55f7bc2fc98c551bdd1644cd58",
    "data_source": "global",
    "generated_at": "2026-12-09T01:14:07.237417",
    "schema_version": "1.0"
  },
  "report_diff": {
    "debt": {
      "hotspot_count": {
        "delta": 5,
        "new": 111,
        "old": 106
      },
      "total_score": {
        "delta": -733.5,
        "new": 446.5,
        "old": 1180.0
      }
    },
    "is_empty": false,
    "layers": {
      "total": 2,
      "truncated": true,
      "evidence": {},
      "expand": {
        "compact": false,
        "max_items": null
      }
    },
    "metrics": {
      "edges_hard": {
        "delta": 66,
        "new": 2786,
        "old": 2720
      },
      "edges_soft": {
        "delta": 31,
        "new": 390,
        "old": 359
      },
      "edges_total": {
        "delta": 97,
        "new": 3176,
        "old": 3079
      },
      "nodes": {
        "delta": 9,
        "new": 716,
        "old": 707
      }
    }
  },
  "diagnostics_summary": {
    "syntax_errors": {
      "count": 0,
      "availability": "fresh"
    },
    "name_collisions": {
      "count": 30,
      "critical": null,
      "warning": null,
      "info": null,
      "availability": "fresh"
    },
    "cycles": {
      "count": 18,
      "availability": "fresh",
      "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES",
      "active_warning_count": 18,
      "model_pass_count": 0,
      "warning_availability": "fresh",
      "warning_semantics": "INSTALLED_STATIC_MODEL_ACCEPTANCE_NOT_RUNTIME_SAFETY",
      "builtin_environment_precondition": "CONVENTIONAL_BUILTINS_ASSUMED_NOT_RUNTIME_ATTESTED"
    },
    "soft_dependent_potential_cycles": {
      "count": 1,
      "components": [
        {
          "kind": "SOFT_DEPENDENT_POTENTIAL_CYCLE",
          "members": [
            "contextor.mcp.analysis_jobs",
            "contextor.mcp.query_helpers"
          ],
          "soft_only_internal_edges": [
            [
              "contextor.mcp.query_helpers",
              "contextor.mcp.analysis_jobs"
            ]
          ]
        }
      ],
      "availability": "fresh",
      "evidence_scope": "RESTRICTED_HARD_UNION_SOFT_IMPORT_GRAPH_POTENTIAL_ONLY",
      "runtime_execution_proven": false
    },
    "attention_required": true,
    "availability": {
      "syntax_errors": "fresh",
      "name_collisions": "fresh",
      "cycles": "fresh",
      "soft_dependent_potential_cycles": "fresh"
    }
  },
  "diagnostics_attention_required": true
}
```

### empty_fields

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","fields":[]}`  
Client start/end: 2026-12-10T09:16:48.481Z / 2026-12-10T09:16:49.223Z; elapsed 742 ms; UTF-8 bytes 1552.

```json
{
  "diagnostics_summary": {
    "syntax_errors": {
      "count": 0,
      "availability": "fresh"
    },
    "name_collisions": {
      "count": 30,
      "critical": null,
      "warning": null,
      "info": null,
      "availability": "fresh"
    },
    "cycles": {
      "count": 18,
      "availability": "fresh",
      "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES",
      "active_warning_count": 18,
      "model_pass_count": 0,
      "warning_availability": "fresh",
      "warning_semantics": "INSTALLED_STATIC_MODEL_ACCEPTANCE_NOT_RUNTIME_SAFETY",
      "builtin_environment_precondition": "CONVENTIONAL_BUILTINS_ASSUMED_NOT_RUNTIME_ATTESTED"
    },
    "soft_dependent_potential_cycles": {
      "count": 1,
      "components": [
        {
          "kind": "SOFT_DEPENDENT_POTENTIAL_CYCLE",
          "members": [
            "contextor.mcp.analysis_jobs",
            "contextor.mcp.query_helpers"
          ],
          "soft_only_internal_edges": [
            [
              "contextor.mcp.query_helpers",
              "contextor.mcp.analysis_jobs"
            ]
          ]
        }
      ],
      "availability": "fresh",
      "evidence_scope": "RESTRICTED_HARD_UNION_SOFT_IMPORT_GRAPH_POTENTIAL_ONLY",
      "runtime_execution_proven": false
    },
    "attention_required": true,
    "availability": {
      "syntax_errors": "fresh",
      "name_collisions": "fresh",
      "cycles": "fresh",
      "soft_dependent_potential_cycles": "fresh"
    }
  },
  "diagnostics_attention_required": true
}
```

### narrow

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","fields":["classification","comparison_basis","baseline","current"]}`  
Client start/end: 2026-12-10T09:16:49.223Z / 2026-12-10T09:16:49.508Z; elapsed 285 ms; UTF-8 bytes 511.

```json
{
  "classification": "REGRESSION",
  "comparison_basis": "consecutive_canonical_runs",
  "baseline": {
    "branch": "main",
    "commit_sha": "932ef6ff375069163bb03fec8232e6d9ad9c562d",
    "data_source": "global",
    "generated_at": "2026-12-07T13:07:56.162357",
    "schema_version": "1.0"
  },
  "current": {
    "branch": "main",
    "commit_sha": "5571172c0a7aec55f7bc2fc98c551bdd1644cd58",
    "data_source": "global",
    "generated_at": "2026-12-09T01:14:07.237417",
    "schema_version": "1.0"
  }
}
```

### bad_fields

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","fields":["unknown"]}`  
Client start/end: 2026-12-10T09:16:49.508Z / 2026-12-10T09:16:49.777Z; elapsed 269 ms; UTF-8 bytes 218.

```json
{
  "error": "Unsupported fields for get_report_diff",
  "unknown_fields": [
    "unknown"
  ],
  "allowed_fields": [
    "baseline",
    "classification",
    "comparison_basis",
    "current",
    "report_diff"
  ]
}
```

### experimental

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01"}`  
Client start/end: 2026-12-10T09:16:49.778Z / 2026-12-10T09:16:50.095Z; elapsed 317 ms; UTF-8 bytes 1496.

```json
{
  "baseline": {
    "branch": null,
    "commit_sha": null,
    "data_source": "global",
    "generated_at": "2026-12-09T01:47:42.387940",
    "schema_version": "1.0"
  },
  "classification": "UNCHANGED",
  "comparison_basis": "consecutive_canonical_runs",
  "current": {
    "branch": null,
    "commit_sha": null,
    "data_source": "global",
    "generated_at": "2026-12-09T01:47:47.572622",
    "schema_version": "1.0"
  },
  "report_diff": {
    "debt": {},
    "is_empty": true,
    "layers": {
      "total": 0,
      "truncated": false,
      "evidence": {}
    },
    "metrics": {}
  },
  "diagnostics_summary": {
    "syntax_errors": {
      "count": 1,
      "availability": "fresh"
    },
    "name_collisions": {
      "count": 0,
      "critical": null,
      "warning": null,
      "info": null,
      "availability": "fresh"
    },
    "cycles": {
      "count": 0,
      "availability": "fresh",
      "count_semantics": "DFS_BACK_EDGE_PATHS_DEDUP_ROTATION_NOT_ALL_SIMPLE_CYCLES"
    },
    "soft_dependent_potential_cycles": {
      "count": 0,
      "components": [],
      "availability": "fresh",
      "evidence_scope": "RESTRICTED_HARD_UNION_SOFT_IMPORT_GRAPH_POTENTIAL_ONLY",
      "runtime_execution_proven": false
    },
    "attention_required": true,
    "availability": {
      "syntax_errors": "fresh",
      "name_collisions": "fresh",
      "cycles": "fresh",
      "soft_dependent_potential_cycles": "fresh"
    }
  },
  "diagnostics_attention_required": true
}
```

### missing

Arguments: `{"repo_path":"C:\\Temp\\MCP22_NONEXISTENT"}`  
Client start/end: 2026-12-10T09:16:50.095Z / 2026-12-10T09:16:50.438Z; elapsed 343 ms; UTF-8 bytes 149.

```
No diff report found for 'MCP22_NONEXISTENT'. Run analyze_project at least twice (on different commits or code states) to generate a regression diff.
```

## UNKNOWN

No runtime witness of missing/corrupt/incomplete report without modifying reports; code paths establish outcomes. No runtime first-run, concurrent write, partial write or schema-change experiment. Report-to-current-LIVE binding and excludes of either historical side unknown. No tests run.

## FILES_CHANGED

None (source/test/docs). Only walkthrough.md overwritten.

ACTUAL_DIFF=DIFFS=NONE

