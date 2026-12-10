# MCP-23-D1 — describe_canonical_state

Discovery only, 2026-12-10. DIRECT_EVIDENCE: current MCP responses. CODE_PATH_PROVED: inspected source. CONTRACT_PROVED: existing tests. No production/test edits, analyses, profiler, restart or MCP-24 query. `audyt MCP.txt` untouched.

## INPUT_CONTRACT

`describe_canonical_state(schema_version="1.0", language_version="1.0")` defaults each argument separately to 1.0. Only exact pairs (1.0,1.0) and (1.1,1.1) are supported. A cross-pair, unknown version, empty string, or 1.1 with omitted language_version produces structured `status=error`, `error.code=unsupported_version_pair`, path `$request`, supported_pairs list. Omission of *both* chooses 1.0/1.0; omission of *one* uses the other argument's 1.0 default, which may be a valid or invalid pair. No repository path argument, engine acquisition or LIVE connection in tool function; wrapper may still perform generic trace/telemetry, but no repository identity is supplied.

## HELPER_INVENTORY

Tool `contextor/mcp/tools/describe_canonical_state.py` calls `contract.describe_contract` and serializes JSON. `contract._field` constructs field metadata at import. `SCHEMA_V1`, `SCHEMA_V1_1`, `LANGUAGE_V1`, `LANGUAGE_V1_1` are static catalogs; `SUPPORTED_PAIRS` gates version selection. `runtime.validate_request` directly reads schema field metadata and imported limits, then `execute_projection` calls `projection.RECORD_BUILDERS`. MCP `query_canonical_projection` separately hydrates engine before calling executor; this task did not execute it.

## CONTRACT_AUTHORITY

The contract module is actual authority for supported roots, fields, per-field operators, selectable/nullable flags, version pairs and shared numeric constants: validator selects SCHEMA_V1/V1_1 and reads those dicts. It is not a single authority for full request grammar: `runtime.validate_request` hardcodes allowed top-level keys, required-field order, filter object keys, operator-specific value rules, select defaults, evidence-limit rules and error codes; `runtime._matches` independently implements operator behavior. `projection.py` independently implements record construction and companion-field emission. `LANGUAGE_V1.operators`/V1_1 global list is descriptive and is not consulted by validator, which uses per-field allowed_operators. `LANGUAGE_V1.required_request_fields` lists both version keys although validator accepts both absent; V1 omits `optional_request_fields` although `limit` is accepted. Documentation of query_canonical_projection describes optional version pair correctly but gives example select `layer`, which is not a declared module field and would be rejected. This is a concrete documentation/contract mismatch, not a new language proposal.

## VERSION_DIFF

Structural comparison of actual outputs: 1.1 adds only `modules.imports_truncated` and `artifacts.consumers_truncated`; no removed/changed prior field definition, operator list or canonical ordering. Dependencies are identical. Language 1.1 adds `optional_request_fields=[limit,evidence_limit]` and `limits.default_evidence_limit=3`; version strings change. Existing limit defaults remain 20, max 200; no prior field semantic change shown by contract. Both schema dicts copy the full catalog, not one base plus extension; language dicts repeat full operator/null/limit declarations. Backward compatibility is explicit via separate 1.0 default and accepted pair, but does not mean 1.1 result shape identical: selected imports/consumers automatically gain companion truncation fields and default nested cap 3.

`_field` stores passed operator list by reference. STRING_OPERATORS, INT_OPERATORS and ARRAY_OPERATORS are shared mutable lists across many fields and versions; SCHEMA and LANGUAGE dicts are mutable; describe_contract returns direct references in Python. A local caller that mutates returned dict/list can change later validation/description. MCP clients receive serialized copies and cannot mutate server objects through response; no real in-repo mutation path was found in the inspected references. Mutability alone is therefore a potential coupling, not an observed defect.

## SEMANTIC_FIELD_INVENTORY

All fields below are v1.1; v1.0 omits the two companion-only fields. `source`/derivation strings are from contract; actual producer is `projection.module_records`, `artifact_records`, or `dependency_records`. Availability/freshness for every root is controlled by `module_current_truth` on matched modules: stale/untrusted matches fail closed before rows; contract does not document this per field. Neither field catalog nor response carries canonical revision or LIVE provenance. Nonnullable denotes declared type, not proof that underlying raw state cannot be malformed.

| FIELD | TYPE | CANONICAL_SOURCE or COMPUTED DERIVATION | NULL / FILTER / SELECT | OPERATORS |
|---|---|---|---|---|
| modules.module_name | string | stored projection; modules map key | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| modules.module_id | string | stored projection; Module.module_id | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| modules.path | string | stored projection; Module.path | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| modules.import_count | int | computed; len(Module.imports) | nonnullable; filterable; selectable | eq, neq, gt, gte, lt, lte, in |
| modules.imports | array<ImportRef> | stored projection; Module.imports | nonnullable; filterable; selectable | count_eq, count_gt, count_gte, count_lt, count_lte, is_empty |
| modules.imports_truncated | bool | computed; len(emitted imports) < import_count when imports is selected | nonnullable; not filterable; companion only | none |
| artifacts.artifact_name | string | stored projection; artifact record own_symbols entry | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| artifacts.full_name | string | computed; module_name + '::' + artifact_name | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| artifacts.module_name | string | stored projection; artifacts map key | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| artifacts.kind | enum<class|function|method|global|ambiguous> | computed; membership in symbols classes/functions/methods/globals; ambiguous when multiple categories match | nonnullable; filterable; selectable | eq, neq, in |
| artifacts.signature | string | computed; symbols.signatures[artifact_name], normalized to null when absent or empty | nullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, is_null |
| artifacts.consumer_data_available | bool | computed; artifact_name in consumers | nonnullable; filterable; selectable | eq, neq |
| artifacts.consumer_count | int | computed; consumers[artifact_name].consumer_count.total; null when unavailable | nullable; filterable; selectable | eq, neq, gt, gte, lt, lte, is_null |
| artifacts.consumers | array<string> | computed; consumers[artifact_name].consumers; null when consumer data is unavailable | nullable; filterable; selectable | count_eq, count_gt, count_gte, count_lt, count_lte, is_empty, is_null |
| artifacts.consumers_truncated | bool | computed; len(emitted consumers) < consumer_count when consumers is selected and available; null when unavailable | nullable; not filterable; companion only | none |
| dependencies.source | string | stored projection; dependency edge source | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| dependencies.target | string | stored projection; dependency edge target | nonnullable; filterable; selectable | eq, neq, contains, starts_with, ends_with, in |
| dependencies.edge_type | enum<hard|soft> | stored projection; dependency edge map | nonnullable; filterable; selectable | eq, neq, in |

Producer details: modules key and Module.module_id/path are stringified; `module_id` is the Module attribute, not a claim of persistent registry ID. `imports` is copied from Module.imports into six-key ImportRef objects (`module, level, names, is_from_import, is_local, type_only`); the contract names `array<ImportRef>` but gives no child schema. `import_count` is raw import list length; v1.1 `imports_truncated` is emitted only when imports is selected, and cannot be selected/filtered itself. Artifacts iterate `state.artifacts[*].own_symbols`, a legacy artifact projection, not full symbol/reference/lineage catalog; no artifact_id field. `artifact_name` is own_symbols entry, `full_name` concatenates module::artifact. Kind is ambiguous when zero *or multiple* class/function/method/global membership, so ambiguous is not evidence of exactly two categories. Signature missing/empty becomes null. Consumer availability is dictionary membership, not freshness proof; when present, missing count defaults 0 and missing consumers defaults [], potentially masking incomplete raw record. Consumer_count null only when no map entry, otherwise int total; consumer list may be independently shorter. V1.1 `consumers_truncated` is null when unavailable and emitted only when consumers selected. Dependency records flatten graph.hard_edges/soft_edges with source/target/type; record_identity triple and canonical order match producer sort. They do not expose artifact-use types or import-reference details.

## CONTRACT_COVERAGE

Exposed: module identity/path/normalized imports; own_symbols artifact inventory and limited signature/consumer projection; hard/soft dependency edges. Existing canonical model families not exposed here include symbol references and call occurrences, semantic lineage, import-reference provenance beyond six ImportRef properties, cycles/cycle semantics, collisions, graph analytics, diagnostics, FileState, parse/usage/consumption freshness and revision/provenance. Their omission is a query-language scope limit, not evidence that model lacks those families or that each must be added. Artifact consumers are projected from `state.artifacts[*].consumers` legacy-style data; they are not direct traversal of canonical artifact_consumption owner, so availability must not be conflated with that family's full completeness. Other MCP tools serve several omitted families with different evidence contracts.

## OPERATOR_VALIDATION_PARITY

Validator requires object request; both version fields may be omitted together (defaults 1.0), exactly one missing errors. Allowed request keys for 1.0: versions, root, filters, select, limit; 1.1 also evidence_limit. Root must be one of catalog roots. Filters is list max 10, flat AND in order; each element exactly `{field,operator,value?}`, field/operator required, value omitted only for is_empty/is_null. Select is list max 20, names unique/selectable, [] expands all selectable. Default limit 20, range 1..200, bool rejected. 1.1 evidence_limit defaults 3, accepts null or nonnegative int (bool rejected); 1.0 rejects that key. `in` needs nonempty list <=50, distinct items, exact field type, enum values from encoded type. count_* needs nonnegative int; contains/starts_with/ends_with need nonempty string; eq/neq/gt... need exact type, enum allowlist. Nullable values never match except is_null; is_empty requires collection and null does not match. Comparison operators are field-specific; bool only eq/neq; arrays count_*/is_empty and consumers is_null. Error is first in deterministic code order, with status/error{code,message,path,details}; not all error codes/paths are enumerated by describe output. `_matches` is separate implementation but checked after validator, uses exactly allowed ops. No joins, expressions, sort choice or offset.

Agent cannot construct every valid request solely from describe: filter object grammar, ImportRef child schema, version-pair omission behavior, companion emission conditions, v1.0 optional limit and error codes require query documentation/source. Global operator list is redundant with per-field lists but useful vocabulary; per-field lists are necessary for correct request. `canonical_order` and dependency `record_identity` are declared; record builders implement sorting, but contract has no explicit paging grammar.

## HARDCODE_AND_LIMITS

Values declared in contract and imported into validator (not repeated numerically there): DEFAULT_LIMIT=20 and MAX_LIMIT=200 bound top-level emitted records; MAX_FILTERS=10, MAX_SELECT_FIELDS=20, MAX_IN_VALUES=50 constrain language/work; MAX_REQUEST_BYTES=16384 limits serialized request bytes; DEFAULT_EVIDENCE_LIMIT=3 bounds nested imports/consumers in 1.1. Enforcement locations: validate_request list length, json.dumps UTF-8 byte count, limit/evidence validation and _validate_operator_value; execute_projection slices results and nested evidence. All records and all matches are materialized before limit; limits protect response and some query complexity, not total scan/build cost. No cursor/offset/pagination. Filters can partition some domains but cannot guarantee complete extraction of arbitrary records beyond first 200; nested evidence can be expanded with evidence_limit=null but may be large. The 1.0 default has no nested cap. No Contextor package-name hardcode in contract/runtime/projection; enum values, roots and numeric caps are language policy rather than project exceptions.

## OUTPUT_FIELD_INVENTORY

Success top-level repeats schema_version and language_version, then schema.version and language.version; schema.roots have description/canonical_order/fields and dependencies.record_identity. Each field repeats type, filterable, allowed_operators, selectable, nullable, computed and source/derivation. `filterable` is derivable from nonempty allowed_operators; computed/source distinguishes projection from direct field; selectable and nullable are semantically necessary. `source`/derivation are prose, not machine-checkable lineage. 1.1 companion fields are selectable=false/filterable=false but emitted conditionally. Error output has status and nested code/message/path/details.supported_pairs. Output is static per pair and cacheable; schema and language are full copies in 1.0/1.1, with repeated operator/type vocabulary and version labels. Some of these descriptions duplicate MCP documentation, but documentation alone lacks field matrix.

## OUTPUT_BUDGET

DIRECT_EVIDENCE full 1.0 contract 8941 UTF-8 bytes; 1.1 9752 bytes; error 435 bytes. No root/field/operators/limits/version-diff projection parameter, no pagination. `describe_canonical_state` serializes entire dict every call; it has no own output guard. Generic wrapper's diagnostics injector sees no repo_path and returns unchanged, so no effective post-serialization size guard for this endpoint. Current contract fits 15 KiB but future growth could exceed it without a selective route. Repeated full fetch costs context; caching exact pair avoids duplicate 8941-byte response. Default and explicit 1.0 bytes and raw strings identical in this run.

## RUNTIME_EVIDENCE

Seven direct describe calls only; no repo/engine/LIVE query. Default and explicit 1.0/1.0 structurally and byte-for-byte identical; 1.1 adds exactly two fields and one optional request key/default evidence limit. Cross-pairs, unsupported and empty strings return same structured unsupported_version_pair error. Tool source has no repo path/import of MCP runtime, engine or LIVE; instrumentation may trace dispatch but no canonical-state acquisition. Exact arguments, times, bytes and raw outputs below.

## PROFILER_COVERAGE

Static dictionaries/lists are constructed when contract module is imported; no import-time timing for _field/catalog construction. No local trace/timer in describe_contract or tool for version selection, pair validation or json.dumps. Generic MCP wrapper has CALL_START, IMPLEMENTATION_END, DIAGNOSTICS_END, TELEMETRY_END, CALL_END/FAIL and total elapsed; transport is included in client time but not isolated by these server events. Output byte check is absent for describe endpoint as above. One-time import cost differs from per-call serialization, no profiler run.

## AGENT_EXPERIENCE

Basic 1.0 requests can use query documentation directly; full describe is useful when exact field/operator matrix or 1.1 nested evidence is needed. There is no selective retrieval of a single missing field/root, so each discovery consumes roughly 9–10 KiB. Cache by version pair. Agent must cross-check query docs for request grammar and avoid invalid `layer` example; describe alone is insufficient for every valid request. The catalog could support a future shared field library, but this discovery makes no consolidation design.

## RAW_RESPONSES

### default

Arguments: `{}`  
Client start/end: 2026-12-10T09:29:24.509Z / 2026-12-10T09:29:24.900Z; elapsed 391 ms; UTF-8 bytes 8941.

```json
{
  "schema_version": "1.0",
  "language_version": "1.0",
  "schema": {
    "version": "1.0",
    "roots": {
      "modules": {
        "description": "Modules currently present in canonical LIVE state.",
        "canonical_order": [
          "module_name"
        ],
        "fields": {
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "modules map key"
          },
          "module_id": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.module_id"
          },
          "path": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.path"
          },
          "import_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "len(Module.imports)"
          },
          "imports": {
            "type": "array<ImportRef>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.imports"
          }
        }
      },
      "artifacts": {
        "description": "Symbols defined in modules, regardless of public visibility or export status.",
        "canonical_order": [
          "module_name",
          "artifact_name"
        ],
        "fields": {
          "artifact_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifact record own_symbols entry"
          },
          "full_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "module_name + '::' + artifact_name"
          },
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifacts map key"
          },
          "kind": {
            "type": "enum<class|function|method|global|ambiguous>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "membership in symbols classes/functions/methods/globals; ambiguous when multiple categories match"
          },
          "signature": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "symbols.signatures[artifact_name], normalized to null when absent or empty"
          },
          "consumer_data_available": {
            "type": "bool",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "artifact_name in consumers"
          },
          "consumer_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumer_count.total; null when unavailable"
          },
          "consumers": {
            "type": "array<string>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumers; null when consumer data is unavailable"
          }
        }
      },
      "dependencies": {
        "description": "Flattened hard and soft dependency relationships.",
        "canonical_order": [
          "source",
          "target",
          "edge_type"
        ],
        "record_identity": [
          "source",
          "target",
          "edge_type"
        ],
        "fields": {
          "source": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge source"
          },
          "target": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge target"
          },
          "edge_type": {
            "type": "enum<hard|soft>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge map"
          }
        }
      }
    }
  },
  "language": {
    "version": "1.0",
    "operators": [
      "eq",
      "neq",
      "contains",
      "starts_with",
      "ends_with",
      "in",
      "gt",
      "gte",
      "lt",
      "lte",
      "count_eq",
      "count_gt",
      "count_gte",
      "count_lt",
      "count_lte",
      "is_empty",
      "is_null"
    ],
    "filter_semantics": "flat AND in request order",
    "null_semantics": {
      "is_null": "matches null on nullable fields and takes no value",
      "other_operators": "null never matches",
      "is_empty": "null does not match; only an empty collection matches"
    },
    "limits": {
      "default_limit": 20,
      "max_limit": 200,
      "max_filters": 10,
      "max_select_fields": 20,
      "max_in_values": 50,
      "max_request_bytes": 16384
    },
    "required_request_fields": [
      "schema_version",
      "language_version",
      "root",
      "filters",
      "select"
    ],
    "validation": "first error in deterministic contract order"
  }
}
```

### v10

Arguments: `{"schema_version":"1.0","language_version":"1.0"}`  
Client start/end: 2026-12-10T09:29:24.904Z / 2026-12-10T09:29:25.199Z; elapsed 295 ms; UTF-8 bytes 8941.

```json
{
  "schema_version": "1.0",
  "language_version": "1.0",
  "schema": {
    "version": "1.0",
    "roots": {
      "modules": {
        "description": "Modules currently present in canonical LIVE state.",
        "canonical_order": [
          "module_name"
        ],
        "fields": {
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "modules map key"
          },
          "module_id": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.module_id"
          },
          "path": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.path"
          },
          "import_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "len(Module.imports)"
          },
          "imports": {
            "type": "array<ImportRef>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.imports"
          }
        }
      },
      "artifacts": {
        "description": "Symbols defined in modules, regardless of public visibility or export status.",
        "canonical_order": [
          "module_name",
          "artifact_name"
        ],
        "fields": {
          "artifact_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifact record own_symbols entry"
          },
          "full_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "module_name + '::' + artifact_name"
          },
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifacts map key"
          },
          "kind": {
            "type": "enum<class|function|method|global|ambiguous>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "membership in symbols classes/functions/methods/globals; ambiguous when multiple categories match"
          },
          "signature": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "symbols.signatures[artifact_name], normalized to null when absent or empty"
          },
          "consumer_data_available": {
            "type": "bool",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "artifact_name in consumers"
          },
          "consumer_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumer_count.total; null when unavailable"
          },
          "consumers": {
            "type": "array<string>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumers; null when consumer data is unavailable"
          }
        }
      },
      "dependencies": {
        "description": "Flattened hard and soft dependency relationships.",
        "canonical_order": [
          "source",
          "target",
          "edge_type"
        ],
        "record_identity": [
          "source",
          "target",
          "edge_type"
        ],
        "fields": {
          "source": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge source"
          },
          "target": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge target"
          },
          "edge_type": {
            "type": "enum<hard|soft>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge map"
          }
        }
      }
    }
  },
  "language": {
    "version": "1.0",
    "operators": [
      "eq",
      "neq",
      "contains",
      "starts_with",
      "ends_with",
      "in",
      "gt",
      "gte",
      "lt",
      "lte",
      "count_eq",
      "count_gt",
      "count_gte",
      "count_lt",
      "count_lte",
      "is_empty",
      "is_null"
    ],
    "filter_semantics": "flat AND in request order",
    "null_semantics": {
      "is_null": "matches null on nullable fields and takes no value",
      "other_operators": "null never matches",
      "is_empty": "null does not match; only an empty collection matches"
    },
    "limits": {
      "default_limit": 20,
      "max_limit": 200,
      "max_filters": 10,
      "max_select_fields": 20,
      "max_in_values": 50,
      "max_request_bytes": 16384
    },
    "required_request_fields": [
      "schema_version",
      "language_version",
      "root",
      "filters",
      "select"
    ],
    "validation": "first error in deterministic contract order"
  }
}
```

### v11

Arguments: `{"schema_version":"1.1","language_version":"1.1"}`  
Client start/end: 2026-12-10T09:29:25.200Z / 2026-12-10T09:29:25.495Z; elapsed 295 ms; UTF-8 bytes 9752.

```json
{
  "schema_version": "1.1",
  "language_version": "1.1",
  "schema": {
    "version": "1.1",
    "roots": {
      "modules": {
        "description": "Modules currently present in canonical LIVE state.",
        "canonical_order": [
          "module_name"
        ],
        "fields": {
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "modules map key"
          },
          "module_id": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.module_id"
          },
          "path": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.path"
          },
          "import_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "len(Module.imports)"
          },
          "imports": {
            "type": "array<ImportRef>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "Module.imports"
          },
          "imports_truncated": {
            "type": "bool",
            "filterable": false,
            "allowed_operators": [],
            "selectable": false,
            "nullable": false,
            "computed": true,
            "derivation": "len(emitted imports) < import_count when imports is selected"
          }
        }
      },
      "artifacts": {
        "description": "Symbols defined in modules, regardless of public visibility or export status.",
        "canonical_order": [
          "module_name",
          "artifact_name"
        ],
        "fields": {
          "artifact_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifact record own_symbols entry"
          },
          "full_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "module_name + '::' + artifact_name"
          },
          "module_name": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "artifacts map key"
          },
          "kind": {
            "type": "enum<class|function|method|global|ambiguous>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "membership in symbols classes/functions/methods/globals; ambiguous when multiple categories match"
          },
          "signature": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "symbols.signatures[artifact_name], normalized to null when absent or empty"
          },
          "consumer_data_available": {
            "type": "bool",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq"
            ],
            "selectable": true,
            "nullable": false,
            "computed": true,
            "derivation": "artifact_name in consumers"
          },
          "consumer_count": {
            "type": "int",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "gt",
              "gte",
              "lt",
              "lte",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumer_count.total; null when unavailable"
          },
          "consumers": {
            "type": "array<string>",
            "filterable": true,
            "allowed_operators": [
              "count_eq",
              "count_gt",
              "count_gte",
              "count_lt",
              "count_lte",
              "is_empty",
              "is_null"
            ],
            "selectable": true,
            "nullable": true,
            "computed": true,
            "derivation": "consumers[artifact_name].consumers; null when consumer data is unavailable"
          },
          "consumers_truncated": {
            "type": "bool",
            "filterable": false,
            "allowed_operators": [],
            "selectable": false,
            "nullable": true,
            "computed": true,
            "derivation": "len(emitted consumers) < consumer_count when consumers is selected and available; null when unavailable"
          }
        }
      },
      "dependencies": {
        "description": "Flattened hard and soft dependency relationships.",
        "canonical_order": [
          "source",
          "target",
          "edge_type"
        ],
        "record_identity": [
          "source",
          "target",
          "edge_type"
        ],
        "fields": {
          "source": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge source"
          },
          "target": {
            "type": "string",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "contains",
              "starts_with",
              "ends_with",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge target"
          },
          "edge_type": {
            "type": "enum<hard|soft>",
            "filterable": true,
            "allowed_operators": [
              "eq",
              "neq",
              "in"
            ],
            "selectable": true,
            "nullable": false,
            "computed": false,
            "source": "dependency edge map"
          }
        }
      }
    }
  },
  "language": {
    "version": "1.1",
    "operators": [
      "eq",
      "neq",
      "contains",
      "starts_with",
      "ends_with",
      "in",
      "gt",
      "gte",
      "lt",
      "lte",
      "count_eq",
      "count_gt",
      "count_gte",
      "count_lt",
      "count_lte",
      "is_empty",
      "is_null"
    ],
    "filter_semantics": "flat AND in request order",
    "null_semantics": {
      "is_null": "matches null on nullable fields and takes no value",
      "other_operators": "null never matches",
      "is_empty": "null does not match; only an empty collection matches"
    },
    "limits": {
      "default_limit": 20,
      "max_limit": 200,
      "default_evidence_limit": 3,
      "max_filters": 10,
      "max_select_fields": 20,
      "max_in_values": 50,
      "max_request_bytes": 16384
    },
    "required_request_fields": [
      "schema_version",
      "language_version",
      "root",
      "filters",
      "select"
    ],
    "optional_request_fields": [
      "limit",
      "evidence_limit"
    ],
    "validation": "first error in deterministic contract order"
  }
}
```

### v11_implicit_language

Arguments: `{"schema_version":"1.1"}`  
Client start/end: 2026-12-10T09:29:25.496Z / 2026-12-10T09:29:25.827Z; elapsed 331 ms; UTF-8 bytes 435.

```json
{
  "status": "error",
  "error": {
    "code": "unsupported_version_pair",
    "message": "schema_version and language_version must be a supported contract pair.",
    "path": "$request",
    "details": {
      "supported_pairs": [
        {
          "schema_version": "1.0",
          "language_version": "1.0"
        },
        {
          "schema_version": "1.1",
          "language_version": "1.1"
        }
      ]
    }
  }
}
```

### cross

Arguments: `{"schema_version":"1.0","language_version":"1.1"}`  
Client start/end: 2026-12-10T09:29:25.827Z / 2026-12-10T09:29:26.110Z; elapsed 283 ms; UTF-8 bytes 435.

```json
{
  "status": "error",
  "error": {
    "code": "unsupported_version_pair",
    "message": "schema_version and language_version must be a supported contract pair.",
    "path": "$request",
    "details": {
      "supported_pairs": [
        {
          "schema_version": "1.0",
          "language_version": "1.0"
        },
        {
          "schema_version": "1.1",
          "language_version": "1.1"
        }
      ]
    }
  }
}
```

### unsupported

Arguments: `{"schema_version":"9.9","language_version":"9.9"}`  
Client start/end: 2026-12-10T09:29:26.110Z / 2026-12-10T09:29:26.404Z; elapsed 294 ms; UTF-8 bytes 435.

```json
{
  "status": "error",
  "error": {
    "code": "unsupported_version_pair",
    "message": "schema_version and language_version must be a supported contract pair.",
    "path": "$request",
    "details": {
      "supported_pairs": [
        {
          "schema_version": "1.0",
          "language_version": "1.0"
        },
        {
          "schema_version": "1.1",
          "language_version": "1.1"
        }
      ]
    }
  }
}
```

### empty

Arguments: `{"schema_version":"","language_version":""}`  
Client start/end: 2026-12-10T09:29:26.405Z / 2026-12-10T09:29:26.717Z; elapsed 312 ms; UTF-8 bytes 435.

```json
{
  "status": "error",
  "error": {
    "code": "unsupported_version_pair",
    "message": "schema_version and language_version must be a supported contract pair.",
    "path": "$request",
    "details": {
      "supported_pairs": [
        {
          "schema_version": "1.0",
          "language_version": "1.0"
        },
        {
          "schema_version": "1.1",
          "language_version": "1.1"
        }
      ]
    }
  }
}
```

## UNKNOWN

No runtime query_canonical_projection calls by instruction; validator/projection conclusions are source and existing-test evidence. No demonstrated mutation of shared contract dicts/lists. No proof that legacy artifact consumer projection equals every newer canonical consumption fact. No import/startup cost measurement. No private storage read.

## FILES_CHANGED

None (source/test/docs). Only walkthrough.md overwritten.

ACTUAL_DIFF=DIFFS=NONE

