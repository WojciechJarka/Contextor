# MCP-21-D1 — get_layer_isolation

Discovery only, 2026-12-10. DIRECT_EVIDENCE: current MCP read/visible report. CODE_PATH_PROVED: inspected source. CONTRACT_PROVED: existing tests. No production/test edits, analyses, profiler, restart or report modifications.

## INPUT_CONTRACT

CODE_PATH_PROVED: `root=Path(repo_path).expanduser().resolve()`. Layer input becomes `str(layer_name).strip().replace("\\", "/").strip("/")`, then `Path(...).expanduser()`; if absolute, resolve and require relative_to root. Requested layer is slashes replaced by dots; report leaf is final dotted component. Thus `pkg/core` and `pkg.core` both request `pkg.core`; nested paths retain full dotted selector but report lookup uses only `core`. Windows drive absolute paths are recognized after slash replacement (runtime `C:\Temp\Contextor_Repo\contextor\core` became `contextor.core`). Leading slash/UNC markers are stripped *before* is_absolute, so rooted/UNC forms can be reinterpreted as relative; a path outside root with drive is rejected, but `/outside` loses its absolute marker. `""`, root path, `"."`, `".."` are not explicitly rejected or canonicalized into a root-layer request. A root absolute path becomes empty selector. `.." is merely a dotted selector if not absolute, not directory traversal. Missing layer falls through graph/summary and returns prose, not a structured not_found.

`max_clusters` default 8, `max_boundary_violations` default 10; `None` unbounded *stored entries*, 0/negative zero entries through bounded_items, no validation error. Compact adds cap 3 (or less if max limit <3). `fields=None` full, `[]` empty native dict (wrapper may add diagnostics), selected fields project top-level only. Unknown fields validated only in dedicated/graph result after report read or graph traversal; summary fallback ignores fields, compact and both limits. Outside-root and prose fallback bypass projection. There is no uniform validation/admission stage.

## HELPER_INVENTORY

`get_layer_isolation` normalizes, chooses source and projects. `report_helpers.get_canonical_report` searches installation-wide output by basename, then immediate subdirs. `mcp_runtime.get_or_init_engine` may hydrate LIVE or snapshot. `registry_maps_from_state` or `query_helpers.read_registries` resolves report IDs. `query_helpers.bounded_items` bounds collections; `_resolve_cluster_ids` maps IDs. `generate_graph_analytics_report`, `_filter_scope`, `build_module_dependency_matrix`, `build_jaccard_clusters`, `_compute_dep_type_breakdown`, `_classify_layer` produce dedicated facts. `mcp_server` global injector adds diagnostics for JSON responses without nonempty fields.

## SOURCE_AUTHORITY

**A dedicated report:** first priority whenever matching basename exists, even if current canonical model has a different revision. Generator takes scope-filtered artifact consumption and hard edges, computes weighted module dependency matrix and Jaccard clusters, stores module category, module_count and dependency-type breakdown. Tool reads JSON, then resolves compact IDs through *current* registry (LIVE only when engine provenance=live, state not resync and registry transaction usable; otherwise persistent registry). No report timestamp/revision/freshness comparison. A malformed report/read/registry error yields prose `Error extracting layer isolation`. Stale/resync state does not reject the report; it only changes registry selection.

**B canonical graph:** only when no dedicated report, engine and dependency graph are truthy, and some state.modules match exact requested dotted name or prefix. It traverses hard and soft graph edges, counting outbound edges by type and collecting all crossing edges (inbound/outbound); no artifact consumption, clusters or policy evaluation. It does not check `resync_required`, graph family freshness or engine provenance. Literal `data_source="live_canonical_graph"` is assigned even to snapshot-hydrated engine. Runtime on experimental `pkg.core` returned this label, but output alone does not prove engine provenance. No revision/source identity in response. Error in hydration is not caught in this branch and may escape tool.

**C summary fallback:** when no dedicated report and graph path unavailable or target absent, reads global `<repo>_summary.json` and returns first `layer_index` entry whose layer equals report *leaf* name. This is a top-level summary index (module count, health status etc.), not isolation facts; nested request may resolve same leaf entry as unrelated layer. It ignores fields/compact/limits. Missing summary or entry returns prose. The summary can be historical, and no freshness proof is checked.

## HARDCODE_INVENTORY

CODE_PATH_PROVED: `graph_analytics._LAYER_RULES` maps prefixes: `tests.`→tests, `contextor.ui.`→ui, `contextor.cli`→cli, `contextor.core.domain.` and `contextor.core.api.`→contract, `contextor.core.reporting_engine.` and `contextor.core.reporting_layer.`→engine, `contextor.core.graph.`, `analysis.`, `symbol_engine.`, `hotspots.`, `facts.`, `reference.`, `single_file.`, `validator.`, `context.`→runtime, `contextor.core.git.` and `contextor.repo_generator.`→adapter. Unknown/empty IDs default to adapter. Prefix order is code order; `contextor.cli` has no trailing dot and may match unintended names. No repo-specific configuration or observed policy input. This classification is built for Contextor, not arbitrary package structures: experiment `pkg.*` falls into adapter. Its consumers include graph analytics module entries, visibility classification and `compute_cached_analytics.module_layers`; other callers use those cached facts. Hardcoded seven-category hierarchy in tool is independent of directory layout. Directory layer `pkg.core`, architectural category `adapter`, and allowed dependency direction are different concepts. This is an existing Contextor-specific semantic hardcode and cannot establish a project's real architecture policy.

## SEMANTIC_FACT_OWNERSHIP

`module_dependency_matrix`: generator combines confirmed artifact consumer→definer relationships (weight count, call/inheritance/import dep_types) with hard import edges (import-only weight=0). It is not simply import graph; soft edges excluded. `shared_usage_clusters`: pairwise Jaccard of sets of artifact IDs consumed by each module; measures consumer similarity, not dependency direction or layer boundary. `dependency_type_breakdown`: aggregate labels from matrix, including artifact usage and hard import. `boundary_violations` dedicated: tool traverses *all* matrix sources/targets present in report, maps current IDs, reads stored `modules[name].layer`, then applies hardcoded rank; no filter for requested target. For correctly scoped layer report matrix is internal-only because `_filter_scope` discards cross-scope consumer/definer and hard edges; violations need not mean crossing target directory. If wrong/global report selected by basename, they can concern wholly unrelated modules. `module_count` is len(report modules), not validated against requested selector. Fallback uses source/target inside membership on graph hard/soft edges and calls them boundary_violations while `evidence_scope` explicitly says cross_boundary_edges_not_policy_violations; dependency_types there counts outbound hard/soft edges, unlike dedicated call/import labels. Same field names do not mean equivalent facts.

`get_module_context` resolves one module and its canonical/report facts, `get_module_blast_radius` projects dependency impact from canonical state, `get_artifact_blast_radius` traces one artifact's consumers, and `analyze_layer` slices directory-scoped modules/edges/reports. These overlap in primitive graph/usage facts but have different direction/scope and no shared configured policy with this tool. No inference that one output certifies another's semantics.

## REPORT_IDENTITY

Lookup `<repo_basename>_<leaf>_graph_analytics.json` ignores full requested path and repository identity. Different nested layers ending in `core` and different repositories sharing basename collide; installation-wide output lookup can return another repo's report. Tool sets `layer=requested_layer`, `report_layer=leaf` without checking report scope, module IDs, module path prefix or repo identity. Existing report is selected before canonical state, so stale/historical report can override current graph. Compact IDs resolved against current registry: missing/retired IDs remain raw strings; `_resolve_cluster_ids` nevertheless sets `ids_resolved=true`, including partial/nonresolution. Matrix targets use same fallback; a raw ID may have no entry in report `modules`, silently suppressing violation. `tests/mcp/tools/test_get_layer_isolation_registry_reuse.py` proves live registry reuse and fallback selection but does not prove cross-revision ID parity.

## CLUSTER_COMPLETENESS

Generator's `build_jaccard_clusters` uses each consumer's set of artifact IDs, Jaccard >=0.30 pair eligibility, deterministic greedy complete-linkage assembly, minimum 2, maximum 25 per emitted cluster; oversized cluster is trimmed to 25 (dropped modules not reconsidered), and clusters with no adjacency are omitted. Each cluster carries shared_artifact_count, mean pair similarity, shared_ratio, but `shared_artifact_keys` is capped at 20 regardless of output max. No cluster-count limit in this graph-analytics generator; separate `artifact_usage_report` has MAX_CLUSTERS=30 and is a different projection. Generator stores compact IDs and full generated cluster list, but underlying algorithm omits singleton/trimmed memberships and shared keys >20. `clusters.total` in dedicated MCP response is number *stored in report*, not number of all possible similar groups or current canonical shared_usage_clusters. `max_clusters=None,compact=False` recovers all stored clusters only, not algorithmically omitted facts. Canonical state can separately hold shared_usage_clusters (same builder family), but this tool does not reuse it in graph fallback, and it ignores its freshness. Graph fallback `total=0,available=false` means cluster analysis unavailable, not zero clusters; dedicated `total=0` means stored report has none, with no explicit availability marker.

## OUTPUT_FIELD_INVENTORY

Dedicated: layer=request string, report_layer=leaf, data_source=report path, module_count=report key/default 0, clusters total/truncated/evidence or items, dependency_types=stored call/import/inheritance breakdown, boundary_violations total/truncated/evidence or items, optional expand only when compact truncated. No revision/availability/evidence_scope/policy provenance/ID resolution summary. Graph fallback: same top-level keys, data_source constant live_canonical_graph, module_count=matched canonical modules, clusters available=false and zero items, dependency_types hard/soft outbound counts, boundary_violations crossing-edge records with direction/type/evidence_scope. Summary fallback: raw layer_index row (typically layer, module_count, status, cycles_count, hotspot_count, computation_mode), lacks dedicated schema and ignores projection. Runtime default dedicated `pkg`: 2 modules, zero stored clusters/violations, call=1/import=1. Runtime graph `pkg.core`: 1 matched module, 2 inbound hard edges, 0 outbound. `fields=[]` produced only injector diagnostics, not `{}` in public MCP response.

## OUTPUT_BUDGET

Defaults 8/10 per collection, compact cap 3 with total/truncated/expand. Dedicated report JSON and full matrix-derived violations are materialized before fields projection/bounding; each selected cluster may include up to 25 module IDs and 20 artifact keys, so nested payload size is not fixed. No allow_large_output or pagination. Expand instructions `compact=false,max_*=None` recover stored lists but not omitted cluster members/keys; multiple independent collections need both max args. Summary path bypasses all limits. Global diagnostics injector adds current diagnostics to JSON unless nonempty fields, mixing historical report facts with current diagnostics; `fields=[]` triggers injector. Generic >15 KiB guard may return confirmation_required with retry suggesting narrower projection/semantic filter, but tool has no allow_large_output; cannot guarantee a complete large output through this tool. No dedicated per-response byte budgeting.

## RUNTIME_EVIDENCE

DIRECT_EVIDENCE: thirteen read-only MCP calls below, no analyses. Dedicated report for `pkg` is `C:\Temp\Contextor_Repo\output\MCP16_D2_20261209_01_pkg_graph_analytics.json`. Nested `pkg.core` used graph fallback with inbound edges from main and pkg.__init__. Requested `contextor` and absolute `contextor/core` used graph fallback on production repo without mutation; narrow request took 18.8 s for contextor, indicating substantial cost but not isolated phase timing. `unknown` returned prose. Unknown fields yielded JSON error. 0 and -1 limits removed two boundary edge items, total=2/truncated=true/expand present. Report path in a different repo's output confirms global report placement, not necessarily wrong-report selection in this case.

## PROFILER_COVERAGE

`get_layer_isolation.py` has no local trace events or timers. Generic MCP wrapper has CALL_START, IMPLEMENTATION_END, DIAGNOSTICS_END, TELEMETRY_END, CALL_END/FAIL and total elapsed; this does not isolate normalization, basename lookup, read/JSON decode, hydration, registry acquisition, ID mapping, matrix traversal, hardcoded rank evaluation, cluster resolution, graph traversal, summary fallback, projection or serialization. Graph analytics generator has progress checkpoints for matrix/clusters and program start/end events, but these measure generation when an analysis runs, not this tool's report read. Dedicated, graph and summary branches have different costs and no branch-tagged profiler event. Profiler not run.

## AGENT_EXPERIENCE

A caller cannot equate `boundary_violations` across branches or certify a dependency against real project policy from this tool. Dedicated result can be historical, may map IDs with newer registry, and has no report revision or requested-scope validation. Graph fallback clearly labels crossings as non-policy evidence but misleadingly labels source live even for snapshot; summary fallback is a different shape. Empty clusters mean different things by branch. To decide an architectural violation, an agent needs an independently specified policy and source/revision identity, not merely this field name.

## RAW_RESPONSES

### pkg_default

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg"}`  
Client start/end: 2026-12-10T09:00:47.988Z / 2026-12-10T09:00:48.498Z; elapsed 510 ms; UTF-8 bytes 1295.

```json
{
  "layer": "pkg",
  "report_layer": "pkg",
  "data_source": "C:\\Temp\\Contextor_Repo\\output\\MCP16_D2_20261209_01_pkg_graph_analytics.json",
  "module_count": 2,
  "clusters": {
    "total": 0,
    "truncated": false,
    "evidence": []
  },
  "dependency_types": {
    "call": 1,
    "import": 1
  },
  "boundary_violations": {
    "total": 0,
    "truncated": false,
    "evidence": []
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

### pkg_full

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg","compact":false}`  
Client start/end: 2026-12-10T09:00:48.499Z / 2026-12-10T09:00:48.852Z; elapsed 353 ms; UTF-8 bytes 1289.

```json
{
  "layer": "pkg",
  "report_layer": "pkg",
  "data_source": "C:\\Temp\\Contextor_Repo\\output\\MCP16_D2_20261209_01_pkg_graph_analytics.json",
  "module_count": 2,
  "clusters": {
    "total": 0,
    "truncated": false,
    "items": []
  },
  "dependency_types": {
    "call": 1,
    "import": 1
  },
  "boundary_violations": {
    "total": 0,
    "truncated": false,
    "items": []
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

### pkg_unlimited

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg","compact":false,"max_clusters":null,"max_boundary_violations":null}`  
Client start/end: 2026-12-10T09:00:48.853Z / 2026-12-10T09:00:49.175Z; elapsed 322 ms; UTF-8 bytes 1289.

```json
{
  "layer": "pkg",
  "report_layer": "pkg",
  "data_source": "C:\\Temp\\Contextor_Repo\\output\\MCP16_D2_20261209_01_pkg_graph_analytics.json",
  "module_count": 2,
  "clusters": {
    "total": 0,
    "truncated": false,
    "items": []
  },
  "dependency_types": {
    "call": 1,
    "import": 1
  },
  "boundary_violations": {
    "total": 0,
    "truncated": false,
    "items": []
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

### pkg_empty_fields

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg","fields":[]}`  
Client start/end: 2026-12-10T09:00:49.175Z / 2026-12-10T09:00:49.542Z; elapsed 367 ms; UTF-8 bytes 900.

```json
{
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

### pkg_narrow

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg","fields":["layer","report_layer","data_source","module_count"]}`  
Client start/end: 2026-12-10T09:00:49.542Z / 2026-12-10T09:00:49.817Z; elapsed 275 ms; UTF-8 bytes 166.

```json
{
  "layer": "pkg",
  "report_layer": "pkg",
  "data_source": "C:\\Temp\\Contextor_Repo\\output\\MCP16_D2_20261209_01_pkg_graph_analytics.json",
  "module_count": 2
}
```

### nested

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg.core"}`  
Client start/end: 2026-12-10T09:00:49.817Z / 2026-12-10T09:00:50.767Z; elapsed 950 ms; UTF-8 bytes 1598.

```json
{
  "layer": "pkg.core",
  "report_layer": "core",
  "data_source": "live_canonical_graph",
  "module_count": 1,
  "clusters": {
    "total": 0,
    "truncated": false,
    "available": false,
    "evidence": []
  },
  "dependency_types": {
    "hard": 0,
    "soft": 0
  },
  "boundary_violations": {
    "total": 2,
    "truncated": false,
    "evidence_scope": "cross_boundary_edges_not_policy_violations",
    "evidence": [
      {
        "from": "main",
        "to": "pkg.core",
        "edge_type": "hard",
        "direction": "inbound"
      },
      {
        "from": "pkg.__init__",
        "to": "pkg.core",
        "edge_type": "hard",
        "direction": "inbound"
      }
    ]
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

### unknown

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"unknown"}`  
Client start/end: 2026-12-10T09:00:50.767Z / 2026-12-10T09:00:51.453Z; elapsed 686 ms; UTF-8 bytes 142.

```
Layer 'unknown' has no dedicated report and is not present in the global top-level layer index. Run analyze_layer for this nested layer first.
```

### bad_fields

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg","fields":["wrong"]}`  
Client start/end: 2026-12-10T09:00:51.454Z / 2026-12-10T09:00:51.868Z; elapsed 414 ms; UTF-8 bytes 263.

```json
{
  "error": "Unsupported fields for get_layer_isolation",
  "unknown_fields": [
    "wrong"
  ],
  "allowed_fields": [
    "boundary_violations",
    "clusters",
    "data_source",
    "dependency_types",
    "layer",
    "module_count",
    "report_layer"
  ]
}
```

### contextor_graph

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","layer_name":"contextor","fields":["layer","report_layer","data_source","module_count","clusters"]}`  
Client start/end: 2026-12-10T09:01:29.876Z / 2026-12-10T09:01:48.703Z; elapsed 18827 ms; UTF-8 bytes 225.

```json
{
  "layer": "contextor",
  "report_layer": "contextor",
  "data_source": "live_canonical_graph",
  "module_count": 334,
  "clusters": {
    "total": 0,
    "truncated": false,
    "available": false,
    "evidence": []
  }
}
```

### contextor_absolute

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","layer_name":"C:\\Temp\\Contextor_Repo\\contextor\\core","fields":["layer","report_layer","data_source","module_count"]}`  
Client start/end: 2026-12-10T09:01:48.704Z / 2026-12-10T09:01:49.248Z; elapsed 544 ms; UTF-8 bytes 121.

```json
{
  "layer": "contextor.core",
  "report_layer": "core",
  "data_source": "live_canonical_graph",
  "module_count": 259
}
```

### nested_zero

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg.core","max_clusters":0,"max_boundary_violations":0}`  
Client start/end: 2026-12-10T09:02:18.709Z / 2026-12-10T09:02:19.409Z; elapsed 700 ms; UTF-8 bytes 1416.

```json
{
  "layer": "pkg.core",
  "report_layer": "core",
  "data_source": "live_canonical_graph",
  "module_count": 1,
  "clusters": {
    "total": 0,
    "truncated": false,
    "available": false,
    "evidence": []
  },
  "dependency_types": {
    "hard": 0,
    "soft": 0
  },
  "boundary_violations": {
    "total": 2,
    "truncated": true,
    "evidence_scope": "cross_boundary_edges_not_policy_violations",
    "evidence": [],
    "expand": {
      "compact": false,
      "max_boundary_violations": null
    }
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

### nested_negative

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"pkg.core","max_clusters":-1,"max_boundary_violations":-1}`  
Client start/end: 2026-12-10T09:02:19.410Z / 2026-12-10T09:02:19.912Z; elapsed 502 ms; UTF-8 bytes 1416.

```json
{
  "layer": "pkg.core",
  "report_layer": "core",
  "data_source": "live_canonical_graph",
  "module_count": 1,
  "clusters": {
    "total": 0,
    "truncated": false,
    "available": false,
    "evidence": []
  },
  "dependency_types": {
    "hard": 0,
    "soft": 0
  },
  "boundary_violations": {
    "total": 2,
    "truncated": true,
    "evidence_scope": "cross_boundary_edges_not_policy_violations",
    "evidence": [],
    "expand": {
      "compact": false,
      "max_boundary_violations": null
    }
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

### outside

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","layer_name":"C:\\Temp\\Contextor_Repo\\contextor"}`  
Client start/end: 2026-12-10T09:02:19.913Z / 2026-12-10T09:02:20.068Z; elapsed 155 ms; UTF-8 bytes 79.

```
Error: Layer path 'C:\Temp\Contextor_Repo\contextor' is outside the repository.
```

## UNKNOWN

No runtime summary-fallback witness without modifying reports/state; code path establishes behavior. No runtime wrong-report collision witness; code establishes collision possibility. Exact current provenance/revision of experimental graph engine is not exposed by this response, so snapshot provenance is not asserted from label. Private storage not accessed. Exact status of each report's source revision is not recorded here. No tests run.

## FILES_CHANGED

None (source/test/docs). Only walkthrough.md overwritten.

ACTUAL_DIFF=DIFFS=NONE

