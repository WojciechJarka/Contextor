# MCP-15-D3 — COMPLETE SYMBOL LINEAGE DISCOVERY

## DEFAULT_CONTRACT

- DIRECT_EVIDENCE: `get_symbol_lineage(repo_path, symbol="contextor.core::build_graph")` bez opcji zwrócił `mode=auto`, `requested_representation=auto`, `representation=named` i wszystkie 10 sekcji semantycznych. Rozwiązał alias do `contextor.core.graph.graph::build_graph`.
- Sekcje są identyczne z wcześniejszą odpowiedzią `mode=auto` dla tego symbolu. Wcześniejsza rewizja wynosiła 1, obecna 2; porównanie nie dowodzi identyczności całego stanu LIVE. `complete=false`, `scope_state=unknown` pozostają jawne.

## REPRESENTATION_EQUIVALENCE

- DIRECT_EVIDENCE: `sections.interface` jest bajtowo identyczne po parsowaniu JSON w trzech odpowiedziach `named`, `indexed`, `auto`; `auto` wybrało `named`. W tym przykładzie `indexed` nie zamieniło pól sekcji na indeksy: sekcja zawiera te same sloty, definicję i digest. `resolver` w odpowiedzi `indexed` podaje `id_kinds=["module","artifact"]` i `resolve_via="lookup_index_entries"`, ale nie dostarcza mapy indeksów; do odczytu samej sekcji `interface` nie była potrzebna wcześniejsza odpowiedź, natomiast rozwijanie ID poza nią wymaga dodatkowego lookupu.
- `indexed` było większe od `named` w tej próbie (4201 wobec 4072 bajtów); decyzja `auto` wskazała ujemną oszczędność indeksowania. To nie jest pomiar ogólny dla innych sekcji.

## SECTION_PROJECTION_EQUIVALENCE

- DIRECT_EVIDENCE: `interface` w pojedynczej i łączonej projekcji jest identyczne; `returns` w pojedynczej i łączonej projekcji jest identyczne. Wszystkie trzy odpowiedzi mają rewizję 2, `complete=true` i `provenance=live`. W badanym przypadku selekcja zmieniła wyłącznie zakres odpowiedzi, nie znaczenie faktów.
- Odpowiedź `returns` zawiera jeden flow z dowodem źródłowym; `interface` zawiera 10 slotów parametrów i jedną definicję. Pięć pozycyjnych parametrów ma `name=null`, więc sam wynik nie podaje ich nazw; agent potrzebuje odczytu źródła lub innego faktu, jeśli nazwy są ważne.

## INPUT_ERROR_ERGONOMICS

- `missing`, `typo`: `not_found` z echo symbolu i freshness, bez kandydatów, sugestii lub wykonywalnego redirectu. Samodzielna korekta wymaga znajomości nazwy z zewnątrz.
- `leaf`: `invalid/exact_symbol_required` podaje format `active artifact ID or exact module::symbol identity`, ale nie podaje modułu ani kandydatów; z samego błędu nie da się zbudować dokładnego requestu.
- `bad_mode`: komunikat wymienia `auto`, `preview`, `fetch`; wystarcza do ponowienia z poprawnym mode.
- `bad_representation`: `allowed=["auto","indexed","named"]`; wystarcza do ponowienia.
- `bad_section`: zgłasza nieznaną sekcję, lecz nie wymienia dopuszczalnych; wymaga wcześniejszej odpowiedzi lub dokumentacji.
- `empty_sections`: mówi, że fetch wymaga co najmniej jednej sekcji, ale bez ich listy; wymaga wcześniejszej wiedzy.
- `preview_sections`: mówi, że preview nie przyjmuje jawnej selekcji; można ponowić po usunięciu `sections`.

## OUTPUT_BUDGET

- DIRECT_EVIDENCE: `fetch sections=["bindings"]` przy domyślnym budżecie zwrócił `confirmation_required`; szacowane 548279 bajtów wobec progu 15360. Nie pobrano faktów bindings.
- Retry proponuje `allow_large_output=true` lub mniej sekcji. Żądano już pojedynczej sekcji, więc redukcja liczby sekcji oznacza utratę żądanych bindings. Odpowiedź nie podaje kursora, offsetu ani mniejszej projekcji tej sekcji. Bez dużego outputu nie wykazano możliwości odzyskania wszystkich żądanych faktów.

## AGENT_EXPERIENCE

- OBSERWACJA: najbardziej użyteczne były `target`, `state_freshness`, `selected_sections`, `complete`, `interface`, `returns`, `evidence` i `reexport_chain`. Dzięki nim można potwierdzić tożsamość, rewizję, źródło faktów oraz zakres projekcji.
- OBSERWACJA: małe projekcje sekcji działają i `auto` sensownie wybrało krótszą reprezentację. `indexed` w tym przykładzie dodaje `resolver` i metadane bez zmniejszenia faktów. `representation_decision` powtarza decyzję znaną z `representation`, ale podaje jej koszt.
- OBSERWACJA: `not_found` i błędna sekcja nie zapewniają samodzielnej naprawy. Pojedyncza duża sekcja nie jest odzyskiwalna w porcjach przez pokazany fallback. Sekcja `interface` nie podaje nazw pozycyjnych parametrów mimo kompletności lokalnego kontraktu.
- OGRANICZENIE DOWODU: nie wykonywano w tym etapie `mode=preview` bez sekcji; na podstawie tych nowych odpowiedzi nie można ocenić, czy preview pomaga wybrać dalszy fetch. Czas mierzono po stronie klienta; nie jest to czas silnika.

## RAW_RESPONSES

Poniżej dokładne argumenty i nieprzetworzony tekst każdego wyniku MCP, zachowany przed obliczeniem rozmiaru i parsowaniem. Rozmiar liczono z punktów kodowych UTF-8; nie ponawiano wywołań do pomiaru.

### 1. default

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core::build_graph"}`
- Czas klienta: 3050 ms; surowy tekst odpowiedzi: 3863 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A5652/1",
    "qualified_name": "contextor.core.graph.graph::build_graph",
    "module": "contextor.core.graph.graph",
    "symbol": "build_graph",
    "resolution": "reexport_alias"
  },
  "selected_sections": [
    "interface",
    "connections",
    "bindings",
    "parameter_flows",
    "calls_interfaces",
    "returns",
    "state",
    "callbacks",
    "surfaces",
    "unresolved_dynamic_boundaries"
  ],
  "complete": false,
  "metadata_consistent": true,
  "scope_state": "unknown",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "interface": {
      "callable_state": "unknown",
      "signature_digest": null,
      "return_slot": null,
      "parameters": [],
      "definitions": [
        {
          "source": "contextor/core/graph/graph.py",
          "local_id": "occ:v1:function:7:i:0:n:build_graph"
        },
        {
          "source": "contextor/core/graph/graph.py",
          "local_id": "occ:v1:function:8:i:0:n:build_graph"
        }
      ],
      "complete": false
    },
    "connections": {
      "incoming": [],
      "outgoing": []
    },
    "bindings": [],
    "parameter_flows": [],
    "calls_interfaces": [],
    "returns": [],
    "state": [],
    "callbacks": [],
    "surfaces": {
      "flows": [],
      "facts": [
        {
          "id": "surface:v1:REEXPORT:6.1.1:i:1:n:build_graph",
          "kind": "REEXPORT",
          "declared_name": "build_graph",
          "exposed": {
            "kind": "semantic",
            "owner": "contextor.core.graph.graph::build_graph"
          },
          "resolution": "IMPORT_EXACT",
          "confidence": "CONFIRMED",
          "evidence": {
            "source": "contextor/core/__init__.py",
            "span": {
              "start": [
                42,
                4
              ],
              "end": [
                42,
                17
              ]
            }
          },
          "declaration_evidence": "STATIC_DECLARATION"
        },
        {
          "id": "surface:v1:PUBLIC_SYMBOL:8:i:2:n:build_graph",
          "kind": "PUBLIC_SYMBOL",
          "declared_name": "build_graph",
          "exposed": {
            "kind": "occurrence",
            "source": "contextor/core/graph/graph.py",
            "local_id": "occ:v1:function:8:i:0:n:build_graph"
          },
          "resolution": "PYTHON_NAME_CONVENTION",
          "confidence": "INFERRED",
          "evidence": {
            "source": "contextor/core/graph/graph.py",
            "span": {
              "start": [
                111,
                0
              ],
              "end": [
                183,
                5
              ]
            }
          },
          "declaration_evidence": "STATIC_DECLARATION"
        }
      ]
    },
    "unresolved_dynamic_boundaries": []
  },
  "reexport_chain": {
    "status": "resolved",
    "query": "contextor.core::build_graph",
    "canonical_target": "contextor.core.graph.graph::build_graph",
    "hops": [
      {
        "source": "contextor.core::build_graph",
        "target": "contextor.core.graph.graph::build_graph",
        "kind": "binding"
      }
    ]
  },
  "representation": "named",
  "requested_representation": "auto",
  "representation_decision": {
    "selected": "named",
    "reason": "auto_named",
    "indexed_candidate_bytes": 3706,
    "named_candidate_bytes": 3612,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -94
  },
  "mode": "auto"
}
```

### 2. interface_named

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["interface"],"representation":"named"}`
- Czas klienta: 2616 ms; surowy tekst odpowiedzi: 4072 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A8670/1",
    "qualified_name": "contextor.core.api.facade::ContextorFacade.analyze_project",
    "module": "contextor.core.api.facade",
    "symbol": "ContextorFacade.analyze_project",
    "resolution": "exact_identity"
  },
  "selected_sections": [
    "interface"
  ],
  "complete": true,
  "metadata_consistent": true,
  "scope_state": "available",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "interface": {
      "callable_state": "callable",
      "signature_digest": "a3525c73f26a5fae55c1f86a94298840382201eabad348e04d1d6048d2c2391a",
      "return_slot": "slot:v1:A8670%2F1:return",
      "parameters": [
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:0",
          "kind": "poskw",
          "ordinal": 0,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:1",
          "kind": "poskw",
          "ordinal": 1,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:2",
          "kind": "poskw",
          "ordinal": 2,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:3",
          "kind": "poskw",
          "ordinal": 3,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:4",
          "kind": "poskw",
          "ordinal": 4,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_optional_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_optional_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_partial_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_partial_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_preparation_preview",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_preparation_preview",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_selection",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_selection",
          "has_default": false,
          "default_flows": []
        }
      ],
      "definitions": [
        {
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        }
      ],
      "complete": true
    }
  },
  "representation": "named",
  "requested_representation": "named",
  "representation_decision": {
    "selected": "named",
    "reason": "explicit_named",
    "indexed_candidate_bytes": 3938,
    "named_candidate_bytes": 3815,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -123
  },
  "mode": "fetch"
}
```

### 3. interface_indexed

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["interface"],"representation":"indexed"}`
- Czas klienta: 2873 ms; surowy tekst odpowiedzi: 4201 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A8670/1",
    "qualified_name": "contextor.core.api.facade::ContextorFacade.analyze_project",
    "module": "contextor.core.api.facade",
    "symbol": "ContextorFacade.analyze_project",
    "resolution": "exact_identity"
  },
  "selected_sections": [
    "interface"
  ],
  "complete": true,
  "metadata_consistent": true,
  "scope_state": "available",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "interface": {
      "callable_state": "callable",
      "signature_digest": "a3525c73f26a5fae55c1f86a94298840382201eabad348e04d1d6048d2c2391a",
      "return_slot": "slot:v1:A8670%2F1:return",
      "parameters": [
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:0",
          "kind": "poskw",
          "ordinal": 0,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:1",
          "kind": "poskw",
          "ordinal": 1,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:2",
          "kind": "poskw",
          "ordinal": 2,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:3",
          "kind": "poskw",
          "ordinal": 3,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:4",
          "kind": "poskw",
          "ordinal": 4,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_optional_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_optional_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_partial_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_partial_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_preparation_preview",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_preparation_preview",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_selection",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_selection",
          "has_default": false,
          "default_flows": []
        }
      ],
      "definitions": [
        {
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        }
      ],
      "complete": true
    }
  },
  "representation": "indexed",
  "requested_representation": "indexed",
  "resolver": {
    "id_kinds": [
      "module",
      "artifact"
    ],
    "resolve_via": "lookup_index_entries"
  },
  "representation_decision": {
    "selected": "indexed",
    "reason": "explicit_indexed",
    "indexed_candidate_bytes": 3940,
    "named_candidate_bytes": 3817,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -123
  },
  "mode": "fetch"
}
```

### 4. interface_auto

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["interface"],"representation":"auto"}`
- Czas klienta: 2469 ms; surowy tekst odpowiedzi: 4067 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A8670/1",
    "qualified_name": "contextor.core.api.facade::ContextorFacade.analyze_project",
    "module": "contextor.core.api.facade",
    "symbol": "ContextorFacade.analyze_project",
    "resolution": "exact_identity"
  },
  "selected_sections": [
    "interface"
  ],
  "complete": true,
  "metadata_consistent": true,
  "scope_state": "available",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "interface": {
      "callable_state": "callable",
      "signature_digest": "a3525c73f26a5fae55c1f86a94298840382201eabad348e04d1d6048d2c2391a",
      "return_slot": "slot:v1:A8670%2F1:return",
      "parameters": [
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:0",
          "kind": "poskw",
          "ordinal": 0,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:1",
          "kind": "poskw",
          "ordinal": 1,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:2",
          "kind": "poskw",
          "ordinal": 2,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:3",
          "kind": "poskw",
          "ordinal": 3,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:4",
          "kind": "poskw",
          "ordinal": 4,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_optional_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_optional_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_partial_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_partial_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_preparation_preview",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_preparation_preview",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_selection",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_selection",
          "has_default": false,
          "default_flows": []
        }
      ],
      "definitions": [
        {
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        }
      ],
      "complete": true
    }
  },
  "representation": "named",
  "requested_representation": "auto",
  "representation_decision": {
    "selected": "named",
    "reason": "auto_named",
    "indexed_candidate_bytes": 3937,
    "named_candidate_bytes": 3814,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -123
  },
  "mode": "fetch"
}
```

### 5. returns

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["returns"]}`
- Czas klienta: 2925 ms; surowy tekst odpowiedzi: 2008 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A8670/1",
    "qualified_name": "contextor.core.api.facade::ContextorFacade.analyze_project",
    "module": "contextor.core.api.facade",
    "symbol": "ContextorFacade.analyze_project",
    "resolution": "exact_identity"
  },
  "selected_sections": [
    "returns"
  ],
  "complete": true,
  "metadata_consistent": true,
  "scope_state": "available",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "returns": [
      {
        "id": "flow:v1:RETURNS:43.1.101:i:0",
        "relation": "RETURNS",
        "source": {
          "kind": "occurrence",
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:expression_result:43.1.101.0:i:0:n:-"
        },
        "target": {
          "kind": "symbolic",
          "symbol_kind": "return",
          "qualified_name": "contextor.core.api.facade::analyze_project",
          "source_local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        },
        "resolution": "LEXICAL_EXACT",
        "confidence": "CONFIRMED",
        "evidence": {
          "source": "contextor/core/api/facade.py",
          "span": {
            "start": [
              1861,
              8
            ],
            "end": [
              1861,
              38
            ]
          }
        }
      }
    ]
  },
  "representation": "named",
  "requested_representation": "auto",
  "representation_decision": {
    "selected": "named",
    "reason": "auto_named",
    "indexed_candidate_bytes": 1878,
    "named_candidate_bytes": 1755,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -123
  },
  "mode": "fetch"
}
```

### 6. interface_returns

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["interface","returns"]}`
- Czas klienta: 2877 ms; surowy tekst odpowiedzi: 4962 bajtów UTF-8; `isError=false`.

```json
{
  "status": "resolved",
  "target": {
    "artifact_id": "A8670/1",
    "qualified_name": "contextor.core.api.facade::ContextorFacade.analyze_project",
    "module": "contextor.core.api.facade",
    "symbol": "ContextorFacade.analyze_project",
    "resolution": "exact_identity"
  },
  "selected_sections": [
    "interface",
    "returns"
  ],
  "complete": true,
  "metadata_consistent": true,
  "scope_state": "available",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
  },
  "sections": {
    "interface": {
      "callable_state": "callable",
      "signature_digest": "a3525c73f26a5fae55c1f86a94298840382201eabad348e04d1d6048d2c2391a",
      "return_slot": "slot:v1:A8670%2F1:return",
      "parameters": [
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:0",
          "kind": "poskw",
          "ordinal": 0,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:1",
          "kind": "poskw",
          "ordinal": 1,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:2",
          "kind": "poskw",
          "ordinal": 2,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:3",
          "kind": "poskw",
          "ordinal": 3,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:poskw:4",
          "kind": "poskw",
          "ordinal": 4,
          "name": null,
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_optional_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_optional_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_partial_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_partial_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_preparation_preview",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_preparation_preview",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_publication_opt_in",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_publication_opt_in",
          "has_default": false,
          "default_flows": []
        },
        {
          "slot": "slot:v1:A8670%2F1:param-value:kwonly:cycle_source_selection",
          "kind": "kwonly",
          "ordinal": null,
          "name": "cycle_source_selection",
          "has_default": false,
          "default_flows": []
        }
      ],
      "definitions": [
        {
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        }
      ],
      "complete": true
    },
    "returns": [
      {
        "id": "flow:v1:RETURNS:43.1.101:i:0",
        "relation": "RETURNS",
        "source": {
          "kind": "occurrence",
          "source": "contextor/core/api/facade.py",
          "local_id": "occ:v1:expression_result:43.1.101.0:i:0:n:-"
        },
        "target": {
          "kind": "symbolic",
          "symbol_kind": "return",
          "qualified_name": "contextor.core.api.facade::analyze_project",
          "source_local_id": "occ:v1:function:43.1:i:0:n:analyze_project"
        },
        "resolution": "LEXICAL_EXACT",
        "confidence": "CONFIRMED",
        "evidence": {
          "source": "contextor/core/api/facade.py",
          "span": {
            "start": [
              1861,
              8
            ],
            "end": [
              1861,
              38
            ]
          }
        }
      }
    ]
  },
  "representation": "named",
  "requested_representation": "auto",
  "representation_decision": {
    "selected": "named",
    "reason": "auto_named",
    "indexed_candidate_bytes": 4832,
    "named_candidate_bytes": 4709,
    "minimum_auto_saving_bytes": 512,
    "bytes_saved_by_indexed": -123
  },
  "mode": "fetch"
}
```

### 7. missing

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.no_such_method","mode":"auto"}`
- Czas klienta: 2698 ms; surowy tekst odpowiedzi: 2027 bajtów UTF-8; `isError=false`.

```json
{
  "status": "not_found",
  "symbol": "contextor.core.api.facade::ContextorFacade.no_such_method",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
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

### 8. typo

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_projec","mode":"auto"}`
- Czas klienta: 2482 ms; surowy tekst odpowiedzi: 2027 bajtów UTF-8; `isError=false`.

```json
{
  "status": "not_found",
  "symbol": "contextor.core.api.facade::ContextorFacade.analyze_projec",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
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

### 9. leaf

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"build_graph","mode":"auto"}`
- Czas klienta: 2415 ms; surowy tekst odpowiedzi: 2084 bajtów UTF-8; `isError=false`.

```json
{
  "status": "invalid",
  "error": "exact_symbol_required",
  "symbol": "build_graph",
  "expected": "active artifact ID or exact module::symbol identity",
  "state_freshness": {
    "canonical_state": "fresh",
    "workspace_sync": "unverified",
    "canonical_revision": 2,
    "provenance": "live",
    "families": {
      "module": "fresh",
      "lineage": "fresh",
      "lineage_query_index": "fresh"
    },
    "lineage_semantic_version": "1",
    "semantic_anchor_bindings_complete": true,
    "advisory_warning": null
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

### 10. bad_mode

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"bogus"}`
- Czas klienta: 2056 ms; surowy tekst odpowiedzi: 113 bajtów UTF-8; `isError=false`.

```json
{
  "status": "error",
  "error": "invalid_request",
  "message": "mode must be 'auto', 'preview', or 'fetch'."
}
```

### 11. bad_representation

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["interface"],"representation":"bogus"}`
- Czas klienta: 2703 ms; surowy tekst odpowiedzi: 119 bajtów UTF-8; `isError=false`.

```json
{
  "status": "error",
  "error": "invalid_representation",
  "allowed": [
    "auto",
    "indexed",
    "named"
  ]
}
```

### 12. bad_section

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["unknown_section"]}`
- Czas klienta: 2691 ms; surowy tekst odpowiedzi: 118 bajtów UTF-8; `isError=false`.

```json
{
  "status": "error",
  "error": "invalid_request",
  "message": "Unknown symbol lineage sections: unknown_section"
}
```

### 13. empty_sections

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":[]}`
- Czas klienta: 2581 ms; surowy tekst odpowiedzi: 111 bajtów UTF-8; `isError=false`.

```json
{
  "status": "error",
  "error": "invalid_request",
  "message": "fetch mode requires at least one section."
}
```

### 14. preview_sections

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"preview","sections":["interface"]}`
- Czas klienta: 2517 ms; surowy tekst odpowiedzi: 129 bajtów UTF-8; `isError=false`.

```json
{
  "status": "error",
  "error": "invalid_request",
  "message": "preview mode does not accept an explicit section selection."
}
```

### 15. bindings_guard

- Argumenty: `{"repo_path":"C:\\Temp\\Contextor_Repo","symbol":"contextor.core.api.facade::ContextorFacade.analyze_project","mode":"fetch","sections":["bindings"]}`
- Czas klienta: 3170 ms; surowy tekst odpowiedzi: 1967 bajtów UTF-8; `isError=false`.

```json
{
  "status": "confirmation_required",
  "reason": "Estimated output exceeds the recommended context size.",
  "requested_count": 1,
  "estimated_output_bytes": 548279,
  "estimated_output_kib": 535.4287109375,
  "warning_threshold_bytes": 15360,
  "warning_threshold_kib": 15.0,
  "retry": {
    "allow_large_output": true
  },
  "retry_instruction": "Retry with fewer lineage sections or allow_large_output=true.",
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

## UNKNOWN

- Czy odpowiedzi `indexed` dla bogatszych sekcji zapewniają pełną, samodzielną mapę ID oraz bezstratne rozwinięcie bez kolejnego narzędzia; w badanej sekcji nie wystąpiły indeksowane endpointy.
- Czy `preview` pomaga dobrać dużą sekcję; nie pobierano go w tym etapie.
- Czy istnieje inna istniejąca ścieżka odzyskania dużego `bindings` w małych porcjach; pokazany kontrakt odpowiedzi jej nie oferuje.
- Co spowodowało zmianę rewizji z 1 w poprzednim etapie na 2 w obecnych odpowiedziach.

## FILES_CHANGED

- `walkthrough.md` — wyłącznie raport.
- ACTUAL_DIFF=DIFFS=NONE dla source/test/docs.

