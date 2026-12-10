# R01-I1-R2 — immutable historical report index

## PRODUCER_BINDING

`build_artifact_pipeline` (FULL) oraz `ContextorFacade.analyze_layer` wiążą utrwalany compact artifact report z repozytorium i snapshotem registry w istniejącej transakcji. Pośredni global compact w layer nie jest wiązany. Wewnętrzny `compact_artifact_report` pozostaje v3; zapisywany obiekt ma v4. Current i snapshot otrzymują ten sam obiekt, `report_id`, `index_digest` i `report_digest`. Single-file pozostał poza zakresem.

## REPORT_BODY_INTEGRITY

`report_digest` jest SHA-256 kanonicznego JSON całego raportu oprócz tego jednego pola, obejmuje identity i index digest. `hmac.compare_digest` służy wyłącznie porównaniu. Nie jest to podpis ani odporność na celowe ponowne przeliczenie skrótów. Po zmianie `consumer_count` bez przeliczenia digest reader odmawia `report_digest_mismatch`.

## HISTORICAL_CATALOG

`report_identity.py` utrwala content-addressed katalog z `repo_id`, root, aktywnymi mapami module/artifact ID i historycznymi module paths. `IndexCatalog.historical=True` wyłącza wyprowadzanie ścieżki z nazwy modułu; przy brakującej wymaganej ścieżce file query zwraca `historical_module_paths_incomplete`. Dwa raporty z tym samym katalogiem otrzymują ten sam `index_digest`, ale odrębne `report_id`.

## SEMANTIC_REFERENCE_VALIDATION

Producer i reader walidują rzeczywiste pozycje ID: artifact key/field/definer, consumers, usage, shared keys, clusters i extraction candidates. Definer musi odpowiadać modułowi pełnej nazwy artefaktu. Tekst metadanych usage przypominający ID pozostaje dosłowny; historyczny rewrite dotyczy tylko zdefiniowanych pól referencji. Nie zmieniono coverage/consumer_count.

## STRICT_JSON_BOUNDARY

`read_bound_report` odczytuje bytes raz, odrzuca duplikaty kluczy na każdym poziomie przez `object_pairs_hook`, wartości NaN/Infinity przez `parse_constant` oraz skończoność po parsowaniu (`1e999`). Walidacja drzewa przed canonicalization odrzuca nietekstowe klucze i niekanoniczne typy. Ta sama granica obowiązuje historyczny katalog.

## CONSUMER_ADMISSION

MCP i obie funkcje GUI korzystają z `read_bound_report` przed filtrowaniem, selekcją, reprezentacją i fields. Brak fallbacku do bieżącego engine/registry. MCP zwraca strukturalną odmowę `report_identity_unavailable`; udane odpowiedzi zachowują `report_identity` i `source_report_digest` także przy `fields=[]`. Indexed nie kieruje historycznych ID do `lookup_index_entries`; wskazuje retry named dla tego samego raportu. GUI zapisuje projekcje jako `4_text` i odróżnia skrót raportu źródłowego.

## CROSS_REPOSITORY_WITNESS

Test na dwóch repozytoriach o identycznym basename wykazał `report_repository_mismatch` dla raportu A czytanego jako B. Nie powtarzano produkcyjnego eksperymentu MCP-25.01.

## SAME_REPOSITORY_SUBSTITUTION_WITNESS

Test podmiany `report_identity` między dwoma różnymi raportami tego samego repo, z pozostawionym lub skopiowanym `report_digest`, zwrócił `report_digest_mismatch`. Nie zakładano ponownego użycia ID slot/generation.

## HISTORICAL_REGISTRY_MUTATION_WITNESS

Po zmianie aktywnego registry i GC historyczny raport nadal odczytał pierwotne mapowanie z utrwalonego katalogu. Brak katalogu, zmienione bytes, obcy repo ID katalogu i błędny digest dały jawne odmowy bez fallbacku.

## SERIALIZATION_PARITY

Rzeczywiste writery current (`save_compact_artifact_report`) i snapshot (`save_json`) zapisały deserializacyjnie identyczny raport z tym samym `report_id`, `index_digest` i `report_digest`. Focused FULL i layer testy potwierdziły tę samą identity w odpowiednich plikach current/snapshot.

## DEDUPLICATION_WITNESS

Dwa bindy przy tej samej mapie wytworzyły jeden plik katalogu i różne report IDs.

## RAW_DUPLICATE_KEY_WITNESSES

Negatywne testy raw bytes odrzuciły powtórzenia na poziomie głównym, w `report_identity`, `artifacts`, bloku artefaktu i metadata usage. MCP i obie funkcje GUI odmówiły raw dokumentu z duplikatem przed projekcją.

## PRODUCER_KEY_VALIDATION

Rzeczywisty producer binding odrzucił klucze `1`, `True`, `None`, mieszane `"1"`/`1` i klucz liczbowy zagnieżdżony jako `non_string_json_key`. Odrzucił także `float('nan')` i `float('inf')`.

## HISTORICAL_CATALOG_PARSE_VALIDATION

Katalog z duplikatem klucza, zapisany pod poprawnym SHA-256 jego bytes i ze spójnym przeliczonym report digest, został odrzucony jako `duplicate_json_key` po weryfikacji index digest.

## TEST_RESULTS

- Projektowy `.venv\\Scripts\\python.exe`: Python 3.15.2.
- Celowany zestaw: **97 passed**, 2 dependency warnings (`AuthlibDeprecationWarning`). Obejmował `test_report_identity.py`, GUI i MCP indexed tests, niskopoziomowy `test_indexed_report_query.py`, wybrane rzeczywiste FULL/layer producer tests, test kontraktu dokumentacji i pipeline boundary. Bez pełnego pytest suite.
- Wcześniejszy subset przed migracją testów: 43 passed / 7 failed; przyczyną 7 były testy v3/current-registry sprzeczne z nowym publicznym kontraktem. Cztery duże testy v3 w `test_mcp_regressions.py` także wykazały niezgodność, zostały zastąpione celowanymi testami historycznego bindingu, public API, bounded output i auto representation. Niskopoziomowe testy `report_query` zachowano (przeszły w zestawie 97).
- `git diff --check -- contextor tests`: bez błędów whitespace w zmienionym kodzie/testach/docs. Sam `walkthrough.md` zawiera dosłowne pełne diffy z historycznymi liniami `+ `, więc globalny `git diff --check` raportuje te linie raportu. Nie uruchomiono produkcyjnego FULL ani restartu MCP. Nie wykonano stagingu, commitu lub push.

## REMAINING_LIMITATIONS

- Digest nie stanowi podpisu cyfrowego. `report_id` nie jest canonical revision, `index_digest` nie jest rewizją całego registry ani modelu. General continuation, inne raporty, single-file i storage security pozostają poza tym zakresem.
- Zmiana kodu narzędzia MCP i jego dokumentacji wymaga restartu/reloadu MCP przed certyfikacją działającego transportu. Obecny proces nie został restartowany; LIVE/runtime adoption jest UNKNOWN. Przed kolejną certyfikacją sprawdzić schema/version i freshness po manualnym reloadzie.
- Nie wykonano testów globalnych ani produkcyjnego FULL. Focused testy nie stanowią dowodu ogólnej poprawności semantycznej poza wskazanymi przypadkami.

FILES_CHANGED:
- contextor/core/report_identity.py
- contextor/core/report_query.py
- contextor/core/reporting_engine/artifact_pipeline.py
- contextor/core/api/facade.py
- contextor/mcp/tools/extract_indexed_report_context.py
- contextor/ui/gui_parser.py
- contextor/mcp/docs/extract_indexed_report_context.json
- tests/test_report_identity.py
- tests/mcp/tools/test_extract_indexed_report_context.py
- tests/test_gui_parser_indexed.py
- tests/test_mcp_regressions.py
- tests/test_pipeline.py
- tests/test_repository_identity_initialization.py

EXACT_DIFFS / FULL_DIFF:

diff --git a/contextor/core/api/facade.py b/contextor/core/api/facade.py
index 762b710..3de92e2 100644
--- a/contextor/core/api/facade.py
+++ b/contextor/core/api/facade.py
@@ -41,6 +41,7 @@ from contextor.core.reporting_engine.persistent_registry import (
 
 from contextor.core.reporting_layer.artifact_usage_report import generate_artifact_usage_report
 from contextor.core.reporting_layer.artifact_usage_report_compact import compact_artifact_report
+from contextor.core.report_identity import bind_compact_artifact_report
 from contextor.core.reporting_layer.reporting_llm import generate_llm_markdown
 from contextor.core.reporting_layer.reporting_single_file import (
     generate_single_file_report,
@@ -2062,6 +2063,9 @@ class ContextorFacade:
             report_header=report_header,
             index_dict=index_dict,
         )
+            layer_sliced_reports["artifacts_compact"] = bind_compact_artifact_report(
+                layer_sliced_reports["artifacts_compact"], registry, modules
+            )
 
         if log:
             log(f"Saving 5 layer reports for '{layer_name}'...")
diff --git a/contextor/core/report_query.py b/contextor/core/report_query.py
index ee71d5d..228dff0 100644
--- a/contextor/core/report_query.py
+++ b/contextor/core/report_query.py
@@ -51,6 +51,7 @@ class IndexCatalog:
     module_paths: Mapping[str, str] | None = None
     recovered_modules: Mapping[str, str] | None = None
     recovered_artifacts: Mapping[str, str] | None = None
+    historical: bool = False
 
 
 def registry_maps_from_state(state: Mapping[str, Any]) -> tuple[dict, dict, dict, dict]:
@@ -394,9 +395,24 @@ def resolve_index_query(
             for module_id, module_name in recovered_modules.items()
             if module_id not in catalog.modules
         ]
+        if query_kind == "file" and catalog.historical and module_report_ids is not None:
+            for module_id in module_report_ids:
+                module_name = catalog.modules.get(module_id)
+                if module_name is not None and not (catalog.module_paths or {}).get(module_name):
+                    return {
+                        "status": "unavailable",
+                        "query": query,
+                        "query_kind": query_kind,
+                        "reason": "historical_module_paths_incomplete",
+                        "matches": [],
+                        "suggestions": [],
+                    }
         for module_id, module_name, index_source in indexed_modules:
-            module_path = (catalog.module_paths or {}).get(module_name) or _derived_module_path(module_name)
-            module_path = module_path.replace("\\", "/")
+            module_path = (catalog.module_paths or {}).get(module_name)
+            if not module_path and not catalog.historical:
+                module_path = _derived_module_path(module_name)
+            if module_path:
+                module_path = module_path.replace("\\", "/")
             if query_kind == "module":
                 if module_name == normalized:
                     score, match_kind = 100, "exact_module"
@@ -406,6 +422,8 @@ def resolve_index_query(
                     continue
             else:
                 assert normalized is not None
+                if not module_path:
+                    continue
                 if module_path == normalized:
                     score, match_kind = 100, "exact_path"
                 elif module_path.casefold() == normalized.casefold():
@@ -426,7 +444,9 @@ def resolve_index_query(
                     module_report_ids,
                     path=module_path,
                     path_source=(
-                        "index" if module_name in (catalog.module_paths or {}) else "derived"
+                        "index" if module_name in (catalog.module_paths or {}) else (
+                            "unavailable" if catalog.historical else "derived"
+                        )
                     ),
                     index_source=index_source,
                 )
@@ -681,6 +701,26 @@ def rewrite_selected_indices(
                 rewritten_dict[key] = rewritten_item
             return rewritten_dict
         return value
+
+    def rewrite_historical_usage(usage: dict, artifact_id: str) -> dict:
+        result = {}
+        for category, values in usage.items():
+            items = []
+            is_detail = category.endswith("_detail") or category == "ambiguous_calls_module_indices"
+            for position, item in enumerate(values):
+                field = f"usage.{category}[{position}]"
+                if is_detail and isinstance(item, dict):
+                    rewritten_item = dict(item)
+                    if "module" in rewritten_item:
+                        rewritten_item["module"] = rewrite_nested_module_ids(
+                            rewritten_item["module"], artifact_id, f"{field}.module"
+                        )
+                else:
+                    rewritten_item = rewrite_nested_module_ids(item, artifact_id, field)
+                items.append(rewritten_item)
+            result[category] = items
+        return result
+
     for artifact_id, original in blocks.items():
         resolved_artifact, artifact_source = artifact_name(artifact_id)
         if resolved_artifact is None:
@@ -742,8 +782,10 @@ def rewrite_selected_indices(
             else:
                 block["consumer_module_indices"] = consumer_ids
         if block.get("usage") is not None:
-            rewritten_usage = rewrite_nested_module_ids(
-                block["usage"], str(artifact_id), "usage"
+            rewritten_usage = (
+                rewrite_historical_usage(block["usage"], str(artifact_id))
+                if catalog.historical
+                else rewrite_nested_module_ids(block["usage"], str(artifact_id), "usage")
             )
             block["usage"] = None if rewritten_usage is unresolved else rewritten_usage
         output_key = resolved_artifact if resolve_names else str(artifact_id)
diff --git a/contextor/core/reporting_engine/artifact_pipeline.py b/contextor/core/reporting_engine/artifact_pipeline.py
index c96efa2..47838e5 100644
--- a/contextor/core/reporting_engine/artifact_pipeline.py
+++ b/contextor/core/reporting_engine/artifact_pipeline.py
@@ -7,6 +7,7 @@ from datetime import datetime
 
 from contextor.core.errors import checkpoint
 from contextor.core.program_log import log_program_event
+from contextor.core.report_identity import bind_compact_artifact_report
 
 from contextor.core.reporting_layer.artifact_usage_report import (
     collect_qualified_artifact_identities,
@@ -99,6 +100,9 @@ def build_artifact_pipeline(
             artifact_data,
             index_dict,
         )
+        compact_artifact_data = bind_compact_artifact_report(
+            compact_artifact_data, registry, modules
+        )
         compact_structure_data = compact_structure_report(
             structure_data,
             index_dict,
diff --git a/contextor/mcp/docs/extract_indexed_report_context.json b/contextor/mcp/docs/extract_indexed_report_context.json
index ff5d024..493be7e 100644
--- a/contextor/mcp/docs/extract_indexed_report_context.json
+++ b/contextor/mcp/docs/extract_indexed_report_context.json
@@ -2,7 +2,7 @@
   "version": "1.0.0",
   "tool": "extract_indexed_report_context",
   "purpose": [
-    "[OPTIMIZED] Extracts matching blocks from an indexed artifact report with progressive disclosure and representation negotiation."
+    "Extracts matching blocks from a repository-bound compact artifact report (format v4) using its verified historical index."
   ],
   "parameters": [
     "repo_path (string, required): canonical repository root.",
@@ -20,15 +20,16 @@
     "2. When representation is 'auto', performs candidate size negotiation and returns a compact decision response if indexed representation saves significant payload size.",
     "3. Non-None representation takes deterministic precedence over resolve_indices.",
     "4. evidence_limit (default 3) bounds nested consumer evidence (consumer_modules or consumer_module_indices) and attaches companion truncation flags and expand retry descriptors.",
-    "5. Read-only report extraction tool; does not mutate state."
+    "5. Admission verifies strict JSON, report body digest, repository identity, historical index digest, and indexed references before any filtering or projection. Unbound v3 reports are not migrated automatically.",
+    "6. Historical index_source=active means active when this report's catalog was produced, not active in the current registry. report_id identifies one report instance; index_digest identifies its historical catalog; neither is canonical_revision."
   ],
   "freshness": [],
   "errors": [
-    "Resolution is index-first and shared with the GUI parser. Queries may use an\nartifact/module ID, a ``.py`` path, a full ``module::symbol`` key, or explicit\n``file:``, ``module:``, ``symbol:`` and ``artifact:`` prefixes. Exact matches\nare never replaced by fuzzy guesses; ambiguous and missing queries remain\nexplicit. Active dictionaries fall back to both recovery dictionaries, while\nblocks with unresolved artifact or definer IDs are omitted with diagnostics.",
-    "Omit ``report_path`` to read the current compact artifact report. ``max_items``\ncontrols the number of complete artifact blocks (default 20); pass ``None``\nfor every match. ``total_artifact_count`` and ``truncated`` expose omitted\nmatches. ``fields`` projects top-level keys after bounding; accepted names\nare the keys returned by the shared indexed-query resolver plus\n``total_artifact_count``, ``truncated``, and ``data_source``. Invalid\nprojections return the exact current allowlist."
+    "Resolution is index-first and shared with the GUI parser. Queries may use an artifact/module ID, a .py path, a full module::symbol key, or explicit prefixes. Ambiguity remains explicit. Missing or corrupt historical catalogs, foreign repository identity, invalid JSON and unresolved indexed references refuse interpretation without current-registry fallback.",
+    "Omit report_path to read the current compact artifact report. max_items bounds complete blocks and evidence_limit bounds nested consumers. report_identity and source_report_digest remain present in successful responses even with fields=[]. Indexed historical IDs must be resolved by repeating the same query against the same report_path with representation=named, comparing report_id and index_digest."
   ],
   "usage_notes": [
-    "LLM use: prefer this over reading a whole compact JSON when one file, symbol, or\nID is relevant. Inspect resolution/diagnostics and narrow an ambiguous query;\ndo not treat suggestions as confirmed matches. Use ``lookup_index_entries`` to resolve indexed IDs in batch."
+    "Inspect resolution and diagnostics; narrow ambiguous queries without treating suggestions as matches. Do not send historical IDs to lookup_index_entries, which reads the current registry. This report has no claimed canonical revision."
   ],
   "examples": []
 }
diff --git a/contextor/mcp/tools/extract_indexed_report_context.py b/contextor/mcp/tools/extract_indexed_report_context.py
index 7fe5126..46f4f53 100644
--- a/contextor/mcp/tools/extract_indexed_report_context.py
+++ b/contextor/mcp/tools/extract_indexed_report_context.py
@@ -2,9 +2,10 @@ import json
 from pathlib import Path
 
 from contextor.core import report_query
+from contextor.core.report_identity import ReportIdentityError, read_bound_report
+from contextor.core.repository_identity import RepositoryIdentityError
 from contextor.mcp import query_helpers
 from contextor.mcp import representation as mcp_rep
-from contextor.mcp import runtime as mcp_runtime
 from contextor.mcp import report_helpers
 
 
@@ -43,32 +44,7 @@ def extract_indexed_report_context(
         if not selected_path or not selected_path.is_file():
             return "Error: No indexed artifact report found. Run analysis or pass report_path."
 
-        report = json.loads(selected_path.read_text(encoding="utf-8"))
-        engine = mcp_runtime.get_or_init_engine(root)
-        live_registry = getattr(engine, "registry", None) if engine else None
-        use_live_registry = (
-            engine is not None
-            and getattr(engine, "provenance", None) == "live"
-            and not getattr(engine.state, "resync_required", False)
-            and live_registry is not None
-        )
-        module_paths = None
-        if engine:
-            module_paths = {
-                str(module_name): str(module.path)
-                for module_name, module in engine.state.modules.items()
-                if getattr(module, "path", None)
-            }
-        if use_live_registry:
-            with live_registry.read_transaction():
-                catalog = report_query.catalog_from_registry_state(
-                    live_registry._state,
-                    module_paths=module_paths,
-                )
-        else:
-            catalog = report_query.catalog_from_registry(
-                str(root), module_paths=module_paths
-            )
+        report, catalog = read_bound_report(selected_path, root)
         if public_api_only:
             report = report_query.filter_public_artifact_report(report, catalog)
 
@@ -147,7 +123,7 @@ def extract_indexed_report_context(
                 }
 
             if fields is not None:
-                allowed_fields = set(result)
+                allowed_fields = set(result) | {"report_identity", "source_report_digest"}
                 unknown_fields = sorted(set(fields) - allowed_fields)
                 if unknown_fields:
                     return json.dumps({
@@ -160,6 +136,9 @@ def extract_indexed_report_context(
             if expand_descriptor is not None:
                 result["expand"] = expand_descriptor
 
+            result["report_identity"] = report["report_identity"]
+            result["source_report_digest"] = report["report_digest"]
+
             return json.dumps(result, indent=2, ensure_ascii=False)
 
         # ------------------------------------------------------------------
@@ -174,6 +153,8 @@ def extract_indexed_report_context(
             "total_artifact_count",
             "truncated",
             "data_source",
+            "report_identity",
+            "source_report_digest",
         }
         if fields is not None:
             unknown_fields = sorted(set(fields) - domain_allowed)
@@ -283,13 +264,16 @@ def extract_indexed_report_context(
             if expand_descriptor is not None:
                 cand_res["expand"] = expand_descriptor
 
+            cand_res["report_identity"] = report["report_identity"]
+            cand_res["source_report_digest"] = report["report_digest"]
+
             if target_rep == "named":
                 cand_res["representation"] = "named"
                 if expand_rep == "auto":
                     cand_res["requested_representation"] = "auto"
             elif target_rep == "indexed":
                 cand_res["representation"] = "indexed"
-                cand_res["resolve_via"] = "lookup_index_entries"
+                cand_res["resolve_with"] = "Repeat this query against the same report_path with representation='named'; compare report_id and index_digest."
 
             return cand_res
 
@@ -376,7 +360,22 @@ def extract_indexed_report_context(
             "sizes": sizes,
             "evidence": evidence,
             "options": options,
+            "report_identity": report["report_identity"],
+            "source_report_digest": report["report_digest"],
         }
         return json.dumps(decision_res, indent=2, ensure_ascii=False)
+    except ReportIdentityError as exc:
+        return json.dumps({
+            "status": "report_identity_unavailable",
+            "reason": exc.reason,
+            "report_path": str(selected_path),
+        }, ensure_ascii=False, indent=2)
+    except RepositoryIdentityError as exc:
+        return json.dumps({
+            "status": "report_identity_unavailable",
+            "reason": "repository_identity_unavailable",
+            "detail": str(exc),
+            "report_path": str(selected_path),
+        }, ensure_ascii=False, indent=2)
     except Exception as e:
         return f"Error extracting indexed report context: {e}"
diff --git a/contextor/ui/gui_parser.py b/contextor/ui/gui_parser.py
index 1f5030a..aa51d49 100644
--- a/contextor/ui/gui_parser.py
+++ b/contextor/ui/gui_parser.py
@@ -12,11 +12,11 @@ import tkinter as tk
 from tkinter import filedialog, messagebox, ttk
 
 from contextor.core.report_query import (
-    catalog_from_registry,
     filter_public_artifact_report,
     query_indexed_report,
     rewrite_selected_indices,
 )
+from contextor.core.report_identity import read_bound_report
 from contextor.ui import theme
 from contextor.ui.path_memory import load_state, save_state
 from contextor.ui.progress_widget import create_progress_bar, run_with_progress
@@ -45,20 +45,15 @@ def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
 
     base_name = os.path.basename(json_path)
 
-    with open(json_path, encoding="utf-8") as f:
-        data = json.load(f)
-
-    if str(data.get("_format_version", "1")) != "3":
-        raise Exception("This tool requires an indexed compact report (schema v3).")
+    data, catalog = read_bound_report(json_path, repo_path)
 
     artifacts = data.get("artifacts", {})
     if not isinstance(artifacts, dict):
         raise Exception("Report must contain an 'artifacts' object.")
-    catalog = catalog_from_registry(repo_path)
     rewritten_artifacts, diagnostics = rewrite_selected_indices(artifacts, catalog)
 
     rewritten_data = {
-        "_format_version": "3_text",
+        "_format_version": "4_text",
         "_format_note": (
             "Rewritten from schema v3 using persistent identity registries "
             "and recovery dictionaries."
@@ -71,6 +66,8 @@ def rewrite_index_to_text(json_path, repo_path, output_dir="output"):
         "shared_artifact_count": data.get("shared_artifact_count", 0),
         "index_diagnostics": diagnostics,
         "artifacts": rewritten_artifacts,
+        "report_identity": data["report_identity"],
+        "source_report_digest": data["report_digest"],
     }
 
     if "shared_artifact_keys" in data:
@@ -115,15 +112,10 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output"
     if not os.path.exists(json_path):
         raise FileNotFoundError(f"File {json_path} does not exist.")
 
-    with open(json_path, encoding="utf-8") as f:
-        data = json.load(f)
-
-    if str(data.get("_format_version", "1")) != "3":
-        raise Exception("This parser requires an indexed compact report (schema v3). Please use the newest Contextor to generate reports.")
+    data, catalog = read_bound_report(json_path, repo_path)
 
     if not isinstance(data.get("artifacts"), dict) or not data["artifacts"]:
         raise Exception("Report must contain 'artifacts'.")
-    catalog = catalog_from_registry(repo_path)
     query_data = filter_public_artifact_report(data, catalog) if public_api_only else data
     query_result = query_indexed_report(
         query_data,
@@ -135,7 +127,7 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output"
     filtered_artifacts = query_result["artifacts"]
 
     parsed_data = {
-        "_format_version": "3",
+        "_format_version": "4_text",
         "_format_note": data.get("_format_note", ""),
         "report_header": data.get("report_header", {}),
         "runtime": data.get("runtime", {}),
@@ -146,6 +138,8 @@ def parse_and_filter_json(json_path, search_term, repo_path, output_dir="output"
         "query_resolution": query_result["resolution"],
         "query_diagnostics": query_result["diagnostics"],
         "artifacts": filtered_artifacts,
+        "report_identity": data["report_identity"],
+        "source_report_digest": data["report_digest"],
     }
 
     sanitized_name = search_term.replace(".", "_").replace("/", "_")
diff --git a/tests/mcp/tools/test_extract_indexed_report_context.py b/tests/mcp/tools/test_extract_indexed_report_context.py
index 0e02542..031f6fe 100644
--- a/tests/mcp/tools/test_extract_indexed_report_context.py
+++ b/tests/mcp/tools/test_extract_indexed_report_context.py
@@ -1,164 +1,155 @@
 import json
-from contextlib import contextmanager
+import hashlib
 from types import SimpleNamespace
 
-import pytest
+from contextor.core.report_identity import _canonical_bytes, _report_digest, bind_compact_artifact_report
+from contextor.mcp.tools.extract_indexed_report_context import extract_indexed_report_context
+from tests.test_report_identity import bound_report
 
-from contextor.core.reporting_engine.persistent_registry import (
-    PersistentIdentityRegistry,
-)
-from contextor.mcp import runtime as mcp_runtime
-from contextor.mcp.tools import extract_indexed_report_context as tool_module
 
-
-REQUEST = {
-    "query": "contextor/mcp/tools/extract_indexed_report_context.py",
-    "report_path": "",
-    "resolve_indices": False,
-    "public_api_only": False,
-    "max_items": 20,
-    "fields": None,
-    "evidence_limit": 3,
-    "representation": "indexed",
-}
-
-
-def _setup(tmp_path):
-    source = tmp_path / "contextor" / "mcp" / "tools" / "extract_indexed_report_context.py"
-    source.parent.mkdir(parents=True)
-    source.write_text("value = 1\n", encoding="utf-8")
-
-    report_path = tmp_path / "report.json"
-    report_path.write_text(
-        json.dumps(
-            {
-                "artifacts": {
-                    "A1/1": {
-                        "definer_module": "266/1",
-                        "consumer_module_indices": [],
-                    }
-                }
-            }
-        ),
-        encoding="utf-8",
-    )
-
-    registry = PersistentIdentityRegistry(str(tmp_path))
+def test_historical_named_indexed_parity_without_live_registry(tmp_path, monkeypatch):
+    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
     with registry.transaction():
-        registry._state["module_registry"]["path_to_id"] = {
-            "contextor.mcp.tools.extract_indexed_report_context": "266/1"
-        }
-        registry._state["module_registry"]["id_to_path"] = {
-            "266/1": "contextor.mcp.tools.extract_indexed_report_context"
-        }
-        registry._state["artifact_registry"]["path_to_id"] = {
-            "contextor.mcp.tools.extract_indexed_report_context::value": "A1/1"
-        }
-        registry._state["artifact_registry"]["id_to_path"] = {
-            "A1/1": "contextor.mcp.tools.extract_indexed_report_context::value"
+        registry.sync_with_workspace(set(), set())
+    from contextor.mcp import runtime as mcp_runtime
+    from contextor.core import report_query
+
+    def forbidden(*_args, **_kwargs):
+        raise AssertionError("current engine/registry must not be queried")
+
+    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", forbidden)
+    monkeypatch.setattr(report_query, "catalog_from_registry", forbidden)
+    named = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="named"
+    ))
+    indexed = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="indexed"
+    ))
+    assert named["report_identity"] == indexed["report_identity"] == report["report_identity"]
+    assert named["source_report_digest"] == indexed["source_report_digest"] == report["report_digest"]
+    assert "pkg::run" in named["artifacts"]
+    assert artifact_id in indexed["artifacts"]
+    assert "resolve_via" not in indexed
+
+
+def test_mcp_admission_cannot_be_bypassed_by_projection(tmp_path):
+    _, path, _, _, _ = bound_report(tmp_path / "repo")
+    raw = path.read_bytes()
+    path.write_bytes(raw[:-1] + b',"artifact_count":1}')
+    for representation in (None, "named", "indexed", "auto"):
+        result = json.loads(extract_indexed_report_context(
+            repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+            representation=representation, fields=[], max_items=0,
+        ))
+        assert result["status"] == "report_identity_unavailable"
+        assert result["reason"] == "duplicate_json_key"
+
+
+def test_v3_report_is_refused_without_current_registry_fallback(tmp_path):
+    _, path, _, _, _ = bound_report(tmp_path / "repo")
+    path.write_text('{"_format_version":"3","artifacts":{}}', encoding="utf-8")
+    result = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path)
+    ))
+    assert result["status"] == "report_identity_unavailable"
+    assert result["reason"] == "unbound_or_unsupported_report"
+
+
+def test_public_api_filter_and_bounded_historical_projection(tmp_path):
+    report, path, registry, module_id, _ = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg"}, {"pkg::run", "pkg::_private"})
+        private_id = registry.get_artifact_id("pkg::_private")
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["artifacts"] = dict(raw["artifacts"])
+        raw["artifacts"][private_id] = {
+            "artifact_id": private_id, "definer_module": module_id,
+            "consumer_module_indices": [module_id], "consumer_count": 1,
         }
-
-    state = SimpleNamespace(
-        modules={
-            "contextor.mcp.tools.extract_indexed_report_context": SimpleNamespace(
-                path="contextor/mcp/tools/extract_indexed_report_context.py"
-            )
-        },
-        resync_required=False,
-    )
-    return report_path, registry, state
-
-
-def test_fresh_live_reuses_engine_registry_with_exact_byte_parity(tmp_path, monkeypatch):
-    report_path, registry, state = _setup(tmp_path)
-    engine = SimpleNamespace(state=state, provenance="live", registry=registry)
-    monkeypatch.setattr(
-        tool_module.report_helpers,
-        "get_canonical_report",
-        lambda *_args: report_path,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
-
-    counts = {"engine": 0, "read_transaction": 0, "fallback": 0}
-    original_read = registry.read_transaction
-    original_fallback = tool_module.report_query.catalog_from_registry
-
-    @contextmanager
-    def counted_read():
-        counts["read_transaction"] += 1
-        with original_read():
-            yield
-
-    def counted_fallback(*args, **kwargs):
-        counts["fallback"] += 1
-        return original_fallback(*args, **kwargs)
-
-    monkeypatch.setattr(registry, "read_transaction", counted_read)
-    monkeypatch.setattr(tool_module.report_query, "catalog_from_registry", counted_fallback)
-    monkeypatch.setattr(
-        mcp_runtime,
-        "get_or_init_engine",
-        lambda _root: counts.__setitem__("engine", counts["engine"] + 1) or engine,
-    )
-
-    optimized = tool_module.extract_indexed_report_context(
-        repo_path=str(tmp_path), **REQUEST
-    )
-
-    monkeypatch.setattr(engine, "provenance", "snapshot")
-    fallback = tool_module.extract_indexed_report_context(
-        repo_path=str(tmp_path), **REQUEST
-    )
-
-    assert optimized == fallback
-    result = json.loads(optimized)
-    assert result["resolution"]["matches"][0]["id"] == "266/1"
-    assert result["artifact_count"] == 1
-    assert result["truncated"] is False
-    assert result["representation"] == "indexed"
-    assert result["resolve_via"] == "lookup_index_entries"
-    assert len(optimized.encode("utf-8")) == len(fallback.encode("utf-8"))
-    assert counts == {"engine": 2, "read_transaction": 1, "fallback": 1}
-
-
-@pytest.mark.parametrize(
-    "engine_factory",
-    [
-        lambda _state, _registry: None,
-        lambda state, _registry: SimpleNamespace(
-            state=state, provenance="snapshot", registry=_registry
-        ),
-        lambda state, _registry: SimpleNamespace(state=state, provenance="live"),
-        lambda state, registry: SimpleNamespace(
-            state=SimpleNamespace(modules=state.modules, resync_required=True),
-            provenance="live",
-            registry=registry,
-        ),
-    ],
-)
-def test_nonusable_engine_keeps_catalog_fallback(tmp_path, monkeypatch, engine_factory):
-    report_path, registry, state = _setup(tmp_path)
-    engine = engine_factory(state, registry)
-    monkeypatch.setattr(
-        tool_module.report_helpers,
-        "get_canonical_report",
-        lambda *_args: report_path,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: engine)
-
-    calls = {"fallback": 0}
-    original = tool_module.report_query.catalog_from_registry
-
-    def counted(*args, **kwargs):
-        calls["fallback"] += 1
-        return original(*args, **kwargs)
-
-    monkeypatch.setattr(tool_module.report_query, "catalog_from_registry", counted)
-    result = json.loads(
-        tool_module.extract_indexed_report_context(
-            repo_path=str(tmp_path), **REQUEST
+        raw["artifact_count"] = 2
+        bound = bind_compact_artifact_report(
+            raw, registry, {"pkg": SimpleNamespace(path="pkg.py")}
         )
-    )
-
-    assert result["resolution"]["matches"][0]["id"] == "266/1"
-    assert calls["fallback"] == 1
+    path.write_bytes(_canonical_bytes(bound))
+    all_result = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation="named", evidence_limit=None,
+    ))
+    public = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation="named", public_api_only=True, evidence_limit=None,
+    ))
+    assert set(all_result["artifacts"]) == {"pkg::run", "pkg::_private"}
+    assert set(public["artifacts"]) == {"pkg::run"}
+    bounded = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation="indexed", max_items=1, fields=["artifacts"],
+    ))
+    assert len(bounded["artifacts"]) == 1
+    assert bounded["report_identity"] == bound["report_identity"]
+    assert bounded["source_report_digest"] == bound["report_digest"]
+
+
+def test_auto_representation_decision_keeps_report_identity(tmp_path):
+    report, path, registry, module_id, artifact_id = bound_report(tmp_path / "repo")
+    consumers = {f"deeply.nested.consumer_module_{i:03d}" for i in range(60)}
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg", *consumers}, {"pkg::run"})
+        consumer_ids = sorted(registry.get_module_id(name) for name in consumers)
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["artifacts"] = {
+            artifact_id: {
+                "artifact_id": artifact_id, "definer_module": module_id,
+                "consumer_module_indices": consumer_ids,
+                "consumer_count": len(consumer_ids),
+            }
+        }
+        paths = {"pkg": SimpleNamespace(path="pkg.py")}
+        paths.update({name: SimpleNamespace(path=f"fixtures/{i:03d}.py") for i, name in enumerate(sorted(consumers))})
+        bound = bind_compact_artifact_report(raw, registry, paths)
+    path.write_bytes(_canonical_bytes(bound))
+    decision = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation="auto", evidence_limit=None,
+    ))
+    assert decision["status"] == "representation_decision_required"
+    assert decision["report_identity"] == bound["report_identity"]
+    assert decision["source_report_digest"] == bound["report_digest"]
+    assert decision["options"]["named"]["representation"] == "named"
+    assert decision["options"]["indexed"]["representation"] == "indexed"
+    bounded = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path),
+        representation="named", evidence_limit=3,
+    ))
+    item = bounded["artifacts"]["pkg::run"]
+    assert item["consumer_count"] == 60
+    assert len(item["consumer_modules"]) == 3
+    assert item["consumer_modules_truncated"] is True
+    assert bounded["expand"]["retry_with_full_evidence"]["evidence_limit"] is None
+    assert bounded["report_identity"] == bound["report_identity"]
+
+
+def test_missing_historical_module_path_refuses_file_query_without_workspace_lookup(tmp_path):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    old_digest = report["report_identity"]["index_digest"]
+    index_dir = registry.registry_dir / "report_indexes"
+    payload = json.loads((index_dir / f"{old_digest}.json").read_text(encoding="utf-8"))
+    payload["module_paths"] = {}
+    serialized = _canonical_bytes(payload)
+    new_digest = hashlib.sha256(serialized).hexdigest()
+    (index_dir / f"{new_digest}.json").write_bytes(serialized)
+    report["report_identity"]["index_digest"] = new_digest
+    report["report_digest"] = _report_digest(report)
+    path.write_bytes(_canonical_bytes(report))
+    file_query = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="pkg.py", report_path=str(path), representation="named"
+    ))
+    assert file_query["resolution"]["status"] == "unavailable"
+    assert file_query["resolution"]["reason"] == "historical_module_paths_incomplete"
+    module_query = json.loads(extract_indexed_report_context(
+        repo_path=str(tmp_path / "repo"), query="module:pkg", report_path=str(path), representation="named"
+    ))
+    assert module_query["resolution"]["status"] == "matched"
+    assert module_query["resolution"]["matches"][0]["path_source"] == "unavailable"
diff --git a/tests/test_gui_parser_indexed.py b/tests/test_gui_parser_indexed.py
index 501aebd..ee60f69 100644
--- a/tests/test_gui_parser_indexed.py
+++ b/tests/test_gui_parser_indexed.py
@@ -1,88 +1,39 @@
-"""Dedicated GUI integration tests for the shared indexed-report resolver."""
-
 import json
 
-from contextor.core.report_query import IndexCatalog, query_indexed_report
-from contextor.ui import gui_parser
-
-
-def test_gui_parser_matches_core_and_keeps_zero_consumer_public_api(tmp_path, monkeypatch):
-    catalog = IndexCatalog(
-        modules={"1/1": "main", "2/1": "pkg.cli"},
-        artifacts={"A1/1": "main::main", "A2/1": "main::_private"},
-        module_paths={"main": "main.py", "pkg.cli": "pkg/cli.py"},
-    )
-    report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A1/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1"],
-                "consumer_count": 0,
-                "nested": {"text": "whole }, block"},
-            },
-            "A2/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": [],
-                "consumer_count": 2,
-            },
-        },
-    }
-    report_path = tmp_path / "artifacts.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(gui_parser, "catalog_from_registry", lambda _repo: catalog)
-
-    output_path = gui_parser.parse_and_filter_json(
-        str(report_path),
-        "main.py",
-        str(tmp_path),
-        output_dir=str(tmp_path / "output"),
-        public_api_only=True,
-    )
-    saved = json.loads(open(output_path, encoding="utf-8").read())
-    core = query_indexed_report(report, "main.py", catalog, repo_root=str(tmp_path))
+import pytest
 
-    assert saved["artifacts"] == {"main::main": core["artifacts"]["main::main"]}
-    assert saved["artifact_count"] == 1
-    assert saved["artifacts"]["main::main"]["nested"]["text"] == "whole }, block"
-    assert saved["query_resolution"]["status"] == "matched"
+from contextor.core.report_identity import ReportIdentityError
+from contextor.ui import gui_parser
+from tests.test_report_identity import bound_report
 
 
-def test_full_gui_rewriter_uses_shared_recovery_and_omits_unknown_blocks(
-    tmp_path, monkeypatch
-):
-    catalog = IndexCatalog(
-        modules={"1/1": "main"},
-        artifacts={"A1/1": "main::run"},
-        recovered_modules={"9/1": "old.module"},
-        recovered_artifacts={"A9/1": "old.module::run"},
+def test_gui_consumers_use_the_historical_report_and_preserve_source_identity(tmp_path):
+    report, path, registry, _, artifact_id = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        registry.sync_with_workspace(set(), set())
+    rewritten_path = gui_parser.rewrite_index_to_text(
+        str(path), str(tmp_path / "repo"), output_dir=str(tmp_path / "output")
     )
-    report = {
-        "_format_version": "3",
-        "shared_artifact_keys": ["A1/1", "A9/1", "A404/1"],
-        "artifacts": {
-            "A1/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": ["9/1", "404/1"],
-            },
-            "A9/1": {"definer_module": "9/1", "consumer_module_indices": []},
-            "A404/1": {"definer_module": "1/1", "consumer_module_indices": []},
-        },
-    }
-    report_path = tmp_path / "artifacts.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(gui_parser, "catalog_from_registry", lambda _repo: catalog)
-
-    output_path = gui_parser.rewrite_index_to_text(
-        str(report_path), str(tmp_path), output_dir=str(tmp_path / "output")
+    filtered_path = gui_parser.parse_and_filter_json(
+        str(path), "pkg.py", str(tmp_path / "repo"), output_dir=str(tmp_path / "output")
     )
-    saved = json.loads(open(output_path, encoding="utf-8").read())
-
-    assert set(saved["artifacts"]) == {"main::run", "old.module::run"}
-    assert saved["artifacts"]["main::run"]["consumer_modules"] == ["old.module"]
-    assert saved["shared_artifacts"] == ["main::run", "old.module::run"]
-    assert saved["index_diagnostics"]["omitted_blocks"][0]["artifact_id"] == "A404/1"
-    assert {item.get("module_id") for item in saved["index_diagnostics"]["dropped_references"]} == {
-        "404/1",
-        None,
-    }
+    rewritten = json.loads(open(rewritten_path, encoding="utf-8").read())
+    filtered = json.loads(open(filtered_path, encoding="utf-8").read())
+    for result in (rewritten, filtered):
+        assert result["_format_version"] == "4_text"
+        assert result["report_identity"] == report["report_identity"]
+        assert result["source_report_digest"] == report["report_digest"]
+        assert "pkg::run" in result["artifacts"]
+        assert result["artifacts"]["pkg::run"]["artifact_id"] == artifact_id
+
+
+@pytest.mark.parametrize("consumer", ["rewrite", "filter"])
+def test_gui_consumers_reject_raw_duplicate_keys(tmp_path, consumer):
+    _, path, _, _, _ = bound_report(tmp_path / "repo")
+    raw = path.read_bytes()
+    path.write_bytes(raw[:-1] + b',"artifact_count":1}')
+    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
+        if consumer == "rewrite":
+            gui_parser.rewrite_index_to_text(str(path), str(tmp_path / "repo"))
+        else:
+            gui_parser.parse_and_filter_json(str(path), "pkg.py", str(tmp_path / "repo"))
diff --git a/tests/test_mcp_regressions.py b/tests/test_mcp_regressions.py
index 23c1862..2ce3287 100644
--- a/tests/test_mcp_regressions.py
+++ b/tests/test_mcp_regressions.py
@@ -1642,962 +1642,12 @@ def test_lookup_index_entries_large_output_preflight_gate(tmp_path, monkeypatch)
 
 
 
-def test_extract_indexed_report_context_returns_every_shared_resolver_block(tmp_path, monkeypatch):
-    catalog = IndexCatalog(
-        modules={"1/1": "main", "2/1": "pkg.cli"},
-        artifacts={"A1/1": "main::main", "A2/1": "pkg.cli::main"},
-        module_paths={"main": "main.py", "pkg.cli": "pkg/cli.py"},
-    )
-    report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A1/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1"],
-                "nested": {"text": "complete }, block"},
-            },
-            "A2/1": {
-                "definer_module": "2/1",
-                "consumer_module_indices": [],
-            },
-        },
-    }
-    report_path = tmp_path / "report.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: catalog,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
-
-    raw = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="pkg/cli.py",
-        report_path=str(report_path),
-    ))
-    result = json.loads(raw)
-    expected = query_indexed_report(report, "pkg/cli.py", catalog, repo_root=str(tmp_path))
-
-    for k, v in expected["artifacts"].items():
-        v["consumer_modules_truncated"] = False
-        v["consumer_count"] = len(v.get("consumer_modules", []))
-    assert result["artifacts"] == expected["artifacts"]
-    assert result["artifact_count"] == 2
-    assert result["total_artifact_count"] == 2
-    assert result["truncated"] is False
-    assert result["artifacts"]["main::main"]["nested"]["text"] == "complete }, block"
-
-    bounded = json.loads(asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path),
-        max_items=1, fields=["artifacts", "artifact_count", "total_artifact_count", "truncated"],
-    )))
-    assert bounded["artifact_count"] == 1
-    assert bounded["total_artifact_count"] == 2
-    assert bounded["truncated"] is True
-
-    unbounded = json.loads(asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path),
-        max_items=None, fields=["artifacts", "truncated"],
-    )))
-    assert len(unbounded["artifacts"]) == 2
-    assert unbounded["truncated"] is False
-
-
-def test_extract_indexed_report_context_can_filter_to_public_api(tmp_path, monkeypatch):
-    catalog = IndexCatalog(
-        modules={"1/1": "pkg.cli"},
-        artifacts={
-            "A1/1": "pkg.cli::run",
-            "A2/1": "pkg.cli::_helper",
-            "A3/1": "pkg.cli::__enter__",
-        },
-        module_paths={"pkg.cli": "pkg/cli.py"},
-    )
-    report = {
-        "_format_version": "3",
-        "artifacts": {
-            artifact_id: {
-                "definer_module": "1/1",
-                "consumer_module_indices": [],
-                "consumer_count": 0,
-            }
-            for artifact_id in catalog.artifacts
-        },
-    }
-    report_path = tmp_path / "report.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: catalog,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
-
-    all_artifacts = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path), query="pkg/cli.py", report_path=str(report_path)
-        ))
-    )
-    public_only = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path),
-            query="pkg/cli.py",
-            report_path=str(report_path),
-            public_api_only=True,
-        ))
-    )
-
-    assert set(all_artifacts["artifacts"]) == {
-        "pkg.cli::run",
-        "pkg.cli::_helper",
-        "pkg.cli::__enter__",
-    }
-    assert set(public_only["artifacts"]) == {
-        "pkg.cli::run",
-        "pkg.cli::__enter__",
-    }
-    assert public_only["artifact_count"] == 2
-
-
-def test_extract_indexed_report_context_nested_progressive_disclosure(tmp_path, monkeypatch):
-    catalog = IndexCatalog(
-        modules={
-            "1/1": "main",
-            "2/1": "pkg.c1",
-            "3/1": "pkg.c2",
-            "4/1": "pkg.c3",
-            "5/1": "pkg.c4",
-            "6/1": "pkg.c5",
-        },
-        artifacts={
-            "A1/1": "main::service",
-            "A2/1": "main::isolated",
-        },
-        module_paths={"main": "main.py"},
-    )
-    report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A1/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1", "3/1", "4/1", "5/1", "6/1"],
-                "consumer_count": 5,
-            },
-            "A2/1": {
-                "definer_module": "1/1",
-                "consumer_module_indices": [],
-                "consumer_count": 0,
-            },
-        },
-    }
-    report_path = tmp_path / "report.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: catalog,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
-
-    # 1. Default Resolved (cap 3)
-    raw_default = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-    ))
-    res_default = json.loads(raw_default)
-    art1 = res_default["artifacts"]["main::service"]
-    assert art1["consumer_count"] == 5
-    assert art1["consumer_modules"] == ["pkg.c1", "pkg.c2", "pkg.c3"]
-    assert art1["consumer_modules_truncated"] is True
-
-    art2 = res_default["artifacts"]["main::isolated"]
-    assert art2["consumer_count"] == 0
-    assert art2["consumer_modules"] == []
-    assert art2["consumer_modules_truncated"] is False
-
-    # Expand descriptor check
-    assert "expand" in res_default
-    exp = res_default["expand"]
-    assert exp["available"] is True
-    assert exp["retry_with_full_evidence"] == {
-        "query": "main.py",
-        "report_path": str(report_path),
-        "resolve_indices": True,
-        "public_api_only": False,
-        "max_items": 20,
-        "fields": None,
-        "evidence_limit": None,
-    }
-    assert exp["retry_fully_lossless"] == {
-        "query": "main.py",
-        "report_path": str(report_path),
-        "resolve_indices": True,
-        "public_api_only": False,
-        "max_items": None,
-        "fields": None,
-        "evidence_limit": None,
-    }
-
-    # 2. Default Indexed (cap 3)
-    raw_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        resolve_indices=False,
-    ))
-    res_indexed = json.loads(raw_indexed)
-    art1_idx = res_indexed["artifacts"]["A1/1"]
-    assert art1_idx["consumer_count"] == 5
-    assert art1_idx["consumer_module_indices"] == ["2/1", "3/1", "4/1"]
-    assert art1_idx["consumer_module_indices_truncated"] is True
-    # Logical parity
-    assert [catalog.modules[m] for m in art1_idx["consumer_module_indices"]] == art1["consumer_modules"]
-
-    # 3. evidence_limit = 0
-    raw_zero = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        evidence_limit=0,
-    ))
-    res_zero = json.loads(raw_zero)
-    assert res_zero["artifacts"]["main::service"]["consumer_modules"] == []
-    assert res_zero["artifacts"]["main::service"]["consumer_count"] == 5
-    assert res_zero["artifacts"]["main::service"]["consumer_modules_truncated"] is True
-    assert res_zero["artifacts"]["main::isolated"]["consumer_modules_truncated"] is False
-
-    # 4. evidence_limit = None (lossless evidence)
-    raw_full = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        evidence_limit=None,
-    ))
-    res_full = json.loads(raw_full)
-    assert len(res_full["artifacts"]["main::service"]["consumer_modules"]) == 5
-    assert res_full["artifacts"]["main::service"]["consumer_modules_truncated"] is False
-    assert "expand" not in res_full
-
-    # 5. Fully lossless: max_items=None, evidence_limit=None
-    raw_lossless = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=None,
-        evidence_limit=None,
-    ))
-    res_lossless = json.loads(raw_lossless)
-    assert res_lossless["artifact_count"] == 2
-    assert len(res_lossless["artifacts"]["main::service"]["consumer_modules"]) == 5
-    assert res_lossless["truncated"] is False
-    assert "expand" not in res_lossless
-
-    # 6. fields excluding artifacts => no expand descriptor
-    raw_fields_no_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        fields=["resolution", "total_artifact_count"],
-    ))
-    res_fields_no_art = json.loads(raw_fields_no_art)
-    assert "expand" not in res_fields_no_art
-    assert "artifacts" not in res_fields_no_art
-    assert res_fields_no_art["total_artifact_count"] == 2
-
-    # 7. fields including artifacts => expand descriptor is attached
-    raw_fields_with_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        fields=["artifacts", "artifact_count"],
-    ))
-    res_fields_with_art = json.loads(raw_fields_with_art)
-    assert "expand" in res_fields_with_art
-    assert "artifacts" in res_fields_with_art
-
-    # 8. negative evidence_limit (Contextor convention: safe_limit = max(0, limit))
-    raw_neg = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        evidence_limit=-1,
-    ))
-    res_neg = json.loads(raw_neg)
-    assert res_neg["artifacts"]["main::service"]["consumer_modules"] == []
-    assert res_neg["artifacts"]["main::service"]["consumer_count"] == 5
-    assert res_neg["artifacts"]["main::service"]["consumer_modules_truncated"] is True
-
-    # 9. Non-default parameter preservation in expand retry descriptors
-    raw_nondefault = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        resolve_indices=False,
-        public_api_only=True,
-        max_items=1,
-        fields=["artifacts", "artifact_count"],
-    ))
-    res_nondefault = json.loads(raw_nondefault)
-    assert "expand" in res_nondefault
-    exp_nd = res_nondefault["expand"]
-    assert exp_nd["available"] is True
-    assert exp_nd["retry_with_full_evidence"] == {
-        "query": "main.py",
-        "report_path": str(report_path),
-        "resolve_indices": False,
-        "public_api_only": True,
-        "max_items": 1,
-        "fields": ["artifacts", "artifact_count"],
-        "evidence_limit": None,
-    }
-    assert exp_nd["retry_fully_lossless"] == {
-        "query": "main.py",
-        "report_path": str(report_path),
-        "resolve_indices": False,
-        "public_api_only": True,
-        "max_items": None,
-        "fields": ["artifacts", "artifact_count"],
-        "evidence_limit": None,
-    }
 
 
-def test_extract_indexed_report_context_representation_negotiation(tmp_path, monkeypatch):
-    # Setup catalog with multiple artifacts to test auto above/below threshold and S2 parity
-    catalog = IndexCatalog(
-        modules={
-            "1/1": "main",
-            "2/1": "pkg.alpha",
-            "3/1": "pkg.beta",
-            "4/1": "pkg.gamma",
-            "5/1": "pkg.delta",
-            "6/1": "pkg.epsilon",
-            "7/1": "pkg.zeta",
-            "8/1": "pkg.eta",
-        },
-        artifacts={
-            "A10/1": "main::art_ten",
-            "A20/1": "main::art_twenty",
-            "A30/1": "main::art_thirty",
-            "A40/1": "main::art_forty",
-            "A50/1": "main::art_fifty",
-        },
-        module_paths={"main": "main.py"},
-    )
-    # 5 artifacts with varying consumers
-    report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A10/1": {
-                "artifact_id": "A10/1",
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1", "3/1", "4/1", "5/1", "6/1", "7/1", "8/1"],
-                "consumer_count": 7,
-            },
-            "A20/1": {
-                "artifact_id": "A20/1",
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1", "3/1", "4/1", "5/1"],
-                "consumer_count": 4,
-            },
-            "A30/1": {
-                "artifact_id": "A30/1",
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1", "3/1"],
-                "consumer_count": 2,
-            },
-            "A40/1": {
-                "artifact_id": "A40/1",
-                "definer_module": "1/1",
-                "consumer_module_indices": ["2/1"],
-                "consumer_count": 1,
-            },
-            "A50/1": {
-                "artifact_id": "A50/1",
-                "definer_module": "1/1",
-                "consumer_module_indices": [],
-                "consumer_count": 0,
-            },
-        },
-    }
-    report_path = tmp_path / "report.json"
-    report_path.write_text(json.dumps(report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: catalog,
-    )
-    monkeypatch.setattr(mcp_runtime, "get_or_init_engine", lambda _root: None)
-
-    # 1. Invalid representation -> Fail-closed error
-    raw_invalid = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        representation="xml",
-    ))
-    res_invalid = json.loads(raw_invalid)
-    assert "error" in res_invalid
-    assert res_invalid["representation"] == "xml"
-    assert res_invalid["allowed_representations"] == ["auto", "indexed", "named"]
 
-    # 2. Legacy representation=None -> 100% legacy A12.3 behavior (no protocol metadata)
-    raw_legacy = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        representation=None,
-    ))
-    res_legacy = json.loads(raw_legacy)
-    assert "representation" not in res_legacy
-    assert "resolve_via" not in res_legacy
-    assert "artifacts" in res_legacy
-    assert "main::art_ten" in res_legacy["artifacts"]
-
-    # 3. Explicit representation="named" -> Protocol metadata attached
-    raw_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        representation="named",
-    ))
-    res_named = json.loads(raw_named)
-    assert res_named["representation"] == "named"
-    assert "resolve_via" not in res_named
-    assert "main::art_ten" in res_named["artifacts"]
 
-    # 4. Explicit representation="indexed" -> Protocol metadata attached
-    raw_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        representation="indexed",
-    ))
-    res_indexed = json.loads(raw_indexed)
-    assert res_indexed["representation"] == "indexed"
-    assert res_indexed["resolve_via"] == "lookup_index_entries"
-    assert "A10/1" in res_indexed["artifacts"]
-
-    # 5. Deterministic Precedence over resolve_indices
-    # representation="named" with resolve_indices=False -> resolved named
-    raw_prec_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        resolve_indices=False,
-        representation="named",
-    ))
-    res_prec_named = json.loads(raw_prec_named)
-    assert res_prec_named["representation"] == "named"
-    assert "main::art_ten" in res_prec_named["artifacts"]
 
-    # representation="indexed" with resolve_indices=True -> indexed
-    raw_prec_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        resolve_indices=True,
-        representation="indexed",
-    ))
-    res_prec_indexed = json.loads(raw_prec_indexed)
-    assert res_prec_indexed["representation"] == "indexed"
-    assert res_prec_indexed["resolve_via"] == "lookup_index_entries"
-    assert "A10/1" in res_prec_indexed["artifacts"]
 
-    # 6. S2 Canonical Selection Parity between explicit named and indexed when truncated
-    raw_named_cap2 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=2,
-        representation="named",
-    ))
-    raw_indexed_cap2 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=2,
-        representation="indexed",
-    ))
-    res_named_cap2 = json.loads(raw_named_cap2)
-    res_indexed_cap2 = json.loads(raw_indexed_cap2)
-    named_ids = [entry["artifact_id"] for entry in res_named_cap2["artifacts"].values()]
-    indexed_ids = [entry["artifact_id"] for entry in res_indexed_cap2["artifacts"].values()]
-    assert named_ids == indexed_ids == ["A10/1", "A20/1"]
-
-    # 7. Auto Below Threshold (SMALL payload saves < 512 B) -> Direct Named Result
-    raw_auto_small = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=1,
-        evidence_limit=1,
-        representation="auto",
-    ))
-    res_auto_small = json.loads(raw_auto_small)
-    assert res_auto_small["representation"] == "named"
-    assert res_auto_small["requested_representation"] == "auto"
-    assert "status" not in res_auto_small
-    assert "main::art_ten" in res_auto_small["artifacts"]
-    # Expand retains representation="auto" (E1)
-    assert "expand" in res_auto_small
-    assert res_auto_small["expand"]["retry_with_full_evidence"]["representation"] == "auto"
-    assert res_auto_small["expand"]["retry_fully_lossless"]["representation"] == "auto"
-
-    # 8. Auto Above Threshold (LARGE unclipped consumers save >= 512 B) -> Decision Response
-    # Create large report with many consumers to exceed 512 B threshold
-    (tmp_path / "large_main.py").write_text("# main\n", encoding="utf-8")
-    large_catalog_modules = {
-        f"{i}/1": f"deeply.nested.package.consumer_module_number_{i:03d}"
-        for i in range(1, 100)
-    }
-    large_catalog_modules["100/1"] = "large_main"
-    large_catalog = IndexCatalog(
-        modules=large_catalog_modules,
-        artifacts={"A999/1": "large_main::heavy_symbol"},
-        module_paths={"large_main": "large_main.py"},
-    )
-    large_report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A999/1": {
-                "artifact_id": "A999/1",
-                "definer_module": "100/1",
-                "consumer_module_indices": [f"{i}/1" for i in range(1, 80)],
-                "consumer_count": 79,
-            }
-        },
-    }
-    large_report_path = tmp_path / "large_report.json"
-    large_report_path.write_text(json.dumps(large_report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: large_catalog,
-    )
-
-    raw_auto_large = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="large_main.py",
-        report_path=str(large_report_path),
-        evidence_limit=80,
-        representation="auto",
-    ))
-    res_auto_large = json.loads(raw_auto_large)
-    assert res_auto_large["status"] == "representation_decision_required"
-    assert res_auto_large["requested_representation"] == "auto"
-    assert res_auto_large["total_artifact_count"] == 1
-    assert res_auto_large["artifact_count"] == 1
-    assert "sizes" in res_auto_large
-    assert res_auto_large["sizes"]["bytes_saved"] >= 512
-    assert "evidence" in res_auto_large
-    assert len(res_auto_large["evidence"]) == 1
-    assert res_auto_large["evidence"][0]["artifact_id"] == "A999/1"
-    assert res_auto_large["evidence"][0]["artifact"] == "large_main::heavy_symbol"
-    assert "options" in res_auto_large
-    assert "named" in res_auto_large["options"]
-    assert "indexed" in res_auto_large["options"]
-    assert res_auto_large["options"]["named"]["representation"] == "named"
-    assert res_auto_large["options"]["indexed"]["representation"] == "indexed"
-    assert "expand" not in res_auto_large
-
-    # 9. Executability of decision options and exact candidate sizes parity
-    named_retry_kwargs = dict(res_auto_large["options"]["named"])
-    indexed_retry_kwargs = dict(res_auto_large["options"]["indexed"])
-
-    raw_named_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), **named_retry_kwargs
-    ))
-    raw_indexed_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), **indexed_retry_kwargs
-    ))
-
-    assert len(raw_named_exec.encode("utf-8")) == res_auto_large["sizes"]["named_bytes"]
-    assert len(raw_indexed_exec.encode("utf-8")) == res_auto_large["sizes"]["indexed_bytes"]
-
-    # 10. Fields without artifacts skips negotiation
-    raw_fields_no_art = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="large_main.py",
-        report_path=str(large_report_path),
-        evidence_limit=50,
-        fields=["resolution", "total_artifact_count"],
-        representation="auto",
-    ))
-    res_fields_no_art = json.loads(raw_fields_no_art)
-    assert res_fields_no_art["representation"] == "named"
-    assert res_fields_no_art["requested_representation"] == "auto"
-    assert "status" not in res_fields_no_art
-    assert "artifacts" not in res_fields_no_art
-    assert res_fields_no_art["total_artifact_count"] == 1
-
-    # 11. Explicit Lossless Named and Indexed
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: catalog,
-    )
-    raw_lossless_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=None,
-        evidence_limit=None,
-        representation="named",
-    ))
-    res_lossless_named = json.loads(raw_lossless_named)
-    assert res_lossless_named["representation"] == "named"
-    assert res_lossless_named["artifact_count"] == 5
-    assert res_lossless_named["total_artifact_count"] == 5
-    assert res_lossless_named["truncated"] is False
-    assert len(res_lossless_named["artifacts"]["main::art_ten"]["consumer_modules"]) == 7
-
-    raw_lossless_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(report_path),
-        max_items=None,
-        evidence_limit=None,
-        representation="indexed",
-    ))
-    res_lossless_indexed = json.loads(raw_lossless_indexed)
-    assert res_lossless_indexed["representation"] == "indexed"
-    assert res_lossless_indexed["resolve_via"] == "lookup_index_entries"
-    assert res_lossless_indexed["artifact_count"] == 5
-    assert len(res_lossless_indexed["artifacts"]["A10/1"]["consumer_module_indices"]) == 7
-
-    # 12. S2 canonical ordering vs legacy symbol-string ordering when truncated
-    # Setup report where symbol-name order differs from artifact-id order:
-    # A10/1 -> "main::zeta_symbol"
-    # A20/1 -> "main::alpha_symbol"
-    ordering_catalog = IndexCatalog(
-        modules={"1/1": "main"},
-        artifacts={"A10/1": "main::zeta_symbol", "A20/1": "main::alpha_symbol"},
-        module_paths={"main": "main.py"},
-    )
-    ordering_report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A10/1": {"artifact_id": "A10/1", "definer_module": "1/1", "consumer_module_indices": [], "consumer_count": 0},
-            "A20/1": {"artifact_id": "A20/1", "definer_module": "1/1", "consumer_module_indices": [], "consumer_count": 0},
-        },
-    }
-    ordering_report_path = tmp_path / "ordering_report.json"
-    ordering_report_path.write_text(json.dumps(ordering_report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: ordering_catalog,
-    )
-
-    # Legacy: sorted by symbol string -> "main::alpha_symbol" (A20/1) comes first
-    raw_ord_legacy = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(ordering_report_path),
-        max_items=1,
-        representation=None,
-    ))
-    res_ord_legacy = json.loads(raw_ord_legacy)
-    assert list(res_ord_legacy["artifacts"].keys()) == ["main::alpha_symbol"]
-
-    # Explicit Named: sorted canonically by artifact ID -> "A10/1" ("main::zeta_symbol") comes first
-    raw_ord_explicit_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(ordering_report_path),
-        max_items=1,
-        representation="named",
-    ))
-    res_ord_explicit_named = json.loads(raw_ord_explicit_named)
-    assert list(res_ord_explicit_named["artifacts"].keys()) == ["main::zeta_symbol"]
-
-    # Explicit Indexed: sorted canonically by artifact ID -> "A10/1" comes first
-    raw_ord_explicit_indexed = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(ordering_report_path),
-        max_items=1,
-        representation="indexed",
-    ))
-    res_ord_explicit_indexed = json.loads(raw_ord_explicit_indexed)
-    assert list(res_ord_explicit_indexed["artifacts"].keys()) == ["A10/1"]
-
-    # 13. Decision evidence bounding: when max_items=1, evidence must have len=1 and be in selected scope
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: large_catalog,
-    )
-    raw_auto_large_cap1 = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="large_main.py",
-        report_path=str(large_report_path),
-        max_items=1,
-        evidence_limit=80,
-        representation="auto",
-    ))
-    res_auto_large_cap1 = json.loads(raw_auto_large_cap1)
-    assert res_auto_large_cap1["status"] == "representation_decision_required"
-    assert res_auto_large_cap1["artifact_count"] == 1
-    assert len(res_auto_large_cap1["evidence"]) == 1
-    assert res_auto_large_cap1["evidence"][0]["artifact_id"] == "A999/1"
-
-    # 14. Auto above threshold on multi-artifact order-mismatch fixture (CHECK 1)
-    (tmp_path / "multi_mismatch.py").write_text("# multi\n", encoding="utf-8")
-    multi_modules = {
-        f"{i}/1": f"deeply.nested.package.consumer_module_number_{i:03d}"
-        for i in range(1, 100)
-    }
-    multi_modules["100/1"] = "multi_mismatch"
-    multi_catalog = IndexCatalog(
-        modules=multi_modules,
-        artifacts={
-            "A10/1": "multi_mismatch::zeta_symbol",
-            "A20/1": "multi_mismatch::beta_symbol",
-            "A30/1": "multi_mismatch::alpha_symbol",
-        },
-        module_paths={"multi_mismatch": "multi_mismatch.py"},
-    )
-    multi_report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A10/1": {
-                "artifact_id": "A10/1",
-                "definer_module": "100/1",
-                "consumer_module_indices": [f"{i}/1" for i in range(1, 40)],
-                "consumer_count": 39,
-            },
-            "A20/1": {
-                "artifact_id": "A20/1",
-                "definer_module": "100/1",
-                "consumer_module_indices": [f"{i}/1" for i in range(40, 80)],
-                "consumer_count": 40,
-            },
-            "A30/1": {
-                "artifact_id": "A30/1",
-                "definer_module": "100/1",
-                "consumer_module_indices": [],
-                "consumer_count": 0,
-            },
-        },
-    }
-    multi_report_path = tmp_path / "multi_report.json"
-    multi_report_path.write_text(json.dumps(multi_report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: multi_catalog,
-    )
-
-    raw_auto_mismatch = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=40,
-        representation="auto",
-    ))
-    res_auto_mismatch = json.loads(raw_auto_mismatch)
-    assert res_auto_mismatch["status"] == "representation_decision_required"
-    assert res_auto_mismatch["total_artifact_count"] == 3
-    assert res_auto_mismatch["artifact_count"] == 2
-    assert res_auto_mismatch["sizes"]["bytes_saved"] >= 512
-
-    # Options execution verification
-    named_opt_exec = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path), **res_auto_mismatch["options"]["named"]
-        ))
-    )
-    indexed_opt_exec = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path), **res_auto_mismatch["options"]["indexed"]
-        ))
-    )
-    assert list(named_opt_exec["artifacts"].keys()) == [
-        "multi_mismatch::zeta_symbol",
-        "multi_mismatch::beta_symbol",
-    ]
-    assert list(indexed_opt_exec["artifacts"].keys()) == ["A10/1", "A20/1"]
-    assert (
-        [e["artifact_id"] for e in named_opt_exec["artifacts"].values()]
-        == [e["artifact_id"] for e in indexed_opt_exec["artifacts"].values()]
-        == ["A10/1", "A20/1"]
-    )
-
-    # 15. Execute E1 auto expansion with stateless renegotiation (CHECK 2)
-    raw_auto_capped_evidence = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=0,
-        representation="auto",
-    ))
-    res_auto_capped = json.loads(raw_auto_capped_evidence)
-    assert res_auto_capped["representation"] == "named"
-    assert res_auto_capped["requested_representation"] == "auto"
-    assert "expand" in res_auto_capped
-    assert (
-        res_auto_capped["expand"]["retry_with_full_evidence"]["representation"]
-        == "auto"
-    )
-
-    # Executing retry_with_full_evidence renegotiates into decision response
-    raw_retry_full = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        **res_auto_capped["expand"]["retry_with_full_evidence"],
-    ))
-    res_retry_full = json.loads(raw_retry_full)
-    assert res_retry_full["status"] == "representation_decision_required"
-    assert res_retry_full["sizes"]["bytes_saved"] >= 512
-
-    # Executing retry_fully_lossless under auto
-    raw_retry_lossless = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        **res_auto_capped["expand"]["retry_fully_lossless"],
-    ))
-    res_retry_lossless = json.loads(raw_retry_lossless)
-    assert res_retry_lossless["status"] == "representation_decision_required"
-    assert res_retry_lossless["total_artifact_count"] == 3
-
-    # 16. Explicit expand preserves representation (CHECK 3)
-    raw_named_capped = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=1,
-        representation="named",
-    ))
-    res_named_capped = json.loads(raw_named_capped)
-    assert (
-        res_named_capped["expand"]["retry_with_full_evidence"]["representation"]
-        == "named"
-    )
-    assert (
-        res_named_capped["expand"]["retry_fully_lossless"]["representation"]
-        == "named"
-    )
-    named_expanded = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path),
-            **res_named_capped["expand"]["retry_with_full_evidence"],
-        ))
-    )
-    assert named_expanded["representation"] == "named"
-    assert len(named_expanded["artifacts"]["multi_mismatch::zeta_symbol"]["consumer_modules"]) == 39
-
-    raw_indexed_capped = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=1,
-        representation="indexed",
-    ))
-    res_indexed_capped = json.loads(raw_indexed_capped)
-    assert (
-        res_indexed_capped["expand"]["retry_with_full_evidence"]["representation"]
-        == "indexed"
-    )
-    assert (
-        res_indexed_capped["expand"]["retry_fully_lossless"]["representation"]
-        == "indexed"
-    )
-    indexed_expanded = json.loads(
-        asyncio.run(mcp_server.extract_indexed_report_context.fn(
-            repo_path=str(tmp_path),
-            **res_indexed_capped["expand"]["retry_with_full_evidence"],
-        ))
-    )
-    assert indexed_expanded["representation"] == "indexed"
-    assert indexed_expanded["resolve_via"] == "lookup_index_entries"
-    assert len(indexed_expanded["artifacts"]["A10/1"]["consumer_module_indices"]) == 39
-
-    # 17. Fields with artifacts in auto mode (CHECK 4)
-    raw_auto_fields = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=40,
-        fields=["artifacts", "artifact_count"],
-        representation="auto",
-    ))
-    res_auto_fields = json.loads(raw_auto_fields)
-    assert res_auto_fields["status"] == "representation_decision_required"
-    assert res_auto_fields["options"]["named"]["fields"] == ["artifacts", "artifact_count"]
-    assert res_auto_fields["options"]["indexed"]["fields"] == ["artifacts", "artifact_count"]
-    named_f_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), **res_auto_fields["options"]["named"]
-    ))
-    indexed_f_exec = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path), **res_auto_fields["options"]["indexed"]
-    ))
-    assert len(named_f_exec.encode("utf-8")) == res_auto_fields["sizes"]["named_bytes"]
-    assert len(indexed_f_exec.encode("utf-8")) == res_auto_fields["sizes"]["indexed_bytes"]
-    named_f_obj = json.loads(named_f_exec)
-    assert set(named_f_obj.keys()) == {"artifacts", "artifact_count", "representation"}
-
-    # 18. Scope mismatch failsafe (CHECK 5)
-    import contextor.core.report_query as rq
-    orig_rewrite = rq.rewrite_selected_indices
-
-    call_count = 0
-
-    def _mismatch_rewrite(blocks, cat, resolve_names=True):
-        nonlocal call_count
-        rewritten, diag = orig_rewrite(blocks, cat, resolve_names=resolve_names)
-        if not resolve_names:
-            call_count += 1
-            # Mutate candidate generation (call 2) to force candidate mismatch
-            if call_count == 2:
-                rewritten = {k: v for k, v in list(rewritten.items())[:1]}
-        return rewritten, diag
-
-    monkeypatch.setattr(rq, "rewrite_selected_indices", _mismatch_rewrite)
-    raw_mismatch_fallback = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="multi_mismatch.py",
-        report_path=str(multi_report_path),
-        max_items=2,
-        evidence_limit=40,
-        representation="auto",
-    ))
-    res_mismatch_fallback = json.loads(raw_mismatch_fallback)
-    assert "status" not in res_mismatch_fallback
-    assert res_mismatch_fallback["representation"] == "named"
-    assert res_mismatch_fallback["requested_representation"] == "auto"
-    assert res_mismatch_fallback["artifact_count"] == 2
-    monkeypatch.setattr(rq, "rewrite_selected_indices", orig_rewrite)
-
-    # 19. Diagnostics preservation across query resolution (CHECK 6)
-    diag_catalog = IndexCatalog(
-        modules={"1/1": "main", "2/1": "pkg.c1"},
-        artifacts={"A1/1": "main::art1", "A2/1": "main::art2", "A3/1": "main::art3"},
-        module_paths={"main": "main.py"},
-    )
-    # Report where A3/1 has unknown module '99/1' in consumer_module_indices
-    diag_report = {
-        "_format_version": "3",
-        "artifacts": {
-            "A1/1": {"artifact_id": "A1/1", "definer_module": "1/1", "consumer_module_indices": ["2/1"], "consumer_count": 1},
-            "A2/1": {"artifact_id": "A2/1", "definer_module": "1/1", "consumer_module_indices": [], "consumer_count": 0},
-            "A3/1": {"artifact_id": "A3/1", "definer_module": "1/1", "consumer_module_indices": ["99/1"], "consumer_count": 1},
-        }
-    }
-    diag_report_path = tmp_path / "diag_report.json"
-    diag_report_path.write_text(json.dumps(diag_report), encoding="utf-8")
-    monkeypatch.setattr(
-        "contextor.core.report_query.catalog_from_registry",
-        lambda *_args, **_kwargs: diag_catalog,
-    )
-    # Bounded query (max_items=1 selects only A1/1; A3/1 is outside bounded scope)
-    raw_diag_named = asyncio.run(mcp_server.extract_indexed_report_context.fn(
-        repo_path=str(tmp_path),
-        query="main.py",
-        report_path=str(diag_report_path),
-        max_items=1,
-        representation="named",
-    ))
-    res_diag_named = json.loads(raw_diag_named)
-    assert res_diag_named["artifact_count"] == 1
-    assert len(res_diag_named["diagnostics"]["dropped_references"]) == 1
-    assert res_diag_named["diagnostics"]["dropped_references"][0]["artifact_id"] == "A3/1"
 
 
 
diff --git a/tests/test_pipeline.py b/tests/test_pipeline.py
index d348b9b..8acc8ed 100644
--- a/tests/test_pipeline.py
+++ b/tests/test_pipeline.py
@@ -140,6 +140,18 @@ def test_first_global_run_writes_canonical_and_timestamped_snapshot(
     assert len(snapshots) == 1
     assert (snapshots[0] / f"{repo_name}_summary.json").is_file()
     assert (snapshots[0] / f"{repo_name}_summary.md").is_file()
+    current_compact = json.loads((output / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
+    snapshot_compact = json.loads((snapshots[0] / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
+    assert current_compact == snapshot_compact
+    assert current_compact["_format_version"] == "4"
+    assert current_compact["report_identity"]["report_id"]
+    assert current_compact["report_digest"]
+    current_compact = json.loads((output / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
+    snapshot_compact = json.loads((snapshots[0] / f"{repo_name}_artifacts_compact.json").read_text(encoding="utf-8"))
+    assert current_compact == snapshot_compact
+    assert current_compact["_format_version"] == "4"
+    assert current_compact["report_identity"]["report_id"]
+    assert current_compact["report_digest"]
 
 
 def test_per_analysis_excludes_merge_with_gui_state_without_persisting(
@@ -302,9 +314,11 @@ def test_artifact_pipeline_builds_all_views_from_one_full_report(monkeypatch):
 
     class Transaction:
         def __enter__(self):
+            calls["in_registry_transaction"] = True
             return self
 
         def __exit__(self, *_args):
+            calls["in_registry_transaction"] = False
             return False
 
     class FakeArtifactRegistry:
@@ -353,6 +367,14 @@ def test_artifact_pipeline_builds_all_views_from_one_full_report(monkeypatch):
             "same_index": index_dict is index,
         },
     )
+    def fake_bind(report, registry, modules):
+        assert calls["in_registry_transaction"] is True
+        assert isinstance(registry, FakeArtifactRegistry)
+        assert set(modules) == {"pkg.one"}
+        calls["bound"] = True
+        return report
+
+    monkeypatch.setattr(artifact_pipeline, "bind_compact_artifact_report", fake_bind)
 
     def fake_analytics(**kwargs):
         calls["analytics"] = kwargs
@@ -383,6 +405,7 @@ def test_artifact_pipeline_builds_all_views_from_one_full_report(monkeypatch):
     assert full_report["report_header"]["data_source"] == "artifacts"
     assert calls["sync"] == ({"pkg.one"}, {"pkg.one::run"})
     assert calls["garbage_collected"] is True
+    assert calls["bound"] is True
     assert calls["analytics"]["artifact_data"] is full_report
     assert calls["analytics"]["index_dict"] is index
 
diff --git a/tests/test_repository_identity_initialization.py b/tests/test_repository_identity_initialization.py
index 346eae2..74f78e0 100644
--- a/tests/test_repository_identity_initialization.py
+++ b/tests/test_repository_identity_initialization.py
@@ -79,3 +79,11 @@ def test_successful_layer_analysis_keeps_root_identity_and_populates_dictionarie
         (registry_dir / "module_registry.json").read_text(encoding="utf-8")
     )
     assert "core.alpha" in modules["path_to_id"]
+    output = isolated_dirs / "output"
+    current = json.loads((output / f"{sample_repo.name}_core_artifacts_compact.json").read_text(encoding="utf-8"))
+    snapshots = list(output.glob(f"{sample_repo.name}_*/{sample_repo.name}_core_artifacts_compact.json"))
+    assert len(snapshots) == 1
+    snapshot = json.loads(snapshots[0].read_text(encoding="utf-8"))
+    assert current == snapshot
+    assert current["_format_version"] == "4"
+    assert current["report_identity"]["report_id"]
diff --git a/contextor/core/report_identity.py b/contextor/core/report_identity.py
new file mode 100644
index 0000000..1c6345a
--- /dev/null
+++ b/contextor/core/report_identity.py
@@ -0,0 +1,374 @@
+"""Repository-bound historical identity for compact artifact reports."""
+
+from __future__ import annotations
+
+import hashlib
+import hmac
+import json
+import math
+import re
+import uuid
+from collections.abc import Mapping
+from pathlib import Path
+
+from contextor.core.paths import atomic_write
+from contextor.core.repository_identity import require_repository_identity, registry_meta_path
+from contextor.core.report_query import (
+    ARTIFACT_ID_RE,
+    MODULE_ID_RE,
+    IndexCatalog,
+    registry_maps_from_state,
+)
+
+
+INDEX_SCHEMA = "contextor-report-index/v1"
+REPORT_FORMAT = "4"
+DIGEST_RE = re.compile(r"[0-9a-f]{64}")
+REPORT_ID_RE = re.compile(r"[0-9a-f]{32}")
+
+
+class ReportIdentityError(ValueError):
+    def __init__(self, reason: str):
+        super().__init__(reason)
+        self.reason = reason
+
+
+def _validate_json_tree(value: object) -> None:
+    if isinstance(value, dict):
+        for key, item in value.items():
+            if not isinstance(key, str):
+                raise ReportIdentityError("non_string_json_key")
+            _validate_json_tree(item)
+        return
+    if isinstance(value, (list, tuple)):
+        for item in value:
+            _validate_json_tree(item)
+        return
+    if value is None or isinstance(value, (str, bool, int)):
+        return
+    if isinstance(value, float):
+        if not math.isfinite(value):
+            raise ReportIdentityError("non_finite_json_number")
+        return
+    raise ReportIdentityError("unsupported_json_value")
+
+
+def _canonical_bytes(value: dict) -> bytes:
+    _validate_json_tree(value)
+    return json.dumps(
+        value, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False
+    ).encode("utf-8")
+
+
+def _digest(payload: bytes) -> str:
+    return hashlib.sha256(payload).hexdigest()
+
+
+def _report_digest(report: Mapping) -> str:
+    unsigned_report = {key: value for key, value in report.items() if key != "report_digest"}
+    return _digest(_canonical_bytes(unsigned_report))
+
+
+def _verify_report_digest(report: Mapping) -> None:
+    expected = report.get("report_digest")
+    if not isinstance(expected, str) or DIGEST_RE.fullmatch(expected) is None:
+        raise ReportIdentityError("invalid_report_digest")
+    try:
+        actual = _report_digest(report)
+    except ReportIdentityError:
+        raise
+    except (TypeError, ValueError, UnicodeError, RecursionError) as exc:
+        raise ReportIdentityError("invalid_report_payload") from exc
+    if not hmac.compare_digest(expected, actual):
+        raise ReportIdentityError("report_digest_mismatch")
+
+
+def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
+    result = {}
+    for key, value in pairs:
+        if key in result:
+            raise ReportIdentityError("duplicate_json_key")
+        result[key] = value
+    return result
+
+
+def _reject_json_constant(value: str) -> None:
+    raise ReportIdentityError("non_finite_json_number")
+
+
+def _strict_json_loads(serialized: bytes) -> dict:
+    try:
+        payload = json.loads(
+            serialized.decode("utf-8"),
+            object_pairs_hook=_reject_duplicate_keys,
+            parse_constant=_reject_json_constant,
+        )
+        _validate_json_tree(payload)
+    except ReportIdentityError:
+        raise
+    except (ValueError, TypeError, UnicodeError, RecursionError) as exc:
+        raise ReportIdentityError("invalid_json_payload") from exc
+    if not isinstance(payload, dict):
+        raise ReportIdentityError("invalid_report_payload")
+    return payload
+
+
+def _validate_identity_map(value: object, pattern: re.Pattern) -> dict[str, str]:
+    if not isinstance(value, dict):
+        raise ReportIdentityError("invalid_index_mapping")
+    result = {}
+    for key, name in value.items():
+        if (
+            not isinstance(key, str)
+            or pattern.fullmatch(key) is None
+            or not isinstance(name, str)
+            or not name.strip()
+        ):
+            raise ReportIdentityError("invalid_index_mapping")
+        result[key] = name
+    if len(set(result.values())) != len(result):
+        raise ReportIdentityError("ambiguous_index_mapping")
+    return result
+
+
+def _capture_module_paths(root: Path, modules: Mapping, module_names: set[str]) -> dict[str, str]:
+    result = {}
+    for name in module_names:
+        module = modules.get(name)
+        raw_path = getattr(module, "path", None)
+        if not raw_path:
+            continue
+        path = Path(raw_path)
+        if path.is_absolute():
+            try:
+                path = path.relative_to(root)
+            except ValueError:
+                continue
+        if not path.parts or ".." in path.parts:
+            continue
+        result[name] = path.as_posix()
+    return result
+
+
+def _index_path(registry_dir: Path, digest: str) -> Path:
+    if not isinstance(digest, str) or DIGEST_RE.fullmatch(digest) is None:
+        raise ReportIdentityError("invalid_index_digest")
+    return registry_dir / "report_indexes" / f"{digest}.json"
+
+
+def _require_reference(value: object, mapping: Mapping[str, str], reason: str) -> str:
+    if not isinstance(value, str) or value not in mapping:
+        raise ReportIdentityError(reason)
+    return value
+
+
+def _require_object(value: object) -> dict:
+    if not isinstance(value, dict):
+        raise ReportIdentityError("invalid_report_payload")
+    return value
+
+
+def _require_array(value: object) -> list:
+    if not isinstance(value, list):
+        raise ReportIdentityError("invalid_report_payload")
+    return value
+
+
+def _validate_module_references(values: object, modules: Mapping[str, str]) -> None:
+    for value in _require_array(values):
+        _require_reference(value, modules, "unknown_report_module_id")
+
+
+def _validate_artifact_references(values: object, artifacts: Mapping[str, str]) -> None:
+    for value in _require_array(values):
+        _require_reference(value, artifacts, "unknown_report_artifact_id")
+
+
+def _validate_usage_reference(value: object, modules: Mapping[str, str]) -> None:
+    if value is None:
+        return
+    if not isinstance(value, str):
+        raise ReportIdentityError("invalid_usage_module_reference")
+    if MODULE_ID_RE.fullmatch(value):
+        _require_reference(value, modules, "unknown_usage_module_id")
+
+
+def _is_usage_detail(category: str) -> bool:
+    return category.endswith("_detail") or category == "ambiguous_calls_module_indices"
+
+
+def _validate_usage_references(usage: object, modules: Mapping[str, str]) -> None:
+    for category, values in _require_object(usage).items():
+        if not isinstance(category, str):
+            raise ReportIdentityError("invalid_usage_category")
+        for item in _require_array(values):
+            if _is_usage_detail(category) and isinstance(item, dict):
+                if "module" in item:
+                    _validate_usage_reference(item["module"], modules)
+            else:
+                _validate_usage_reference(item, modules)
+
+
+def validate_compact_report_references(report: Mapping, catalog: IndexCatalog) -> None:
+    blocks = _require_object(report.get("artifacts"))
+    for artifact_id, raw_block in blocks.items():
+        artifact_id = _require_reference(
+            artifact_id, catalog.artifacts, "unknown_report_artifact_id"
+        )
+        block = _require_object(raw_block)
+        if block.get("artifact_id") != artifact_id:
+            raise ReportIdentityError("artifact_key_identity_mismatch")
+        definer_id = _require_reference(
+            block.get("definer_module"), catalog.modules, "unknown_report_definer_id"
+        )
+        artifact_name = catalog.artifacts[artifact_id]
+        owner_name, separator, local_name = artifact_name.partition("::")
+        if not separator or not local_name or owner_name != catalog.modules[definer_id]:
+            raise ReportIdentityError("artifact_definer_identity_mismatch")
+        _validate_module_references(block.get("consumer_module_indices"), catalog.modules)
+        if "usage" in block:
+            _validate_usage_references(block["usage"], catalog.modules)
+    _validate_artifact_references(report.get("shared_artifact_keys"), catalog.artifacts)
+    for raw_cluster in _require_array(report.get("shared_usage_clusters")):
+        cluster = _require_object(raw_cluster)
+        _validate_module_references(cluster.get("modules"), catalog.modules)
+        _validate_artifact_references(cluster.get("shared_artifact_keys"), catalog.artifacts)
+    for raw_candidate in _require_array(report.get("core_extraction_candidates")):
+        candidate = _require_object(raw_candidate)
+        _validate_module_references(candidate.get("consumer_modules"), catalog.modules)
+        _validate_module_references(candidate.get("likely_core_modules"), catalog.modules)
+        _validate_artifact_references(candidate.get("top_shared_artifact_keys"), catalog.artifacts)
+
+
+def bind_compact_artifact_report(report: dict, registry, modules: Mapping) -> dict:
+    if registry._transaction_mode != "write":
+        raise RuntimeError("Report binding requires an active registry write transaction.")
+    if str(report.get("_format_version")) != "3":
+        raise ReportIdentityError("unsupported_source_report_format")
+    if not isinstance(report.get("artifacts"), dict):
+        raise ReportIdentityError("invalid_report_payload")
+    root = Path(registry.repo_path)
+    _, module_map, _, artifact_map = registry_maps_from_state(registry._state)
+    module_map = _validate_identity_map(module_map, MODULE_ID_RE)
+    artifact_map = _validate_identity_map(artifact_map, ARTIFACT_ID_RE)
+    index_payload = {
+        "schema": INDEX_SCHEMA,
+        "repo_id": registry.repo_id,
+        "root_path": str(root),
+        "modules": module_map,
+        "artifacts": artifact_map,
+        "module_paths": _capture_module_paths(root, modules, set(module_map.values())),
+    }
+    catalog = IndexCatalog(
+        modules=module_map,
+        artifacts=artifact_map,
+        module_paths=index_payload["module_paths"],
+        historical=True,
+    )
+    validate_compact_report_references(report, catalog)
+    _validate_json_tree(report)
+    serialized = _canonical_bytes(index_payload)
+    digest = _digest(serialized)
+    target = _index_path(registry.registry_dir, digest)
+    try:
+        existing = target.read_bytes()
+    except FileNotFoundError:
+        atomic_write(target, serialized)
+    else:
+        if existing != serialized:
+            raise ReportIdentityError("historical_index_corrupt")
+    bound_report = {
+        **report,
+        "_format_version": REPORT_FORMAT,
+        "_format_note": (
+            "Indexed compact artifact report with an immutable "
+            "repository-scoped historical index binding."
+        ),
+        "report_identity": {
+            "report_id": uuid.uuid4().hex,
+            "report_type": "compact_artifacts",
+            "repo_id": registry.repo_id,
+            "root_path": str(root),
+            "index_digest": digest,
+        },
+    }
+    bound_report["report_digest"] = _report_digest(bound_report)
+    return bound_report
+
+
+def load_report_catalog(report: Mapping, repo_path: str | Path) -> IndexCatalog:
+    if not isinstance(report, Mapping):
+        raise ReportIdentityError("invalid_report_payload")
+    if str(report.get("_format_version")) != REPORT_FORMAT:
+        raise ReportIdentityError("unbound_or_unsupported_report")
+    _verify_report_digest(report)
+    if not isinstance(report.get("artifacts"), dict):
+        raise ReportIdentityError("invalid_report_payload")
+    binding = report.get("report_identity")
+    if not isinstance(binding, dict):
+        raise ReportIdentityError("missing_report_identity")
+    report_id = binding.get("report_id")
+    if (
+        not isinstance(report_id, str)
+        or REPORT_ID_RE.fullmatch(report_id) is None
+        or binding.get("report_type") != "compact_artifacts"
+    ):
+        raise ReportIdentityError("invalid_report_identity")
+    root = Path(repo_path).expanduser().resolve()
+    identity = require_repository_identity(root)
+    if (
+        binding.get("repo_id") != identity.repo_id
+        or not isinstance(binding.get("root_path"), str)
+        or Path(binding["root_path"]) != root
+    ):
+        raise ReportIdentityError("report_repository_mismatch")
+    digest = binding.get("index_digest")
+    meta_path = registry_meta_path(root)
+    if meta_path is None:
+        raise ReportIdentityError("repository_identity_unavailable")
+    target = _index_path(meta_path.parent, digest)
+    try:
+        serialized = target.read_bytes()
+    except FileNotFoundError as exc:
+        raise ReportIdentityError("historical_index_unavailable") from exc
+    except OSError as exc:
+        raise ReportIdentityError("historical_index_unreadable") from exc
+    if _digest(serialized) != digest:
+        raise ReportIdentityError("historical_index_corrupt")
+    payload = _strict_json_loads(serialized)
+    if (
+        payload.get("schema") != INDEX_SCHEMA
+        or payload.get("repo_id") != identity.repo_id
+        or not isinstance(payload.get("root_path"), str)
+        or Path(payload["root_path"]) != root
+    ):
+        raise ReportIdentityError("historical_index_identity_mismatch")
+    modules = _validate_identity_map(payload.get("modules"), MODULE_ID_RE)
+    artifacts = _validate_identity_map(payload.get("artifacts"), ARTIFACT_ID_RE)
+    paths = payload.get("module_paths")
+    if not isinstance(paths, dict):
+        raise ReportIdentityError("invalid_historical_module_paths")
+    module_names = set(modules.values())
+    for name, path in paths.items():
+        if (
+            name not in module_names
+            or not isinstance(path, str)
+            or not path.strip()
+            or Path(path).is_absolute()
+            or ".." in Path(path).parts
+        ):
+            raise ReportIdentityError("invalid_historical_module_paths")
+    catalog = IndexCatalog(modules=modules, artifacts=artifacts, module_paths=paths, historical=True)
+    validate_compact_report_references(report, catalog)
+    return catalog
+
+
+def read_bound_report(report_path: str | Path, repo_path: str | Path) -> tuple[dict, IndexCatalog]:
+    try:
+        serialized = Path(report_path).read_bytes()
+    except FileNotFoundError as exc:
+        raise ReportIdentityError("report_unavailable") from exc
+    except OSError as exc:
+        raise ReportIdentityError("report_unreadable") from exc
+    report = _strict_json_loads(serialized)
+    return report, load_report_catalog(report, repo_path)
diff --git a/tests/test_report_identity.py b/tests/test_report_identity.py
new file mode 100644
index 0000000..927bcef
--- /dev/null
+++ b/tests/test_report_identity.py
@@ -0,0 +1,309 @@
+"""Historical compact report identity and strict JSON boundaries."""
+
+import copy
+import hashlib
+import json
+from pathlib import Path
+from types import SimpleNamespace
+
+import pytest
+
+from contextor.core.report_identity import (
+    ReportIdentityError,
+    _canonical_bytes,
+    _report_digest,
+    bind_compact_artifact_report,
+    load_report_catalog,
+    read_bound_report,
+)
+from contextor.core.reporting_engine.persistent_registry import PersistentIdentityRegistry
+from contextor.core.reporting_engine.formatting import save_json
+from contextor.core.reporting_layer.artifact_usage_report_compact import save_compact_artifact_report
+
+
+def bound_report(root: Path, symbol: str = "run"):
+    root.mkdir(parents=True, exist_ok=True)
+    source = root / "pkg.py"
+    source.write_text("def run(): pass\n", encoding="utf-8")
+    registry = PersistentIdentityRegistry(str(root))
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg"}, {f"pkg::{symbol}"})
+        module_id = registry.get_module_id("pkg")
+        artifact_id = registry.get_artifact_id(f"pkg::{symbol}")
+        raw = {
+            "_format_version": "3",
+            "runtime": {},
+            "module_count": 1,
+            "full_artifact_count": 1,
+            "artifact_count": 1,
+            "shared_artifact_count": 0,
+            "artifacts": {
+                artifact_id: {
+                    "artifact_id": artifact_id,
+                    "kind": "function",
+                    "definer_module": module_id,
+                    "consumer_module_indices": [module_id],
+                    "consumer_count": 1,
+                    "usage": {"direct_calls_module_indices": [module_id]},
+                }
+            },
+            "shared_artifact_keys": [],
+            "shared_usage_clusters": [],
+            "core_extraction_candidates": [],
+        }
+        report = bind_compact_artifact_report(
+            raw, registry, {"pkg": SimpleNamespace(path="pkg.py")}
+        )
+    path = root / "report.json"
+    path.write_bytes(_canonical_bytes(report))
+    return report, path, registry, module_id, artifact_id
+
+
+def test_cross_repository_and_historical_registry_mutation(tmp_path):
+    a, path_a, registry_a, module_id, artifact_id = bound_report(tmp_path / "a" / "same")
+    _, _, _, _, _ = bound_report(tmp_path / "b" / "same", "other")
+    with pytest.raises(ReportIdentityError, match="report_repository_mismatch"):
+        read_bound_report(path_a, tmp_path / "b" / "same")
+    with registry_a.transaction():
+        registry_a.sync_with_workspace(set(), set())
+        registry_a.run_garbage_collector()
+    loaded, catalog = read_bound_report(path_a, tmp_path / "a" / "same")
+    assert loaded == a
+    assert catalog.modules[module_id] == "pkg"
+    assert catalog.artifacts[artifact_id] == "pkg::run"
+
+
+def test_catalog_dedup_and_report_instance_identity(tmp_path):
+    first, _, registry, _, _ = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        second = bind_compact_artifact_report(
+            {**first, "_format_version": "3"},
+            registry,
+            {"pkg": SimpleNamespace(path="pkg.py")},
+        )
+    assert first["report_identity"]["index_digest"] == second["report_identity"]["index_digest"]
+    assert first["report_identity"]["report_id"] != second["report_identity"]["report_id"]
+    assert len(list((registry.registry_dir / "report_indexes").glob("*.json"))) == 1
+
+
+@pytest.mark.parametrize("change,reason", [
+    (lambda r: r["artifacts"].update({"A999/1": r["artifacts"].pop(next(iter(r["artifacts"])))}), "unknown_report_artifact_id"),
+    (lambda r: next(iter(r["artifacts"].values())).update(artifact_id="A999/1"), "artifact_key_identity_mismatch"),
+    (lambda r: next(iter(r["artifacts"].values())).update(definer_module="999/1"), "unknown_report_definer_id"),
+    (lambda r: next(iter(r["artifacts"].values()))["consumer_module_indices"].append("999/1"), "unknown_report_module_id"),
+    (lambda r: next(iter(r["artifacts"].values()))["usage"]["direct_calls_module_indices"].append("999/1"), "unknown_usage_module_id"),
+    (lambda r: r["shared_artifact_keys"].append("A999/1"), "unknown_report_artifact_id"),
+    (lambda r: r["shared_usage_clusters"].append({"modules": ["999/1"], "shared_artifact_keys": []}), "unknown_report_module_id"),
+    (lambda r: r["core_extraction_candidates"].append({"consumer_modules": [], "likely_core_modules": [], "top_shared_artifact_keys": ["A999/1"]}), "unknown_report_artifact_id"),
+])
+def test_semantic_admission_with_valid_digest(tmp_path, change, reason):
+    report, path, _, _, _ = bound_report(tmp_path / "repo")
+    bad = copy.deepcopy(report)
+    change(bad)
+    bad["report_digest"] = _report_digest(bad)
+    path.write_bytes(_canonical_bytes(bad))
+    with pytest.raises(ReportIdentityError, match=reason):
+        read_bound_report(path, tmp_path / "repo")
+
+
+def test_body_and_binding_mutation(tmp_path):
+    report, path, _, _, _ = bound_report(tmp_path / "repo")
+    bad = copy.deepcopy(report)
+    next(iter(bad["artifacts"].values()))["consumer_count"] = 2
+    path.write_bytes(_canonical_bytes(bad))
+    with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
+        read_bound_report(path, tmp_path / "repo")
+
+
+def test_same_repo_binding_substitution_and_index_digest_mutation(tmp_path):
+    first, path, registry, _, _ = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        different_body = copy.deepcopy(first)
+        different_body["_format_version"] = "3"
+        next(iter(different_body["artifacts"].values()))["consumer_count"] = 2
+        second = bind_compact_artifact_report(
+            different_body,
+            registry,
+            {"pkg": SimpleNamespace(path="pkg.py")},
+        )
+    for copied_digest in (False, True):
+        bad = copy.deepcopy(first)
+        bad["report_identity"] = second["report_identity"]
+        if copied_digest:
+            bad["report_digest"] = second["report_digest"]
+        path.write_bytes(_canonical_bytes(bad))
+        with pytest.raises(ReportIdentityError, match="report_digest_mismatch"):
+            read_bound_report(path, tmp_path / "repo")
+
+
+@pytest.mark.parametrize("mode,reason", [
+    ("missing", "historical_index_unavailable"),
+    ("modified", "historical_index_corrupt"),
+    ("wrong_digest", "report_digest_mismatch"),
+])
+def test_index_refusal_without_registry_fallback(tmp_path, mode, reason):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    index = registry.registry_dir / "report_indexes" / f'{report["report_identity"]["index_digest"]}.json'
+    if mode == "missing":
+        index.unlink()
+    elif mode == "modified":
+        index.write_bytes(index.read_bytes() + b" ")
+    else:
+        report["report_identity"]["index_digest"] = "0" * 64
+        path.write_bytes(_canonical_bytes(report))
+    with pytest.raises(ReportIdentityError, match=reason):
+        read_bound_report(path, tmp_path / "repo")
+
+
+def test_existing_wrong_definer_is_rejected_with_valid_digest(tmp_path):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        registry.sync_with_workspace({"pkg", "other"}, {"pkg::run"})
+        other_id = registry.get_module_id("other")
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["artifacts"] = copy.deepcopy(raw["artifacts"])
+        next(iter(raw["artifacts"].values()))["definer_module"] = other_id
+        with pytest.raises(ReportIdentityError, match="artifact_definer_identity_mismatch"):
+            bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
+
+
+@pytest.mark.parametrize("raw", [
+    b'{"x":1,"x":2}',
+    b'{"report_identity":{"x":1,"x":2}}',
+    b'{"artifacts":{"A1/1":{},"A1/1":{}}}',
+])
+def test_raw_duplicate_keys_fail_before_binding(tmp_path, raw):
+    path = tmp_path / "raw.json"
+    path.write_bytes(raw)
+    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
+        read_bound_report(path, tmp_path)
+
+
+@pytest.mark.parametrize("field", ["top", "identity", "artifacts", "block", "usage"])
+def test_duplicate_keys_at_real_report_nesting_levels(tmp_path, field):
+    report, path, _, module_id, artifact_id = bound_report(tmp_path / "repo")
+    if field == "usage":
+        report["artifacts"][artifact_id]["usage"] = {
+            "calls_detail": [{"module": module_id, "note": "evidence"}]
+        }
+        report["report_digest"] = _report_digest(report)
+    raw = _canonical_bytes(report)
+    if field == "top":
+        key = b'"artifact_count":1'
+    elif field == "identity":
+        key = b'"report_type":"compact_artifacts"'
+    elif field == "artifacts":
+        key = json.dumps(artifact_id).encode() + b':' + _canonical_bytes(report["artifacts"][artifact_id])
+    elif field == "block":
+        key = json.dumps("definer_module").encode() + b':' + json.dumps(module_id).encode()
+    else:
+        key = b'"note":"evidence"'
+    assert key in raw
+    path.write_bytes(raw.replace(key, key + b',' + key, 1))
+    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
+        read_bound_report(path, tmp_path / "repo")
+
+
+@pytest.mark.parametrize("key", [1, True, None])
+def test_producer_rejects_non_string_keys(tmp_path, key):
+    _, _, registry, _, _ = bound_report(tmp_path / "repo")
+    with registry.transaction():
+        with pytest.raises(ReportIdentityError, match="non_string_json_key"):
+            bind_compact_artifact_report({"_format_version": "3", "artifacts": {}, key: "a", "shared_artifact_keys": [], "shared_usage_clusters": [], "core_extraction_candidates": []}, registry, {})
+
+
+def test_producer_rejects_nested_and_mixed_json_keys(tmp_path):
+    report, _, registry, _, _ = bound_report(tmp_path / "repo")
+    for bad_value in ({"1": "a", 1: "b"}, {"nested": {1: "b"}}):
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["debug_info"] = bad_value
+        with registry.transaction():
+            with pytest.raises(ReportIdentityError, match="non_string_json_key"):
+                bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
+
+
+@pytest.mark.parametrize("number", [b'NaN', b'Infinity', b'-Infinity', b'1e999'])
+def test_non_finite_raw_json(tmp_path, number):
+    path = tmp_path / "raw.json"
+    path.write_bytes(b'{"number":' + number + b'}')
+    with pytest.raises(ReportIdentityError, match="non_finite_json_number"):
+        read_bound_report(path, tmp_path)
+
+
+def test_current_and_snapshot_writer_parity(tmp_path):
+    report, _, _, _, _ = bound_report(tmp_path / "repo")
+    current = tmp_path / "current.json"
+    snapshot = tmp_path / "snapshot.json"
+    save_compact_artifact_report(report, str(current))
+    save_json(report, str(snapshot))
+    a, _ = read_bound_report(current, tmp_path / "repo")
+    b, _ = read_bound_report(snapshot, tmp_path / "repo")
+    assert a == b == report
+    assert a["report_identity"]["report_id"] == b["report_identity"]["report_id"]
+    assert a["report_digest"] == b["report_digest"]
+
+
+def test_historical_catalog_duplicate_keys(tmp_path):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    digest = report["report_identity"]["index_digest"]
+    original = (registry.registry_dir / "report_indexes" / f"{digest}.json").read_bytes()
+    duplicate = original[:-1] + b',"schema":"contextor-report-index/v1"}'
+    new_digest = hashlib.sha256(duplicate).hexdigest()
+    (registry.registry_dir / "report_indexes" / f"{new_digest}.json").write_bytes(duplicate)
+    report["report_identity"]["index_digest"] = new_digest
+    report["report_digest"] = _report_digest(report)
+    path.write_bytes(_canonical_bytes(report))
+    with pytest.raises(ReportIdentityError, match="duplicate_json_key"):
+        read_bound_report(path, tmp_path / "repo")
+
+
+def test_historical_catalog_repository_identity_mismatch(tmp_path):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    digest = report["report_identity"]["index_digest"]
+    index_dir = registry.registry_dir / "report_indexes"
+    payload = json.loads((index_dir / f"{digest}.json").read_text(encoding="utf-8"))
+    payload["repo_id"] = "foreign-repository"
+    serialized = _canonical_bytes(payload)
+    replacement_digest = hashlib.sha256(serialized).hexdigest()
+    (index_dir / f"{replacement_digest}.json").write_bytes(serialized)
+    report["report_identity"]["index_digest"] = replacement_digest
+    report["report_digest"] = _report_digest(report)
+    path.write_bytes(_canonical_bytes(report))
+    with pytest.raises(ReportIdentityError, match="historical_index_identity_mismatch"):
+        read_bound_report(path, tmp_path / "repo")
+
+
+def test_historical_usage_preserves_non_reference_text(tmp_path):
+    from contextor.core.report_query import rewrite_selected_indices
+
+    report, path, _, module_id, artifact_id = bound_report(tmp_path / "repo")
+    block = report["artifacts"][artifact_id]
+    block["usage"] = {
+        "calls_detail": [{"module": module_id, "note": module_id}]
+    }
+    report["report_digest"] = _report_digest(report)
+    path.write_bytes(_canonical_bytes(report))
+    _, catalog = read_bound_report(path, tmp_path / "repo")
+    named, _ = rewrite_selected_indices(report["artifacts"], catalog)
+    detail = named["pkg::run"]["usage"]["calls_detail"][0]
+    assert detail["module"] == "pkg"
+    assert detail["note"] == module_id
+
+
+def test_valid_json_values_and_nonfinite_producer(tmp_path):
+    report, path, registry, _, _ = bound_report(tmp_path / "repo")
+    report["debug_info"] = {"unicode": "żółw", "escape": "a\\n\"b", "null": None,
+                            "array": (1, 2), "empty": {}, "float": 1.25}
+    report["report_digest"] = _report_digest(report)
+    path.write_bytes(_canonical_bytes(report))
+    loaded, _ = read_bound_report(path, tmp_path / "repo")
+    assert loaded["debug_info"]["array"] == [1, 2]
+    for value in (float("nan"), float("inf")):
+        raw = {k: v for k, v in report.items() if k not in {"report_identity", "report_digest"}}
+        raw["_format_version"] = "3"
+        raw["debug_info"] = {"number": value}
+        with registry.transaction():
+            with pytest.raises(ReportIdentityError, match="non_finite_json_number"):
+                bind_compact_artifact_report(raw, registry, {"pkg": SimpleNamespace(path="pkg.py")})
