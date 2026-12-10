# MCP-24-D1 — query_canonical_projection

Discovery only, 2026-12-10. Evidence labels: DIRECT_EVIDENCE = saved MCP response; CODE_PATH_PROVED = inspected implementation; CONTRACT_PROVED = existing declared contract; INFERENCE = reasoned consequence; UNKNOWN = not established. No new analysis job, production edit, test, profiler, restart, or private storage access.

## EXECUTION_AUTHORITY

CODE_PATH_PROVED: `contextor/mcp/tools/query_canonical_projection.py` resolves `repo_path`, calls `mcp_runtime.get_or_init_engine(root)`, then passes `engine.state` to `execute_projection`. Request validation follows engine acquisition. A malformed request can therefore incur LIVE probing, cached-engine reuse, or snapshot hydration and possible legacy migration before validation. An unavailable engine produces `canonical_state_unavailable` even if request syntax is invalid. The tool has no explicit directory-existence gate.

CODE_PATH_PROVED: runtime acquisition first attempts a matching LIVE connection and refreshes the cached engine to its revision; if LIVE is unavailable it can reuse an existing cached engine, otherwise load a snapshot. The query DSL does not call LIVE IPC `canonical_query`, which is a separate operation under the LIVE owner's lock with an outer revision. The DSL executes locally on the selected engine state after acquisition lock release. Its response has no revision, provenance, authority identity, workspace-sync result, or family freshness. Runtime evidence from a specialist call reports snapshot provenance and revision 3 for the experiment, but the DSL response itself cannot attest that identity. No query-scoped generation receipt was found; a concurrent mutation of the shared state object is not universally ruled out by the DSL boundary. This is a guarantee limit, not an observed torn read.

## VALIDATION_EDGE_CASES

CODE_PATH_PROVED: `validate_request` checks object structure, top-level keys, required fields, version pair, root, filters, select, and limits, returning structured `status:error` for many invalid requests. Omission of both versions defaults to 1.0/1.0. Versions and operators must match contract metadata. `limit` is integer 1–200. Runtime shows unknown select field → `unknown_field`, string field with `gt` → `invalid_operator_for_type`, schema null → `unsupported_schema_version`, 201 → `invalid_limit`.

DIRECT_EVIDENCE/CODE_PATH_PROVED: explicit `language_version:null` with `schema_version:"1.0"` reaches an assertion and yields a tool error with no explanatory suffix. A list `schema_version` reaches set membership and raises an unstructured `unhashable type: 'list'` tool error. These are validation holes, not documented structured error variants. The request-byte budget is checked after some structural/version operations; therefore malformed oversized objects can fail earlier for another reason. No runtime tests of all malformed types were performed.

## CANONICAL_FACT_OWNERSHIP

| Fact | Canonical producer and DSL transform | Specialist comparison | Classification |
|---|---|---|---|
| Module identity/path/imports | `state.modules`; `module_records` copies module fields and materializes each ImportRef | `get_module_context` reads canonical module and graph facts | Shared state, different projection. DSL `module_id` was `pkg.core`; `get_artifacts_for_module` used registry ID `3/1`. The two IDs are not interchangeable. |
| Artifact identity/kind/signature | `state.artifacts[*].own_symbols`; DSL derives full_name, kind, signature | `get_artifacts_for_module` projects registry IDs and richer facts; `lookup_artifact_by_symbol` resolves symbols | Related canonical facts with different identity and coverage. DSL has no artifact ID or lineage. Kind may be ambiguous when category evidence is zero or multiple. |
| Artifact consumers | `extract_api_consumers` produces static confirmed module names/count in artifact usage state; `artifact_records` copies consumers/count | `get_artifacts_for_module`, `get_artifact_blast_radius` expose consumers with evidence scope, downstream/layer context and freshness | Shared consumer state projected differently. Experiment agrees on two consumers; specialist states `direct_static_artifact_consumption`. DSL has no evidence-scope or revision field. |
| Hard/soft dependency | Graph `hard_edges`/`soft_edges`; `dependency_records` flattens edge tuple | `get_module_context` outbound dependencies, `get_module_blast_radius` graph reachability | Shared graph basis, different semantics: a direct edge is not a blast radius or proof of transitive impact. |
| Discovery/search | DSL exact/contains predicates on materialized rows | `search_artifacts` performs search with its own result shaping | Similar search intent does not prove identical match/ranking/completeness. |

CODE_PATH_PROVED: `extract_api_consumers` deduplicates confirmed static consumer module names and sets total to resulting list length in the ordinary producer; ambiguous short-name calls are excluded. It contains project-name exclusions `core.api_consumers` and `contextor.core.api.api_consumers`, an existing semantic hardcode relevant to this fact family. No production change was made. A DSL dependency record is a graph edge; `get_artifact_blast_radius` in the experiment reports zero downstream module reachability despite two direct consumers. Those outputs address different questions.

## FRESHNESS_AND_NEGATIVE_RESULTS

CODE_PATH_PROVED: `execute_projection` fully builds records, filters them, then checks `module_current_truth` for every matched row's module (or dependency endpoints), before applying top-level `limit`. Any matched stale/unavailable module blocks the entire result. Unmatched or absent modules are not checked. Artifact consumer modules are not individually freshness checked by the artifact row gate. `module_current_truth` defaults missing parse-freshness metadata to fresh/current; it is a module parse truth gate, not a proof of all family freshness or workspace synchronization. The DSL has no direct `resync_required` gate or authority receipt.

DIRECT_EVIDENCE: nonexistent module filter returned `status:ok,total_matches:0`. That means no match among the selected state's materialized records, not proof that the module does not exist in current workspace or that the canonical model has complete coverage. If graph state is absent, dependency builder returns an empty list, also allowing a zero-match success. The success response does not distinguish these cases.

## NESTED_EVIDENCE_COMPLETENESS

CODE_PATH_PROVED: v1.0 returns selected nested imports/consumers without per-field evidence cap. v1.1 uses `evidence_limit` (default 3, 0 permitted, null requests full nested list) and adds `imports_truncated`/`consumers_truncated` plus an `expand.retry_with_full_evidence` request when nested evidence was cut. The retry changes evidence_limit to null; it is not pinned to source revision and can still be top-level limited or output-guarded. `select:[]` expands all root fields, so seemingly narrow queries can carry nested evidence.

DIRECT_EVIDENCE: experiment module `pkg.__init__` had import_count 1; v1.1 with 0 emitted [] and `imports_truncated:true`, with null emitted the import and false. A Contextor artifact had consumer_count 13; default emitted three and true, null emitted 13 and false. Normal artifact producer count/list parity is established in its current code path, but DSL projection does not verify parity for legacy or malformed state: it copies `consumer_count.total` and consumers independently. `consumers_truncated:false` under null proves only that no DSL cap was applied to the present list, not that upstream evidence was complete. Count filters operate on the materialized list length, potentially differing from declared consumer_count if state is inconsistent. No such inconsistency was observed in runtime.

## EXECUTION_COST

CODE_PATH_PROVED: each request builds and sorts the entire chosen root collection before predicate matching; `limit` is applied after full scan and matched-row freshness checks. For artifacts, nested consumer lists are copied into records even when not selected. For modules, every ImportRef is materialized even when `select` omits imports. Dependencies flatten all hard and soft graph edges. On matched rows the truth probe runs once to identify stale modules and again to assemble stale details if needed. No index-backed equality lookup, offset cursor, streaming scan, or query plan is present. Thus top-level `limit:1` reduces emitted rows, not root materialization or filter cost. Client times below include MCP wrapper/diagnostics and are not profiler measurements.

DIRECT_EVIDENCE: Contextor modules count 716 in a broad query with limit 1. Increasing only limit to 200 yielded `confirmation_required` at estimated 17,295 bytes versus 15,360 threshold, rather than a 200-row result. The sample does not quantify algorithmic complexity beyond the code path.

## RUNTIME_EVIDENCE

All calls were read-only and used existing experimental and Contextor canonical states. No new analysis job was started. Exact arguments, raw outputs, UTF-8 bytes and client wall times are preserved in RAW_RESPONSES. The byte counts use Buffer UTF-8 on raw returned text, not TextEncoder. Key observations: experimental `pkg.__init__` import points one level to `core.answer`; `pkg.core::answer` has consumers `main` and `pkg.__init__`; graph contains hard `pkg.__init__ -> pkg.core`. Contextor state has observed soft `contextor.mcp.query_helpers -> contextor.mcp.analysis_jobs` and hard reverse edge. Specialist blast output additionally identifies canonical revision 3, snapshot provenance, verified workspace sync and static-consumption scope for experiment; the DSL omits these metadata. Runtime did not test stale/LKG/resync, mutation concurrency, or failure injection.

## OUTPUT_FIELD_INVENTORY

DSL success: `status`, `schema_version`, `language_version`, `root`, `total_matches`, `returned`, `limit`, `truncated`, `results`; conditional `expand` for v1.1 nested cuts. `total_matches` counts predicate matches in current materialized model before top-level limit; `returned` counts emitted rows. `truncated` covers top-level limit only; nested truncation has separate companion fields when those nested fields are selected. `select:[]` yields all root fields. Filter/select syntax and row keys are declared by MCP-23 contract and are not relisted here.

Missing for agent use: source authority and revision, workspace/family freshness, negative-result coverage, stable continuation cursor, record IDs interoperable with registry tools, consumer evidence scope, and explicit distinction between canonical-data absence and no predicate match. Generic diagnostics injected by MCP wrapper are present in many raw responses but refer to current diagnostic state, not necessarily the exact DSL fact generation; their verbosity can exceed the tiny selected result.

## OUTPUT_BUDGET

CODE_PATH_PROVED: contract limits request bytes and filter/select counts, top-level `limit` at 200, and v1.1 nested `evidence_limit`; the generic MCP output guard imposes a separate ~15 KiB warning threshold. The tool has no `allow_large_output` argument and no pagination/offset. No guarantee that `evidence_limit:null` returns data if the generic guard intervenes. `expand.retry_with_full_evidence` is a convenient request template, not a lossless resume token. `confirmation_required` recommends narrowing projection/filter, which can fail to retrieve a broad complete set when no meaningful partition key is known. A `limit:1` call still reports total_matches 716 without yielding all names. There is no final per-row size cap for selected nested lists in v1.0 or v1.1 null mode.

## PROFILER_COVERAGE

CODE_PATH_PROVED: generic MCP wrapper has request/call telemetry and diagnostics/output phases from prior MCP-16–23 inventory. The query tool contains no dedicated profiler event for engine acquisition, LIVE probe/snapshot hydration attributable to this tool, request validation, whole-root record materialization/sort, predicate scan, matched-row truth checks, nested evidence slicing, projection serialization, or generic output guard. Runtime acquisition may be covered by shared engine/LIVE spans but cannot isolate this DSL request's local execution. Client wall time measures response delivery and wrappers; it is not a decomposition of query CPU or snapshot/LIVE time. The LIVE IPC `canonical_query` timing, where present, is a different execution path. Profiler was not run.

## AGENT_EXPERIENCE

A narrow DSL projection is compact in selected facts but generic diagnostics may dominate its MCP response. `module_id` and registry ID use different identity schemes, requiring explicit translation before chaining specialist tools. Exact equality and `total_matches` are useful for model inventory, yet zero matches cannot certify workspace absence. v1.1 nested truncation is visible and supplies a retry shape, while top-level truncation lacks a cursor and full expansion can hit the generic guard. The tool does not attest freshness/provenance of the facts it returns, so a specialist answer with `state_freshness` is needed for authority-sensitive decisions. Invalid-version types currently escape structured error handling. These are observed contract/agent limitations, not recommendations to modify production in this discovery task.

## RAW_RESPONSES

The following are exact argument objects and raw tool response texts captured before interpretation. Times are client wall time measured around each tool call; bytes are UTF-8 length of raw text. JSON code fences preserve response text content; raw tool errors are preserved as returned.

### module_exact

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[{"field":"module_name","operator":"eq","value":"pkg.__init__"}],"select":["module_name","module_id","import_count"]}}`

Client time: 432 ms. Raw UTF-8: 1199 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "modules",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "module_name": "pkg.__init__",
      "module_id": "pkg.__init__",
      "import_count": 1
    }
  ],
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

### module_imports_v1

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[{"field":"module_name","operator":"eq","value":"pkg.__init__"}],"select":["module_name","imports","import_count"]}}`

Client time: 359 ms. Raw UTF-8: 1409 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "modules",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "module_name": "pkg.__init__",
      "imports": [
        {
          "module": "core",
          "level": 1,
          "names": [
            "answer"
          ],
          "is_from_import": true,
          "is_local": false,
          "type_only": false
        }
      ],
      "import_count": 1
    }
  ],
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

### module_imports_v11_zero

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":"1.1","language_version":"1.1","root":"modules","filters":[{"field":"module_name","operator":"eq","value":"pkg.__init__"}],"select":["module_name","imports","import_count"],"evidence_limit":0}}`

Client time: 282 ms. Raw UTF-8: 1716 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "modules",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "expand": {
    "available": true,
    "reason": "Nested evidence truncated by evidence_limit.",
    "retry_with_full_evidence": {
      "schema_version": "1.1",
      "language_version": "1.1",
      "root": "modules",
      "filters": [
        {
          "field": "module_name",
          "operator": "eq",
          "value": "pkg.__init__"
        }
      ],
      "select": [
        "module_name",
        "imports",
        "import_count"
      ],
      "evidence_limit": null
    }
  },
  "results": [
    {
      "module_name": "pkg.__init__",
      "imports": [],
      "import_count": 1,
      "imports_truncated": true
    }
  ],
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

### module_imports_v11_full

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":"1.1","language_version":"1.1","root":"modules","filters":[{"field":"module_name","operator":"eq","value":"pkg.__init__"}],"select":["module_name","imports","import_count"],"evidence_limit":null}}`

Client time: 310 ms. Raw UTF-8: 1443 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "modules",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "module_name": "pkg.__init__",
      "imports": [
        {
          "module": "core",
          "level": 1,
          "names": [
            "answer"
          ],
          "is_from_import": true,
          "is_local": false,
          "type_only": false
        }
      ],
      "import_count": 1,
      "imports_truncated": false
    }
  ],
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

### artifact_experiment

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"artifacts","filters":[{"field":"full_name","operator":"eq","value":"pkg.core::answer"}],"select":["full_name","kind","signature","consumer_data_available","consumer_count","consumers"]}}`

Client time: 300 ms. Raw UTF-8: 1339 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "artifacts",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "full_name": "pkg.core::answer",
      "kind": "function",
      "signature": "def answer()",
      "consumer_data_available": true,
      "consumer_count": 2,
      "consumers": [
        "main",
        "pkg.__init__"
      ]
    }
  ],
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

### dependency_experiment

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"dependencies","filters":[{"field":"source","operator":"eq","value":"pkg.__init__"},{"field":"target","operator":"eq","value":"pkg.core"}],"select":[]}}`

Client time: 299 ms. Raw UTF-8: 1194 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "dependencies",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "source": "pkg.__init__",
      "target": "pkg.core",
      "edge_type": "hard"
    }
  ],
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

### artifact_v11_default

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":"1.1","language_version":"1.1","root":"artifacts","filters":[{"field":"full_name","operator":"eq","value":"pkg.core::answer"}],"select":["full_name","consumer_count","consumers"]}}`

Client time: 355 ms. Raw UTF-8: 1275 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "artifacts",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "full_name": "pkg.core::answer",
      "consumer_count": 2,
      "consumers": [
        "main",
        "pkg.__init__"
      ],
      "consumers_truncated": false
    }
  ],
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

### artifact_v11_full

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":"1.1","language_version":"1.1","root":"artifacts","filters":[{"field":"full_name","operator":"eq","value":"pkg.core::answer"}],"select":["full_name","consumer_count","consumers"],"evidence_limit":null}}`

Client time: 298 ms. Raw UTF-8: 1275 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "artifacts",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "full_name": "pkg.core::answer",
      "consumer_count": 2,
      "consumers": [
        "main",
        "pkg.__init__"
      ],
      "consumers_truncated": false
    }
  ],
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

### broad_limit_one

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"root":"modules","filters":[],"select":["module_name"],"limit":1}}`

Client time: 569 ms. Raw UTF-8: 1797 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "modules",
  "total_matches": 716,
  "returned": 1,
  "limit": 1,
  "truncated": true,
  "results": [
    {
      "module_name": "contextor.__init__"
    }
  ],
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

### broad_gt200

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"root":"modules","filters":[],"select":["module_name"],"limit":200}}`

Client time: 512 ms. Raw UTF-8: 1898 bytes. Tool isError: false.

```text
{
  "status": "confirmation_required",
  "reason": "Estimated output exceeds the recommended context size.",
  "estimated_output_bytes": 17295,
  "estimated_output_kib": 16.8896484375,
  "warning_threshold_bytes": 15360,
  "warning_threshold_kib": 15.0,
  "retry_instruction": "Repeat the same call with a narrower projection or semantic filter.",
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

### no_matches

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[{"field":"module_name","operator":"eq","value":"does.not.exist"}],"select":["module_name"]}}`

Client time: 294 ms. Raw UTF-8: 1088 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "modules",
  "total_matches": 0,
  "returned": 0,
  "limit": 20,
  "truncated": false,
  "results": [],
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

### select_all_small

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[{"field":"module_name","operator":"eq","value":"pkg.core"}],"select":[]}}`

Client time: 297 ms. Raw UTF-8: 1242 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "modules",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "module_name": "pkg.core",
      "module_id": "pkg.core",
      "path": "pkg\\core.py",
      "import_count": 0,
      "imports": []
    }
  ],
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

### unknown_field

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[],"select":["nonexistent"]}}`

Client time: 211 ms. Raw UTF-8: 324 bytes. Tool isError: false.

```text
{
  "status": "error",
  "error": {
    "code": "unknown_field",
    "message": "Unknown select field.",
    "path": "select[0]",
    "details": {
      "field": "nonexistent",
      "allowed_fields": [
        "import_count",
        "imports",
        "module_id",
        "module_name",
        "path"
      ]
    }
  }
}
```

### invalid_operator

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[{"field":"module_name","operator":"gt","value":"pkg"}],"select":["module_name"]}}`

Client time: 621 ms. Raw UTF-8: 395 bytes. Tool isError: false.

```text
{
  "status": "error",
  "error": {
    "code": "invalid_operator_for_type",
    "message": "Operator is not allowed for this field.",
    "path": "filters[0].operator",
    "details": {
      "field": "module_name",
      "operator": "gt",
      "allowed_operators": [
        "eq",
        "neq",
        "contains",
        "starts_with",
        "ends_with",
        "in"
      ]
    }
  }
}
```

### null_language

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":"1.0","language_version":null,"root":"modules","filters":[],"select":["module_name"]}}`

Client time: 1209 ms. Raw UTF-8: 49 bytes. Tool isError: true.

```text
Error calling tool 'query_canonical_projection': 
```

### specialist_artifacts

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","module_name":"pkg.core","symbol_filter":"answer","compact":false,"limit":1,"evidence_limit":null}`

Client time: 351 ms. Raw UTF-8: 1479 bytes. Tool isError: false.

```text
{
  "module": "pkg.core",
  "module_id": "3/1",
  "artifact_count": 1,
  "total_artifact_count": 1,
  "truncated": false,
  "symbol_filter": "answer",
  "data_sources": [
    "live_symbol_state"
  ],
  "complete_symbol_catalog": true,
  "artifacts": {
    "A3/1": {
      "artifact_id": "A3/1",
      "symbol": "answer",
      "full_name": "pkg.core::answer",
      "kind": "function",
      "signature": "def answer()",
      "consumers": {
        "total": 2,
        "truncated": false,
        "items": [
          "main",
          "pkg.__init__"
        ]
      }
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

### specialist_module

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","module_name":"pkg.__init__","fields":["module","dependencies_outbound_who_i_call"]}`

Client time: 305 ms. Raw UTF-8: 193 bytes. Tool isError: false.

```text
{
  "module": "pkg.__init__",
  "dependencies_outbound_who_i_call": {
    "evidence": {
      "pkg.core": [
        "hard_dependency"
      ]
    },
    "total": 1,
    "truncated": false
  }
}
```

### soft_edge

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"root":"dependencies","filters":[{"field":"source","operator":"eq","value":"contextor.mcp.query_helpers"},{"field":"target","operator":"eq","value":"contextor.mcp.analysis_jobs"}],"select":[]}}`

Client time: 442 ms. Raw UTF-8: 1880 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "dependencies",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "source": "contextor.mcp.query_helpers",
      "target": "contextor.mcp.analysis_jobs",
      "edge_type": "soft"
    }
  ],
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

### hard_edge

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"root":"dependencies","filters":[{"field":"source","operator":"eq","value":"contextor.mcp.analysis_jobs"},{"field":"target","operator":"eq","value":"contextor.mcp.query_helpers"}],"select":[]}}`

Client time: 488 ms. Raw UTF-8: 1880 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.0",
  "language_version": "1.0",
  "root": "dependencies",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "source": "contextor.mcp.analysis_jobs",
      "target": "contextor.mcp.query_helpers",
      "edge_type": "hard"
    }
  ],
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

### consumer_default

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"schema_version":"1.1","language_version":"1.1","root":"artifacts","filters":[{"field":"full_name","operator":"eq","value":"contextor.core.analysis.state_manager::module_current_truth"}],"select":["full_name","consumer_count","consumers"]}}`

Client time: 721 ms. Raw UTF-8: 2639 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "artifacts",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "expand": {
    "available": true,
    "reason": "Nested evidence truncated by evidence_limit.",
    "retry_with_full_evidence": {
      "schema_version": "1.1",
      "language_version": "1.1",
      "root": "artifacts",
      "filters": [
        {
          "field": "full_name",
          "operator": "eq",
          "value": "contextor.core.analysis.state_manager::module_current_truth"
        }
      ],
      "select": [
        "full_name",
        "consumer_count",
        "consumers"
      ],
      "evidence_limit": null
    }
  },
  "results": [
    {
      "full_name": "contextor.core.analysis.state_manager::module_current_truth",
      "consumer_count": 13,
      "consumers": [
        "contextor.core.canonical_state_query.runtime",
        "contextor.core.lineage_query.live_query",
        "contextor.core.reference.module_usage_reuse"
      ],
      "consumers_truncated": true
    }
  ],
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

### consumer_full

Arguments: `{"repo_path":"C:\\Temp\\Contextor_Repo","request":{"schema_version":"1.1","language_version":"1.1","root":"artifacts","filters":[{"field":"full_name","operator":"eq","value":"contextor.core.analysis.state_manager::module_current_truth"}],"select":["full_name","consumer_count","consumers"],"evidence_limit":null}}`

Client time: 1002 ms. Raw UTF-8: 2616 bytes. Tool isError: false.

```text
{
  "status": "ok",
  "schema_version": "1.1",
  "language_version": "1.1",
  "root": "artifacts",
  "total_matches": 1,
  "returned": 1,
  "limit": 20,
  "truncated": false,
  "results": [
    {
      "full_name": "contextor.core.analysis.state_manager::module_current_truth",
      "consumer_count": 13,
      "consumers": [
        "contextor.core.canonical_state_query.runtime",
        "contextor.core.lineage_query.live_query",
        "contextor.core.reference.module_usage_reuse",
        "contextor.core.single_file.builders.layer0_builders",
        "contextor.core.single_file.builders.layer2_builders",
        "contextor.mcp.query_helpers",
        "contextor.mcp.tools.contextor_fact_lineage",
        "contextor.mcp.tools.get_module_blast_radius",
        "contextor.mcp.tools.get_project_architecture",
        "contextor.mcp.tools.get_symbol_call_context",
        "tests.test_live_e2e_corrections",
        "tests.test_symbol_call_facts",
        "tests.test_syntax_diagnostics_full_analysis"
      ],
      "consumers_truncated": false
    }
  ],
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

### schema_null

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":null,"language_version":"1.0","root":"modules","filters":[],"select":["module_name"]}}`

Client time: 334 ms. Raw UTF-8: 249 bytes. Tool isError: false.

```text
{
  "status": "error",
  "error": {
    "code": "unsupported_schema_version",
    "message": "Unsupported schema version.",
    "path": "schema_version",
    "details": {
      "supported_versions": [
        "1.0",
        "1.1"
      ]
    }
  }
}
```

### schema_list

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"schema_version":["1.0"],"language_version":"1.0","root":"modules","filters":[],"select":["module_name"]}}`

Client time: 1392 ms. Raw UTF-8: 109 bytes. Tool isError: true.

```text
Error calling tool 'query_canonical_projection': cannot use 'list' as a set element (unhashable type: 'list')
```

### over_limit

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","request":{"root":"modules","filters":[],"select":["module_name"],"limit":201}}`

Client time: 359 ms. Raw UTF-8: 195 bytes. Tool isError: false.

```text
{
  "status": "error",
  "error": {
    "code": "invalid_limit",
    "message": "limit must be an integer from 1 to 200.",
    "path": "limit",
    "details": {
      "max_limit": 200
    }
  }
}
```

### missing_repo

Arguments: `{"repo_path":"C:\\Temp\\MCP24_NONEXISTENT","request":{"root":"modules","filters":[],"select":["module_name"]}}`

Client time: 149 ms. Raw UTF-8: 264 bytes. Tool isError: false.

```text
{
  "status": "error",
  "error": {
    "code": "canonical_state_unavailable",
    "message": "No live canonical state is available. Run analyze_project first.",
    "path": "repo_path",
    "details": {
      "repo_path": "C:\\Temp\\MCP24_NONEXISTENT"
    }
  }
}
```

### specialist_blast

Arguments: `{"repo_path":"C:\\Temp\\MCP16_D2_20261209_01","artifact_name":"pkg.core::answer","compact":false,"max_items":5}`

Client time: 598 ms. Raw UTF-8: 2425 bytes. Tool isError: false.

```text
{
  "artifact": "pkg.core::answer",
  "artifact_id": "A3/1",
  "kind": "function",
  "definer": "pkg.core",
  "architecture": {
    "available": true,
    "definer_layer": "adapter",
    "consumer_layers": [
      "adapter"
    ],
    "same_module_consumer_count": 0,
    "same_layer_consumer_count": 2,
    "cross_layer_consumer_count": 0,
    "test_consumer_count": 0,
    "cross_layer_consumers": false
  },
  "downstream_module_reachability": {
    "available": true,
    "total_downstream_count": 0,
    "layer_classification_available": true,
    "production_downstream_count": 0,
    "test_downstream_count": 0,
    "unknown_layer_downstream_count": 0,
    "production_downstream_sample": {
      "total": 0,
      "items": [],
      "truncated": false
    },
    "test_downstream_sample": {
      "total": 0,
      "items": [],
      "truncated": false
    }
  },
  "consumers": {
    "total": 2,
    "truncated": false,
    "items": [
      "main",
      "pkg.__init__"
    ]
  },
  "evidence_scope": "direct_static_artifact_consumption",
  "data_source": "live_canonical_state",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "verified",
    "canonical_revision": 3,
    "provenance": "snapshot",
    "families": {
      "module": "fresh",
      "graph": "fresh",
      "topology": "fresh",
      "artifact_consumption": "fresh",
      "cycles": "fresh",
      "cycle_semantics": "fresh",
      "collisions": "fresh",
      "lineage": "deferred"
    },
    "advisory_warning": null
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

## UNKNOWN

No runtime proof was gathered for stale/LKG matching, resync-required behavior, concurrent state replacement during execution, inherited upstream consumer-list truncation, or complete recovery of >guard-threshold result sets. Exact canonical authority used by each DSL call is not self-attested in its response. No private storage was read.

## FILES_CHANGED

None. Only this task report was overwritten.

ACTUAL_DIFF=DIFFS=NONE

