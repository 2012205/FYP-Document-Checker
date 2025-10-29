# FYP SRS/SDS Analyzer — Improvement Log

A living changelog of iterative enhancements. Each cycle adds UX, accuracy, or reliability.

## Cycle 1 — ToC/Jump, Validation, Completeness (2025-09-08)
- ToC: hierarchical, searchable; smooth scroll to sections; scroll-spy highlights active section.
- Anchors: switched to stable offset-based IDs (e.g., `sec-12345`) to avoid duplicates and ensure reliable jumps.
- Jump button: validates positions, clamps to sentence boundaries, falls back to section start; ensures non-zero highlights.
- Issues: normalized positions/ends; attach section title and context snippet; dedupe near-duplicates.
- Completeness: fill uncovered spans as "Unassigned Content" sections; added coverage pill (% text covered).
- Raw text expander: view the entire extracted text for quick verification.
- Parser normalization: removed control chars; normalized whitespace/line endings; PDF/DOCX output normalized.

## Upcoming — Cycle 2
## Cycle 2 — Parser + Classifier Loader (2025-09-08)
- Parser normalization: added hyphenation repair across line breaks.
- Heading detection: added roman numeral and Appendix A.n patterns.
- PDF fallback: enabled optional pdfplumber path for tables/multicolumn.
- Classifier: hardened loader to reset classifier head to expected label count before loading the PEFT adapter, avoiding size mismatch failures.

## Upcoming — Cycle 3
- PDF fidelity: block reflow for multi-column (via PyMuPDF blocks) and table stitching improvements.
- Headings: extend patterns for SDS deep subheads and edge-case numbering.
- Performance: cache parsed text by file hash; consider virtualized rendering for very large docs.

## Cycle 3 — Parser Fixes + UI Find/Toggle (2025-09-08)
- Fixed indentation/syntax errors in `src/document_processor.py` introduced during block reflow patch; `_normalize_text` and `find_section_boundaries` now compile clean.
- Implemented PyMuPDF block reflow with simple column grouping; added paren/all-caps/Appendix heading patterns.
- UI: Added "Find in document" (find next/prev) that jumps and highlights in the viewer.
- UI: Added a toggle to hide synthetic "Unassigned Content" filler sections while keeping full coverage logic in place.

## Cycle 4 — SRS/SDS View Filters + Section Collapsing (2025-09-08)
- Section-level doc-type inference: added lightweight heuristics to label each section as SRS or SDS; surfaced as a pill next to the heading.
- View filters: quick toggle to view All, SRS-only, or SDS-only sections; issue lists are filtered to match the current view.
- Issue-only mode: option to display only sections that have at least one suggestion to speed up triage.
- Collapsible long sections: auto-collapse sections over ~250 words with an expander; preserves highlighting.

## Notes
- If you hit any doc that still shows gaps or bad anchors, drop it into `data/raw` and note the filename here for targeted fixes in the next cycle.

## Cycle 5 — Review Controls and Precision (2025-09-08)
- Sorting: choose by position, severity, or category; suggestion lists reflect filters and sorting consistently.

## Cycle 6 — Performance Insight and Exports (2025-09-08)
- Analyzer timings: per-stage timings (parse, detect doc type, grammar, MVP, deep audit, format, quality, total) captured to help tune speed.
- Filtered exports: JSON and CSV exports that reflect current filters (view, severity, ignore categories) for focused sharing.
- ToC indicators: per-section issue counts computed (reserved for color dots in ToC; groundwork added).
- Doc-type override: selector to force SRS or SDS when auto-detection is ambiguous.
- Filters panel: view All/SRS-only/SDS-only; toggle sections-with-issues-only; collapse long sections toggle.
- Severity threshold: filter to show only Medium/High or High issues as needed.
- Ignore categories: multiselect to hide entire categories (e.g., tone or passive voice) to focus reviews.
- Sorting: choose by position, severity, or category; suggestion lists reflect filters and sorting consistently.

## Cycle 7 — Tabs/Keys/Noise Fixes (2025-09-08)
- Fixed indentation/scoping in the tabs/right-panel block in `streamlit.shadow.py` so tabs render reliably without syntax errors.
- Namespaced widget keys for Jump/Ignore buttons per tab to avoid collisions and intermittent non-click issues.
- Reduced Grammar tab noise by limiting to core errors (spelling, punctuation, agreement); moved tone/clarity/consistency/readability/passive/ambiguous to Analysis/Format.
- Switched all `st.experimental_rerun` calls to `st.rerun()` to align with current API.
- Verified ToC issue dots and per-section badges still render after refactor.
