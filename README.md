# CodeScope — Intelligent Codebase Dependency & Impact Analyzer

CodeScope analyses an uploaded Python project, builds its import-dependency graph and tells you
what a change to one file may affect. It runs entirely on your machine: Streamlit UI, plain Python
backend, SQLite storage. **Uploaded code is only parsed with `ast`; it is never executed.**

## 1. Project overview
A developer-oriented tool that extracts module dependencies, visualises them, detects circular
imports, estimates change impact, scores structural health, compares two versions and ranks
modules for testing.

## 2. Problem statement
In large projects it is hard to know which files depend on the one you are changing. Finding
those relationships by hand is slow and error-prone.

## 3. Proposed solution
Upload a ZIP of a Python project. CodeScope resolves every import to a project file, builds a
directed graph (`A imports B` ⇒ edge `A → B`) and runs graph algorithms on it.

## 4. Main features
- Safe ZIP upload (path traversal, symlink, size and zip-bomb protection)
- AST import extraction, including relative and package imports
- Interactive PyVis dependency graph with search, highlight and legend
- Change impact analysis (direct / indirect dependents, chains, impact %)
- Circular dependency detection with strongly connected components
- Transparent 0–100 project health score
- Version comparison (files, dependencies, new/resolved cycles)
- Risk-based testing recommendations (High / Medium / Low)
- Analysis history in SQLite

## 5. Technology stack
Python 3.11+, Streamlit, SQLite (`sqlite3`), `ast`, NetworkX, PyVis, Pandas, Plotly,
`pathlib`/`zipfile`, `hashlib` (SHA-256), Pytest.

## 6. Architecture
```
Streamlit UI (app.py)
      │ calls plain functions
      ▼
modules/  project_parser → dependency_extractor → graph_builder
          → impact_analyzer / cycle_detector / health_score
          → version_comparator / testing_recommender
visualization/dependency_graph.py   (PyVis HTML)
database/ db.py · models.py · schema.sql   (SQLite)
utils/    file_utils.py (safe extraction, hashing) · helpers.py
```
UI, business logic, visualisation and persistence are separate layers; no server process other
than Streamlit.

## 7. Folder structure
```
CodeScope/
├── app.py  config.py  requirements.txt  README.md  .gitignore
├── .streamlit/config.toml          light theme + upload limit
├── modules/        project_parser, dependency_extractor, graph_builder, impact_analyzer,
│                   cycle_detector, health_score, version_comparator, testing_recommender
├── database/       db.py, models.py, schema.sql
├── visualization/  dependency_graph.py
├── utils/          file_utils.py, helpers.py
├── tests/          conftest.py + test_parser, test_dependencies, test_graph, test_impact,
│                   test_cycles, test_health, test_comparison, test_database
└── sample_project/ app.py, database.py, authentication.py, payment.py, utils/
```

## 8. Database schema overview (`codescope.db`, created automatically)
| Table | Purpose |
|---|---|
| `projects` | one row per unique project (`project_hash` is UNIQUE) |
| `project_files` | path, SHA-256, size per file |
| `dependencies` | `source_file → target_file` with type `import`/`from`/`relative` |
| `analysis_history` | each analysis: dependency count, cycle count, health score |
| `impact_reports` | selected file, affected count, impact %, JSON report |

Foreign keys with `ON DELETE CASCADE`, CHECK constraints, indexes on lookup columns,
parameterised queries only, writes wrapped in transactions.

## 9. Algorithms used
- **Import resolution:** AST walk → dotted name → longest-prefix match against a module map
  built from file paths; relative imports resolved from the importing file's package.
  `from pkg import name` links to `pkg/name.py` when it is a module, otherwise to `pkg/__init__.py`.
- **Impact analysis:** BFS over the **reverse** graph (predecessors), O(V + E). BFS gives the
  shortest chain and the depth of each affected file.
- **Cycle detection:** strongly connected components (NetworkX, linear time) then Johnson's
  algorithm for elementary cycles inside each SCC, capped at 100 cycles.
- **Health score:** `100 − penalties` — cycles (max 30), coupling (25), hubs (20),
  longest import chain (15), isolated files (10). Rules are listed in `modules/health_score.py`
  and on the Project Health page. It is a structural heuristic, not a measure of software quality.
- **Testing priority:** `base(depth) + 5 × connections` (capped), High ≥ 70, Medium ≥ 45.
  Heuristic only; CodeScope does not run tests.
- **Version comparison:** set differences on project-relative paths and edges.

## 10. Installation
Windows (PowerShell or CMD), dependencies go into your current Python environment:
```
cd CodeScope
pip install -r requirements.txt
```
A virtual environment is not required.

## 11. Run the application
```
streamlit run app.py
```
The browser opens at http://localhost:8501.

## 12. Run the tests
```
pytest -v
```

## 13. Example usage
1. Zip the `sample_project` folder (right-click → Send to → Compressed folder).
2. Dashboard → upload the ZIP → **Analyze project**.
3. Explore *Project Explorer* and *Dependency Graph*.
4. *Impact Analysis* → select `database.py` → **Analyze Impact**: `app.py`, `authentication.py`
   and `payment.py` are affected (50 %).
5. Check *Circular Dependencies* (none in the sample), *Project Health* and
   *Testing Recommendations*.
6. For *Version Comparison*, edit `database.py` to `import payment`, zip it as a second version
   and compare: a new cycle is reported.

## 14. Known limitations
- Static analysis only: dynamic imports (`importlib`, `__import__`), runtime-generated modules,
  and `sys.path` changes are not resolved.
- Ambiguous names resolve to the project-root module first, then to a sibling module (script-style
  imports); if several candidates exist the first exact match wins.
- Only `.py` files are extracted and analysed; non-Python files are ignored.
- Directories named `env`, `venv`, `.venv`, `site-packages` etc. are always skipped.
- Cycle enumeration is capped at 100 cycles per analysis (reported as truncated).
- Health score and testing priorities are heuristics and do not guarantee finding all regressions.
- Imports inside functions or `try` blocks are counted as dependencies.

## 15. Future enhancements
Class/function-level dependencies, `pyproject`/requirements-aware external package analysis,
Git-diff-driven impact (auto-select changed files), exportable PDF/HTML reports, configurable
scoring weights, and optional test execution.
