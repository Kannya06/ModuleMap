"""CodeScope - Streamlit front end. All analysis lives in modules/; this file only wires UI."""
import logging
import tempfile
from contextlib import closing
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

from database import models
from database.db import DatabaseError, get_connection, init_db, transaction
from modules.cycle_detector import detect_cycles
from modules.dependency_extractor import extract_dependencies
from modules.graph_builder import build_graph, isolated_modules, most_connected
from modules.health_score import METHOD_NOTE, calculate_health
from modules.impact_analyzer import analyze_impact
from modules.project_parser import extract_project
from modules.testing_recommender import DISCLAIMER, recommend_tests
from modules.version_comparator import compare_versions
from utils.file_utils import ZipValidationError
from utils.helpers import format_size, render_tree
from visualization.dependency_graph import LEGEND, render_graph_html

st.set_page_config(page_title="CodeScope", page_icon="🔭", layout="wide")
logger = logging.getLogger("codescope")

CSS = """
<style>
.block-container {padding-top: 2rem; max-width: 1300px;}
section[data-testid="stSidebar"] {border-right: 1px solid #E5E7EB;}
section[data-testid="stSidebar"] .stButton button {
    width: 100%; justify-content: flex-start; border: none; box-shadow: none; background: transparent;}
section[data-testid="stSidebar"] .stButton button[kind="primary"] {background: #2563EB; color: #fff;}
div[data-testid="stVerticalBlockBorderWrapper"] {border-radius: 12px; box-shadow: 0 1px 3px rgba(16,24,40,.06);}
.cs-chip {display: inline-block; margin: 0 14px 6px 0; font-size: 0.85rem; color: #4B5563;}
.cs-chip i {display: inline-block; width: 11px; height: 11px; border-radius: 50%; margin-right: 6px;}
</style>
"""
PRIORITY_LABEL = {"High": "🔴 High", "Medium": "🟠 Medium", "Low": "🟢 Low"}


# ----------------------------------------------------------------- helpers
@st.cache_resource
def _init_database() -> bool:
    try:
        init_db()
        return True
    except DatabaseError:
        return False


def analyze_zip(zip_bytes: bytes, name: str) -> dict:
    """Run the full static-analysis pipeline on a ZIP (nothing is executed)."""
    with tempfile.TemporaryDirectory(prefix="codescope_") as tmp:
        parsed = extract_project(zip_bytes, name, Path(tmp))
        if not parsed.files:
            raise ValueError("No Python files were found in this archive.")
        extraction = extract_dependencies(parsed.root, parsed.file_paths)
    graph = build_graph(parsed.file_paths, extraction.dependencies)
    cycles = detect_cycles(graph)
    return {"name": name, "parsed": parsed, "extraction": extraction, "graph": graph,
            "cycles": cycles, "health": calculate_health(graph, cycles),
            "analysis_id": None, "project_id": None, "saved": set()}


def persist_analysis(a: dict) -> bool:
    """Store the analysis in SQLite. Returns True when the project was seen before."""
    parsed, graph = a["parsed"], a["graph"]
    deps = [(s, t, d["dep_type"]) for s, t, d in graph.edges(data=True)]
    try:
        with closing(get_connection()) as conn, transaction(conn):
            pid, created = models.add_project(conn, a["name"], parsed.project_hash,
                                              len(parsed.files), len(deps))
            if created:
                models.add_files(conn, pid, [(f.path, f.sha256, f.size) for f in parsed.files])
                models.add_dependencies(conn, pid, deps)
            a["project_id"] = pid
            a["analysis_id"] = models.add_analysis(conn, pid, len(deps), a["cycles"].count,
                                                   a["health"].score)
        return not created
    except DatabaseError:
        st.warning("The analysis could not be saved to history, but results are still shown.")
        return False


def load_project(upload) -> None:
    try:
        with st.spinner("Extracting and analysing project..."):
            a = analyze_zip(upload.getvalue(), Path(upload.name).stem)
            duplicate = persist_analysis(a)
    except (ZipValidationError, ValueError) as exc:
        st.error(str(exc))
        return
    except Exception:  # UI boundary: never show raw internal errors
        logger.exception("Analysis failed")
        st.error("Something went wrong while analysing this project. Please check the ZIP and try again.")
        return
    st.session_state.analysis = a
    st.session_state.pop("impact", None)
    if duplicate:
        st.info("This exact project was analysed before; a new history entry was added.")
    st.success(f"Analysed **{a['name']}**: {len(a['parsed'].files)} Python files, "
               f"{a['graph'].number_of_edges()} dependencies.")


def current_project() -> dict | None:
    a = st.session_state.get("analysis")
    if a is None:
        st.info("No project loaded yet. Upload a Python project ZIP on the Dashboard to begin.")
        st.button("Go to Dashboard", on_click=set_page, args=("Dashboard",))
    return a


def set_page(name: str) -> None:
    st.session_state.page = name


def header(title: str, text: str) -> None:
    st.title(title)
    st.caption(text)


def history_dataframe() -> pd.DataFrame:
    try:
        with closing(get_connection()) as conn:
            rows = models.list_history(conn)
    except DatabaseError:
        st.warning("History is currently unavailable.")
        return pd.DataFrame()
    return pd.DataFrame([dict(r) for r in rows])


def short_hash_table(parsed, graph) -> pd.DataFrame:
    return pd.DataFrame([{"File": f.path, "Size": format_size(f.size),
                          "Imports": graph.out_degree(f.path),
                          "Imported by": graph.in_degree(f.path),
                          "SHA-256": f.sha256[:12] + "…"} for f in parsed.files])


def graph_component(html: str | None, height: int = 680) -> None:
    if html is None:
        st.info("Nothing to draw yet.")
    else:
        components.html(html, height=height)


def legend_chips() -> None:
    chips = "".join(f'<span class="cs-chip"><i style="background:{c}"></i>{label}</span>'
                    for label, c in LEGEND)
    st.markdown(chips + '<span class="cs-chip">Arrow A → B means A imports B</span>',
                unsafe_allow_html=True)


# ------------------------------------------------------------------ pages
def page_dashboard() -> None:
    header("Welcome to CodeScope", "Upload a Python project to explore its dependencies, "
           "estimate change impact and find structural risks.")
    with st.container(border=True):
        st.subheader("Project upload")
        upload = st.file_uploader("Python project (.zip)", type=["zip"], key="main_upload")
        if st.button("Analyze project", type="primary", disabled=upload is None):
            load_project(upload)

    a = st.session_state.get("analysis")
    if a is None:
        st.info("No analysis yet. Try the bundled `sample_project` folder: zip it and upload it above.")
        return
    g, parsed, ex = a["graph"], a["parsed"], a["extraction"]

    left, right = st.columns([3, 1])
    left.markdown(f"**Current project:** {a['name']}")
    right.success("Analysis complete")
    cols = st.columns(4)
    metrics = [("Total Python Files", len(parsed.files)), ("Total Dependencies", g.number_of_edges()),
               ("Circular Dependencies", a["cycles"].count),
               ("Project Health Score", f"{a['health'].score:.0f}/100")]
    for col, (label, value) in zip(cols, metrics):
        with col, st.container(border=True):
            st.metric(label, value)

    c1, c2 = st.columns([3, 2])
    with c1, st.container(border=True):
        st.subheader("Dependency overview")
        top = sorted(g.nodes, key=lambda n: (-g.degree(n), n))[:10]
        fig = go.Figure([
            go.Bar(name="Imports", x=top, y=[g.out_degree(n) for n in top], marker_color="#2563EB"),
            go.Bar(name="Imported by", x=top, y=[g.in_degree(n) for n in top], marker_color="#14B8A6")])
        fig.update_layout(barmode="group", template="plotly_white", height=320,
                          margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=1.12))
        st.plotly_chart(fig)
    with c2, st.container(border=True):
        st.subheader("Most connected modules")
        ranked = most_connected(g, 6)
        if ranked:
            st.dataframe(pd.DataFrame(ranked, columns=["Module", "Connections"]), hide_index=True)
        else:
            st.caption("No module has any internal dependency.")

    c3, c4 = st.columns(2)
    with c3, st.container(border=True):
        st.subheader("Recent analysis activity")
        hist = history_dataframe()
        if hist.empty:
            st.caption("No saved analyses yet.")
        else:
            st.dataframe(hist.head(5)[["project_name", "analysis_date", "total_dependencies",
                                       "circular_dependency_count", "health_score"]]
                         .rename(columns=HISTORY_COLUMNS), hide_index=True)
    with c4, st.container(border=True):
        st.subheader("Latest analysis summary")
        externals = {p for pkgs in ex.external_imports.values() for p in pkgs}
        st.markdown(f"- **Directories:** {len(parsed.directories)}\n"
                    f"- **Isolated modules:** {len(isolated_modules(g))}\n"
                    f"- **External packages imported:** {len(externals)}\n"
                    f"- **Unresolved local imports:** {sum(map(len, ex.unresolved.values()))}\n"
                    f"- **Health:** {a['health'].label}")
    if ex.syntax_errors:
        with st.expander(f"⚠️ {len(ex.syntax_errors)} file(s) could not be parsed"):
            st.dataframe(pd.DataFrame(ex.syntax_errors.items(), columns=["File", "Problem"]),
                         hide_index=True)


HISTORY_COLUMNS = {"project_name": "Project", "analysis_date": "Date (UTC)",
                   "total_dependencies": "Dependencies",
                   "circular_dependency_count": "Cycles", "health_score": "Health"}


def page_explorer() -> None:
    header("Project Explorer", "Browse the project's files, sizes, hashes and imports.")
    a = current_project()
    if not a:
        return
    parsed, g, ex = a["parsed"], a["graph"], a["extraction"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Python files", len(parsed.files))
    c2.metric("Directories", len(parsed.directories))
    c3.metric("Total size", format_size(sum(f.size for f in parsed.files)))
    with st.expander("Folder structure", expanded=True):
        st.code(render_tree(parsed.file_paths), language=None)
    st.subheader("Files")
    st.dataframe(short_hash_table(parsed, g), hide_index=True)

    st.subheader("Inspect a file")
    path = st.selectbox("Select a file", parsed.file_paths)
    info = next(f for f in parsed.files if f.path == path)
    with st.container(border=True):
        st.markdown(f"**{path}** · {format_size(info.size)}")
        st.code(info.sha256, language=None)
        if path in ex.syntax_errors:
            st.error(f"This file has a syntax error and was skipped: {ex.syntax_errors[path]}")
        cols = st.columns(4)
        groups = [("Imports (project files)", sorted(g.successors(path))),
                  ("Imported by", sorted(g.predecessors(path))),
                  ("External packages", ex.external_imports.get(path, [])),
                  ("Unresolved imports", ex.unresolved.get(path, []))]
        for col, (title, items) in zip(cols, groups):
            col.markdown(f"**{title}**")
            col.write("\n".join(f"- `{i}`" for i in items) if items else "_None_")


def page_graph() -> None:
    header("Dependency Graph", "Interactive graph: drag nodes, scroll to zoom, hover for details.")
    a = current_project()
    if not a:
        return
    g = a["graph"]
    if g.number_of_edges() == 0:
        st.info("No internal dependencies were found in this project, so there is no graph to draw.")
        return
    choice = st.selectbox("Search or select a file to highlight", ["(none)"] + sorted(g.nodes))
    selected = None if choice == "(none)" else choice
    legend_chips()
    if selected:
        c1, c2 = st.columns(2)
        c1.markdown("**Imports:** " + (", ".join(f"`{n}`" for n in sorted(g.successors(selected))) or "_none_"))
        c2.markdown("**Imported by:** " + (", ".join(f"`{n}`" for n in sorted(g.predecessors(selected))) or "_none_"))
    graph_component(render_graph_html(g, selected=selected))


def _save_impact_report(a: dict, res) -> None:
    if a["analysis_id"] is None or res.selected_file in a["saved"]:
        return
    try:
        with closing(get_connection()) as conn, transaction(conn):
            models.add_impact_report(conn, a["analysis_id"], res.selected_file, res.affected_count,
                                     res.impact_percentage, res.to_dict())
        a["saved"].add(res.selected_file)
    except DatabaseError:
        st.warning("The impact report could not be saved to history.")


def page_impact() -> None:
    header("Impact Analysis", "Find which files may break when a file is modified.")
    a = current_project()
    if not a:
        return
    g = a["graph"]
    selected = st.selectbox("File to modify", sorted(g.nodes))
    if st.button("Analyze Impact", type="primary"):
        res = analyze_impact(g, selected)
        st.session_state.impact = res
        _save_impact_report(a, res)
    res = st.session_state.get("impact")
    if res is None or res.selected_file not in g:
        st.info("Select a file and click **Analyze Impact**.")
        return

    st.subheader(f"Impact of changing `{res.selected_file}`")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Impact", f"{res.impact_percentage:.1f}%")
    c2.metric("Affected files", res.affected_count)
    c3.metric("Directly affected", len(res.direct))
    c4.metric("Indirectly affected", len(res.indirect))
    st.progress(min(1.0, res.impact_percentage / 100))
    if not res.affected_count:
        st.success("No other file imports this one, so changing it should not affect other modules.")
        return
    d, i = st.columns(2)
    d.markdown("**Directly affected**\n\n" + "\n".join(f"- `{f}`" for f in res.direct))
    i.markdown("**Indirectly affected**\n\n" + ("\n".join(f"- `{f}`" for f in res.indirect) or "_None_"))
    st.markdown("**Dependency chains** (each file imports the next)")
    st.dataframe(pd.DataFrame([{"Affected file": f, "Distance": res.depths[f],
                                "Chain": " → ".join(res.chains[f])} for f in res.affected]),
                 hide_index=True)
    with st.container(border=True):
        st.markdown(f"**Why are these files affected?** `{res.selected_file}` is imported by "
                    f"{len(res.direct)} file(s), so a change to its behaviour or interface can break "
                    f"them directly. " + (f"{len(res.indirect)} more file(s) import those files, so "
                                          "the effect can propagate along the chains above."
                                          if res.indirect else ""))
    legend_chips()
    graph_component(render_graph_html(g, selected=res.selected_file, impact=res))


def page_cycles() -> None:
    header("Circular Dependencies", "Files that import each other, directly or through a chain.")
    a = current_project()
    if not a:
        return
    cyc = a["cycles"]
    st.metric("Detected cycles", cyc.count)
    if cyc.count == 0:
        st.success("No circular dependencies found. The import graph is acyclic.")
        return
    st.warning(f"{cyc.count} circular dependency chain(s) found across {len(cyc.files_involved)} file(s).")
    if cyc.truncated:
        st.info("Cycle enumeration was capped; more cycles may exist in the same components.")
    for n, comp in enumerate(cyc.components, 1):
        st.markdown(f"**Strongly connected group {n}:** " + ", ".join(f"`{f}`" for f in comp))
    for n, cycle in enumerate(cyc.cycles, 1):
        with st.expander(f"Cycle {n}: {len(cycle)} files · " + " → ".join(cycle + [cycle[0]])):
            st.markdown("\n".join(f"{k}. `{f}` imports `{cycle[(k) % len(cycle)]}`"
                                  for k, f in enumerate(cycle, 1)))
            st.caption("Break the loop by moving shared code to a new module or removing one import.")


def page_health() -> None:
    header("Project Health", "A structural score out of 100 based on documented rules.")
    a = current_project()
    if not a:
        return
    h, g = a["health"], a["graph"]
    c1, c2 = st.columns([2, 3])
    with c1, st.container(border=True):
        gauge = go.Figure(go.Indicator(
            mode="gauge+number", value=h.score,
            gauge={"axis": {"range": [0, 100]}, "bar": {"color": "#2563EB"},
                   "steps": [{"range": [0, 60], "color": "#FEE2E2"},
                             {"range": [60, 80], "color": "#FEF3C7"},
                             {"range": [80, 100], "color": "#DCFCE7"}]}))
        gauge.update_layout(height=260, margin=dict(l=20, r=20, t=30, b=10))
        st.plotly_chart(gauge)
        st.markdown(f"**Status:** {h.label}")
    with c2, st.container(border=True):
        st.subheader("Score factors")
        st.dataframe(pd.DataFrame([{"Factor": f.name, "Measured": f.value, "Penalty": f.penalty,
                                    "Max": f.max_penalty} for f in h.factors]), hide_index=True)
    c3, c4 = st.columns(2)
    with c3, st.container(border=True):
        names = [f.name for f in h.factors]
        fig = go.Figure([go.Bar(name="Max penalty", y=names, x=[f.max_penalty for f in h.factors],
                                orientation="h", marker_color="#DBEAFE"),
                         go.Bar(name="Penalty applied", y=names, x=[f.penalty for f in h.factors],
                                orientation="h", marker_color="#2563EB")])
        fig.update_layout(barmode="overlay", template="plotly_white", height=300,
                          margin=dict(l=10, r=10, t=30, b=10), title="Penalty by factor")
        st.plotly_chart(fig)
    with c4, st.container(border=True):
        degrees = [g.degree(n) for n in g.nodes]
        fig = go.Figure(go.Histogram(x=degrees, marker_color="#14B8A6"))
        fig.update_layout(template="plotly_white", height=300, margin=dict(l=10, r=10, t=30, b=10),
                          title="Connections per file", xaxis_title="Connections", yaxis_title="Files")
        st.plotly_chart(fig)
    for warning in h.warnings:
        st.warning(warning)
    st.subheader("Recommendations")
    st.markdown("\n".join(f"- {s}" for s in h.suggestions))
    with st.expander("How is the score calculated?"):
        st.write(METHOD_NOTE)
        st.dataframe(pd.DataFrame([{"Factor": f.name, "Rule": f.explanation} for f in h.factors]),
                     hide_index=True)


def page_compare() -> None:
    header("Version Comparison", "Compare two versions of the same project.")
    c1, c2 = st.columns(2)
    old = c1.file_uploader("Old version (.zip)", type=["zip"], key="old_zip")
    new = c2.file_uploader("New version (.zip)", type=["zip"], key="new_zip")
    if st.button("Compare versions", type="primary", disabled=not (old and new)):
        try:
            with st.spinner("Analysing both versions..."):
                a_old = analyze_zip(old.getvalue(), Path(old.name).stem)
                a_new = analyze_zip(new.getvalue(), Path(new.name).stem)
                hashes = lambda a: {f.path: f.sha256 for f in a["parsed"].files}  # noqa: E731
                st.session_state.comparison = (compare_versions(hashes(a_old), a_old["graph"],
                                                                hashes(a_new), a_new["graph"]),
                                               a_old["health"].score, a_new["health"].score)
        except (ZipValidationError, ValueError) as exc:
            st.error(str(exc))
            return
        except Exception:
            logger.exception("Comparison failed")
            st.error("The comparison failed. Please check both ZIP files and try again.")
            return
    data = st.session_state.get("comparison")
    if data is None:
        st.info("Upload an old and a new version, then click **Compare versions**.")
        return
    res, old_score, new_score = data
    cols = st.columns(6)
    cards = [("Added files", len(res.added_files)), ("Removed files", len(res.removed_files)),
             ("Modified files", len(res.modified_files)), ("New dependencies", len(res.added_dependencies)),
             ("Removed dependencies", len(res.removed_dependencies)), ("New cycles", len(res.new_cycles))]
    for col, (label, value) in zip(cols, cards):
        with col, st.container(border=True):
            st.metric(label, value)
    st.metric("Health score", f"{new_score:.0f}", delta=f"{new_score - old_score:+.1f}")
    if res.new_cycles:
        for cycle in res.new_cycles:
            st.error("New circular dependency: " + " → ".join(cycle + [cycle[0]]))
    tab_files, tab_deps, tab_changed, tab_cycles = st.tabs(
        ["Files", "Dependencies", "Changed relationships", "Cycles"])
    with tab_files:
        rows = ([(f, "➕ Added") for f in res.added_files] + [(f, "➖ Removed") for f in res.removed_files]
                + [(f, "✏️ Modified") for f in res.modified_files])
        if rows:
            st.dataframe(pd.DataFrame(rows, columns=["File", "Change"]), hide_index=True)
        else:
            st.caption("No file changes.")
    with tab_deps:
        rows = ([(s, t, "➕ Added") for s, t in res.added_dependencies]
                + [(s, t, "➖ Removed") for s, t in res.removed_dependencies])
        if rows:
            st.dataframe(pd.DataFrame(rows, columns=["Source", "Target", "Change"]), hide_index=True)
        else:
            st.caption("No dependency changes.")
    with tab_changed:
        rows = [{"File": f, "Now imports": ", ".join(c["added"]), "No longer imports": ", ".join(c["removed"])}
                for f, c in res.changed_relationships.items()]
        if rows:
            st.dataframe(pd.DataFrame(rows), hide_index=True)
        else:
            st.caption("No changed relationships.")
    with tab_cycles:
        if not res.new_cycles and not res.resolved_cycles:
            st.success("No cycles were introduced or resolved.")
        for cycle in res.resolved_cycles:
            st.success("Resolved: " + " → ".join(cycle + [cycle[0]]))


def page_testing() -> None:
    header("Testing Recommendations", "Which affected modules to test first after changing a file.")
    a = current_project()
    if not a:
        return
    g = a["graph"]
    files = sorted(g.nodes)
    last = st.session_state.get("impact")
    default = files.index(last.selected_file) if last and last.selected_file in files else 0
    selected = st.selectbox("Modified file", files, index=default)
    impact = analyze_impact(g, selected)
    recs = recommend_tests(g, impact)
    st.caption(DISCLAIMER)
    if not recs:
        st.success("No other module imports this file, so no additional modules are recommended.")
        return
    counts = {p: sum(r.priority == p for r in recs) for p in PRIORITY_LABEL}
    cols = st.columns(4)
    cols[0].metric("Modules to test", len(recs))
    for col, (p, label) in zip(cols[1:], PRIORITY_LABEL.items()):
        col.metric(label, counts[p])
    st.dataframe(pd.DataFrame([{"Rank": n, "Module": r.file, "Priority": PRIORITY_LABEL[r.priority],
                                "Score": r.score, "Distance": r.depth, "Connections": r.connections}
                               for n, r in enumerate(recs, 1)]), hide_index=True)
    st.subheader("Why this order?")
    for n, r in enumerate(recs, 1):
        with st.expander(f"{n}. {r.file} · {PRIORITY_LABEL[r.priority]}"):
            st.write(r.reason)
            st.code(" → ".join(impact.chains[r.file]), language=None)


def page_history() -> None:
    header("Analysis History", "Previous analyses stored in the local database.")
    hist = history_dataframe()
    if hist.empty:
        st.info("No analyses saved yet. Upload a project on the Dashboard.")
        return
    st.dataframe(hist[list(HISTORY_COLUMNS)].rename(columns=HISTORY_COLUMNS), hide_index=True)
    ids = hist["analysis_id"].tolist()
    chosen = st.selectbox("Inspect analysis", ids, format_func=lambda i: (
        f"#{i} · {hist.loc[hist.analysis_id == i, 'project_name'].iloc[0]} · "
        f"{hist.loc[hist.analysis_id == i, 'analysis_date'].iloc[0]}"))
    row = hist[hist.analysis_id == chosen].iloc[0]
    try:
        with closing(get_connection()) as conn:
            deps = models.get_project_dependencies(conn, int(row.project_id))
            reports = models.list_impact_reports(conn, int(chosen))
    except DatabaseError:
        st.error("Could not read this report.")
        return
    st.subheader("Dependencies at the time of upload")
    if deps:
        st.dataframe(pd.DataFrame([dict(d) for d in deps]), hide_index=True)
    else:
        st.caption("This project had no internal dependencies.")
    st.subheader("Saved impact reports")
    if not reports:
        st.caption("No impact analysis was run for this analysis.")
    for rep in reports:
        data = rep["report_data"]
        with st.expander(f"{rep['selected_file']} · {rep['impact_percentage']}% · "
                         f"{rep['affected_file_count']} affected"):
            st.markdown("**Direct:** " + (", ".join(data["direct"]) or "none"))
            st.markdown("**Indirect:** " + (", ".join(data["indirect"]) or "none"))


PAGES = {
    "Dashboard": ("📊", page_dashboard), "Project Explorer": ("🗂️", page_explorer),
    "Dependency Graph": ("🕸️", page_graph), "Impact Analysis": ("💥", page_impact),
    "Circular Dependencies": ("🔁", page_cycles), "Project Health": ("🩺", page_health),
    "Version Comparison": ("🔀", page_compare), "Testing Recommendations": ("🧪", page_testing),
    "Analysis History": ("🕘", page_history),
}


def main() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if not _init_database():
        st.warning("The history database could not be initialised; history will be unavailable.")
    st.session_state.setdefault("page", "Dashboard")
    with st.sidebar:
        st.markdown("## 🔭 CodeScope")
        st.caption("Dependency & Impact Analyzer")
        for name, (icon, _) in PAGES.items():
            st.button(f"{icon}  {name}", key=f"nav_{name}", on_click=set_page, args=(name,),
                      type="primary" if st.session_state.page == name else "secondary")
    PAGES[st.session_state.page][1]()


main()
