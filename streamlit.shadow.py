#!/usr/bin/env python3
"""
Minimal Grammarly-like UI (from scratch)
- Single screen
- Top-right Upload
- Left: document viewer
- Right: tabs (Grammar, Format, Analysis) with suggestion cards
"""

import os, html, re, logging, hashlib, json, io, csv, time
from pathlib import Path
import streamlit as st
from streamlit.components.v1 import html as components_html
try:
    from PIL import Image as PILImage
except Exception:
    PILImage = None  # type: ignore

# Offline behavior
os.environ['TRANSFORMERS_OFFLINE'] = '1'
os.environ['HF_DATASETS_OFFLINE'] = '1'
os.environ['TOKENIZERS_PARALLELISM'] = 'false'

# Local analysis utilities
from src.document_processor import DocumentProcessor
from src.grammar_analyzer import GrammarAnalyzer
from utils.offline_classifier import OfflineClassifier
from utils.offline_quality_scorer import OfflineQualityScorer
from utils.mvp_checks import run_mvp_checks
from utils.deep_audit import run_deep_audit
from utils.format_checks import run_format_audit

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

st.set_page_config(page_title="SRS/SDS Checker", page_icon="images.png", layout="wide")
# Reduce chance of frontend 403s in some setups
try:
    st.set_option('server.enableXsrfProtection', False)
    st.set_option('server.enableCORS', True)
except Exception:
    pass

# CSS (minimal)
st.markdown(
    """
    <style>
    :root { --bg:#f7f8fa; --card:#fff; --text:#1f2328; --muted:#6b7280; --border:#e5e7eb; --accent:#111827; }
    [data-testid="stAppViewContainer"]{ background:var(--bg); color:var(--text); }
        .block-container{ padding-top:0.5rem; }
        .topbar{ display:flex; align-items:center; justify-content:space-between; margin:0.5rem 0 0.75rem; }
        .logo-text{ color:#6b7280; font-weight:700; letter-spacing:.06em; text-transform:uppercase; font-size:1.05rem; }
        .logo-img{ height:40px; width:auto; border-radius:6px; display:none; }
    body.presentation-mode [data-testid="stSidebar"], body.presentation-mode [data-testid="collapsedControl"]{ display:none!important; }
    body.presentation-mode [data-testid="stAppViewContainer"]{ margin-left:0!important; }
    .viewer-card{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:1.25rem; }
        .viewer-card h1, .viewer-card h2, .viewer-card h3{ margin:.5rem 0 .25rem; }
        .viewer-card h1{ font-size:2rem; font-weight:700; }
        .viewer-card h2{ font-size:1.25rem; margin-top:1rem; font-weight:700; }
        .viewer-card h3{ font-size:1.06rem; margin-top:.75rem; font-weight:700; }
    .right-panel{ border-left:1px solid var(--border); padding-left:1.25rem; margin-left:.75rem; max-height:85vh; overflow-y:auto; }
    .sugg-group{ background:#fff; border:1px solid var(--border); border-radius:12px; padding:1rem; }
    .sugg-card{ background:#fff; border:1px solid var(--border); border-radius:12px; padding:.75rem .9rem; margin:.5rem 0; }
    .sugg-title{ font-weight:600; }
    .sugg-sub{ color:var(--muted); font-size:.9rem; margin-top:.15rem; }
    .summary-sticky{ position:sticky; top:0; background:var(--card); z-index:5; padding:.5rem .25rem .75rem; border-bottom:1px solid var(--border); margin-bottom:.5rem; }
    .pill{ display:inline-block; padding:.2rem .55rem; border:1px solid var(--border); border-radius:999px; margin-right:.35rem; font-size:.85rem; }
    .dot{ width:8px; height:8px; border-radius:50%; display:inline-block; margin-right:.5rem; }
    mark.hl{ background:#fff3bf; padding:0 .15rem; border-radius:3px; box-shadow:inset 0 0 0 1px rgba(0,0,0,0.04); }
    .sent{ transition: background .15s ease; }
    .sent.focus{ background:#f1f5f9; box-shadow:inset 0 0 0 1px #e5e7eb; }
    /* ToC styles */
    .toc{ padding:.25rem 0 .5rem; }
    .toc-list{ list-style:none; padding-left:.75rem; margin:.15rem 0; }
    .toc-item{ margin:.1rem 0; }
    .toc-item a{ color:#2563eb; text-decoration:none; font-size:.9rem; }
    .toc-item a.active{ font-weight:700; text-decoration:underline; }
    /* Tabs underline thickness and spacing like wireframe */
    [data-testid="stTabs"]{ margin-bottom:.5rem; }
    [data-testid="stTabs"] button[role="tab"]{ padding:0.5rem 0.75rem; }
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"]{ border-bottom:3px solid var(--accent); }

    /* Hide Streamlit default chrome for a clean wireframe look */
    #MainMenu, header, footer { display: none !important; }

    /* Make uploader a compact button with paperclip at top-right */
    .uploader-top{ display:flex; justify-content:flex-end; }
    [data-testid="stFileUploader"].topupload section{ padding:0!important; }
    [data-testid="stFileUploader"].topupload div[data-testid="stFileUploaderDropzone"]{
        border:1px solid var(--border); background:#fff; min-height:auto; padding:.35rem .9rem; border-radius:12px; width:auto; cursor:pointer; position:relative; box-shadow:0 1px 0 rgba(0,0,0,0.02);
    }
    [data-testid="stFileUploader"].topupload div[data-testid="stFileUploaderDropzone"] > div{ opacity:0; height:0; overflow:hidden; }
    [data-testid="stFileUploader"].topupload div[data-testid="stFileUploaderDropzone"]:after{
        content:"\01F4CE  Upload File"; /* 📎 */
        position:absolute; left:.75rem; top:.35rem; font-weight:600; color:var(--text);
    }
    [data-testid="stFileUploader"].topupload small{ display:none; }

        /* Responsive: stack columns and soften spacing on narrow screens */
        @media (max-width: 980px) {
            div[data-testid="stHorizontalBlock"]{ display:block; }
            div[data-testid="column"]{ width:100% !important; flex: 0 0 100% !important; }
            .right-panel{ border-left:none; border-top:1px solid var(--border); padding-left:0; margin-left:0; margin-top:1rem; padding-top:1rem; }
            .viewer-card{ padding:1rem; }
            .viewer-card h1{ font-size:1.6rem; }
            .viewer-card h2{ font-size:1.1rem; }
            .viewer-card h3{ font-size:1rem; }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

# Force presentation mode (hide sidebar UI chrome)
components_html("<script>document.body.classList.add('presentation-mode');</script>", height=0)

# --- Helpers for FYP coverage and reports ---
def _normalize_title(t: str) -> str:
    if not t:
        return ''
    t = re.sub(r"^\s*\d+(?:\.\d+)*\s*", "", t.strip())
    t = re.sub(r"\s+", " ", t)
    return t.lower().strip()

SRS_REQUIRED = [
    'introduction','purpose','scope','overall description','product perspective','product functions',
    'user classes','operating environment','constraints','assumptions',
    'external interface requirements','user interface','hardware interface','software interface','communication interface',
    'functional requirements','nonfunctional requirements','non-functional requirements','performance','security','appendix','appendices','references'
]
SDS_REQUIRED = [
    'system architecture','architectural description','detailed description of components','component description',
    'user interface design','data model','api','design decisions','pseudocode','testing','verification','validation','deployment'
]

def _type_or_title(s: dict) -> str:
    t = (s.get('type') or '').strip().lower()
    if not t or t == 'other':
        t2 = _normalize_title(s.get('title',''))
        return t2
    return t

def compute_coverage(sections: list[dict], doc_type: str) -> dict:
    req = SRS_REQUIRED if doc_type == 'SRS' else (SDS_REQUIRED if doc_type == 'SDS' else (SRS_REQUIRED + SDS_REQUIRED))
    present = {k: {'ok': False, 'examples': [], 'words': 0} for k in req}
    for s in sections:
        key = _type_or_title(s)
        wc = int(s.get('word_count') or len((s.get('content') or '').split()))
        for need in req:
            if need in key:
                present[need]['ok'] = True
                ttl = (s.get('title') or '').strip()
                if ttl and ttl not in present[need]['examples']:
                    present[need]['examples'].append(ttl)
                present[need]['words'] += wc
    summary = {
        'required': req,
        'present': sum(1 for v in present.values() if v['ok']),
        'total': len(req),
        'details': present
    }
    return summary

def build_markdown_report(res: dict, cov: dict) -> str:
    lines = []
    lines.append(f"# FYP SRS/SDS Report — {res.get('file_name','Document')}")
    lines.append("")
    q = res.get('quality') or {}
    lines.append(f"Overall Score: {q.get('overall_score','-')}/100 (Grade {q.get('overall_grade','-')})  ")
    lines.append(f"Detected Type: {res.get('doc_type','Auto')}")
    lines.append("")
    lines.append("## Coverage Checklist")
    lines.append(f"Present {cov['present']}/{cov['total']}")
    for k in cov['required']:
        d = cov['details'][k]
        mark = '✅' if d['ok'] else '❌'
        lines.append(f"- {mark} {k.title()} ({d['words']} words)")
    lines.append("")
    lines.append("## Top Suggestions")
    gsum = (res.get('grammar',{}).get('summary') or {})
    fsum = (res.get('format',{}).get('summary') or {})
    asum = (res.get('deep_audit',{}).get('summary') or {})
    lines.append("")
    lines.append(f"Grammar: {gsum.get('total', len(res.get('grammar',{}).get('issues',[])))} issues")
    lines.append(f"Format: {fsum.get('total', len(res.get('format',{}).get('issues',[])))} issues")
    lines.append(f"Analysis: {asum.get('total', len(res.get('deep_audit',{}).get('issues',[])))} issues")
    lines.append("")
    def pick(items):
        out = []
        for it in (items or [])[:15]:
            title = (it.get('title') or it.get('category','issue')).replace('_',' ').title()
            sug = it.get('suggestion','Review')
            out.append(f"- {title}: {sug}")
        return out
    lines.extend(pick(res.get('grammar',{}).get('issues',[])))
    lines.extend(pick(res.get('format',{}).get('issues',[])))
    lines.extend(pick(res.get('deep_audit',{}).get('issues',[])))
    return "\n".join(lines)

# --- Sentence tokenizer and ToC helpers ---
SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")

def sentences_with_spans(text: str) -> list[tuple[int,int,str]]:
    if not text:
        return []
    out = []
    start = 0
    for m in SENT_SPLIT_RE.finditer(text):
        end = m.start() + 1
        seg = text[start:end]
        if seg.strip():
            out.append((start, end, seg))
        start = m.end()
    if start < len(text):
        tail = text[start:]
        if tail.strip():
            out.append((start, len(text), tail))
    return out

def build_toc_md(sections: list[dict], limit: int | None = None) -> str:
    items = []
    for i, s in enumerate(sections):
        if limit and i >= limit:
            break
        lvl = int(s.get('level') or 1)
        ttl = (s.get('title') or '').strip()
        anchor = re.sub(r"[^a-z0-9]+","-", ttl.lower()).strip('-') or f"sec-{abs(hash(ttl))%100000}"
        indent = '  ' * max(0, min(lvl-1, 3))
        items.append(f"{indent}- [{html.escape(ttl)}](#{anchor})")
    return "\n".join(items)

# --- Heuristics to infer section-level doc type (SRS vs SDS) ---
def infer_section_doc_type(sec: dict) -> str | None:
    ty = (sec.get('type') or '').lower()
    ttl = (sec.get('title') or '').lower()
    srs = 0; sds = 0
    # Strong type-based cues
    if ty in { 'functional_requirements','requirements','non_functional_requirements','user_interface','external_interface','hardware_interface','software_interface','communication_interface','introduction','purpose','scope','references','appendix','glossary' }:
        srs += 3
    if ty in { 'system_architecture','architecture','data_model','api_design','api','pseudocode','deployment','detailed_components','component_description','design_decisions','ui_design','testing','verification','validation' }:
        sds += 3
    # Title keyword cues
    if any(k in ttl for k in ['requirement','use case','user story','scope','purpose','interface','non-functional','non functional']):
        srs += 2
    if any(k in ttl for k in ['architecture','design','component','pseudocode','api','deployment','class diagram','sequence diagram','data model','testing','verification','validation']):
        sds += 2
    if srs == 0 and sds == 0:
        return None
    return 'SRS' if srs >= sds else 'SDS'

# --- Enhanced ToC and issue validation ---
_NUM_PREFIX = re.compile(r"^(\d+(?:\.\d+){0,3})\s+")

def _infer_level(title: str, fallback: int = 1) -> int:
    if not title:
        return fallback
    m = _NUM_PREFIX.match(title.strip())
    if m:
        return min(1 + m.group(1).count('.'), 4)
    return fallback

def build_toc_html(sections: list[dict], query: str | None = None) -> str:
    if not sections:
        return ""
    items = []
    prev_level = 1
    opened = 0
    for s in sections:
        ttl = (s.get('title') or '').strip()
        if not ttl:
            continue
        if s.get('synthetic'):
            continue
        if query and query.strip():
            q = query.strip().lower()
            if q not in ttl.lower():
                continue
        lvl = int(s.get('level') or _infer_level(ttl, 1))
        lvl = max(1, min(lvl, 4))
        try:
            stt = int(s.get('start') or -1)
        except Exception:
            stt = -1
        anchor = f"sec-{stt}" if stt >= 0 else (re.sub(r"[^a-z0-9]+","-", ttl.lower()).strip('-') or f"sec-{abs(hash(ttl))%100000}")
        if lvl > prev_level:
            for _ in range(lvl - prev_level):
                items.append('<ul class="toc-list">')
                opened += 1
        elif lvl < prev_level:
            for _ in range(prev_level - lvl):
                if opened > 0:
                    items.append('</ul>')
                    opened -= 1
        safe = html.escape(ttl)
        items.append(f'<li class="toc-item level-{lvl}"><a href="#{anchor}" data-anchor="{anchor}">{safe}</a></li>')
        prev_level = lvl
    for _ in range(opened):
        items.append('</ul>')
    return '<div class="toc">' + "".join(items) + '</div>'

def validate_and_enrich_issues(issues: list[dict], full_text: str, sections: list[dict]) -> list[dict]:
    n = len(full_text or '')
    sec_ranges = []
    for sec in sections:
        stt = int(sec.get('start') or 0)
        end = int(sec.get('end') or (stt + len((sec.get('content') or ''))))
        sec_ranges.append((stt, end, (sec.get('title') or '').strip()))
    def _find_section_title(pos: int) -> str:
        for stt, end, ttl in sec_ranges:
            if stt <= pos < end:
                return ttl
        return ''
    out = []
    seen = set()
    for it in issues or []:
        pos = it.get('position')
        endp = it.get('end')
        try:
            pos = int(pos) if pos is not None else -1
        except Exception:
            pos = -1
        try:
            endp = int(endp) if endp is not None else -1
        except Exception:
            endp = -1
        if pos < 0 and endp >= 0:
            pos = endp
        if pos < 0:
            sec_t = (it.get('section_title') or '').strip()
            if sec_t:
                for stt, _end, ttl in sec_ranges:
                    if ttl == sec_t:
                        pos = stt
                        break
        if pos is None or pos < 0:
            pos = 0
        pos = max(0, min(pos, max(0, n-1)))
        if endp is None or endp < pos:
            sents = sentences_with_spans(full_text)
            chosen = None
            for a,b,_ in sents:
                if a <= pos < b:
                    chosen = (a,b)
                    break
            if not chosen:
                chosen = (pos, min(n, pos + 140))
            endp = chosen[1]
        endp = max(pos, min(endp, n))
        sec_t = (it.get('section_title') or '').strip() or _find_section_title(pos)
        snippet = full_text[pos:endp]
        key = (it.get('rule_id') or it.get('code') or it.get('type') or it.get('category'), pos, endp, sec_t)
        if key in seen:
            continue
        seen.add(key)
        it2 = dict(it)
        it2['position'] = pos
        it2['end'] = endp
        it2['section_title'] = sec_t
        it2['context'] = snippet
        out.append(it2)
    return out

def ensure_full_coverage_sections(full_text: str, sections: list[dict]) -> list[dict]:
    """Return sections plus synthetic 'Unassigned content' sections for any uncovered text spans."""
    if not full_text:
        return sections
    n = len(full_text)
    ranges = []
    for s in sections:
        stt = int(s.get('start') or 0)
        end = int(s.get('end') or (stt + len((s.get('content') or ''))))
        stt = max(0, min(stt, n))
        end = max(stt, min(end, n))
        ranges.append((stt, end))
    ranges.sort()
    merged = []
    for stt, end in ranges:
        if not merged or stt > merged[-1][1]:
            merged.append([stt, end])
        else:
            merged[-1][1] = max(merged[-1][1], end)
    gaps = []
    prev = 0
    for stt, end in merged:
        if stt > prev:
            gaps.append((prev, stt))
        prev = max(prev, end)
    if prev < n:
        gaps.append((prev, n))
    synthetic = []
    for i,(a,b) in enumerate(gaps):
        if b - a < 10:
            continue
        content = full_text[a:b]
        synthetic.append({
            'title': f'Unassigned Content ({a}-{b})',
            'type': 'other',
            'level': 3,
            'start': a,
            'end': b,
            'word_count': len(content.split()),
            'content': content,
            'synthetic': True,
        })
    if not synthetic:
        return sections
    # interleave keeping order by start
    combined = sections + synthetic
    combined.sort(key=lambda s: int(s.get('start') or 0))
    return combined

def compute_text_coverage(full_text: str, sections: list[dict]) -> float:
    n = len(full_text or '')
    if n == 0:
        return 1.0
    ranges = []
    for s in sections or []:
        stt = int(s.get('start') or 0)
        end = int(s.get('end') or (stt + len((s.get('content') or ''))))
        stt = max(0, min(stt, n))
        end = max(stt, min(end, n))
        ranges.append((stt, end))
    ranges.sort()
    covered = 0
    cur_s, cur_e = (None, None)
    for stt, end in ranges:
        if cur_s is None:
            cur_s, cur_e = stt, end
        elif stt > cur_e:
            covered += (cur_e - cur_s)
            cur_s, cur_e = stt, end
        else:
            cur_e = max(cur_e, end)
    if cur_s is not None:
        covered += (cur_e - cur_s)
    return covered / n if n else 1.0

# Single analyzer state
if 'fast_mode' not in st.session_state:
    # Default to fast mode for quicker analysis by default
    st.session_state.fast_mode = True
if 'analyzer' not in st.session_state:
    st.session_state.analyzer = {
        'processor': DocumentProcessor(),
        'classifier': OfflineClassifier(model_path="models/section_classifier", fast_mode=st.session_state.fast_mode),
        'grammar': GrammarAnalyzer(offline_mode=True),
        'scorer': OfflineQualityScorer(),
    }
if 'selected_issue' not in st.session_state:
    st.session_state.selected_issue = None
if 'hide_unassigned' not in st.session_state:
    st.session_state.hide_unassigned = False
if 'find_query' not in st.session_state:
    st.session_state.find_query = ''
if 'find_index' not in st.session_state:
    st.session_state.find_index = -1
if 'collapse_long' not in st.session_state:
    st.session_state.collapse_long = True
if 'view_choice' not in st.session_state:
    st.session_state.view_choice = 'All'
if 'only_issue_secs' not in st.session_state:
    st.session_state.only_issue_secs = False
if 'ignored_issue_keys' not in st.session_state:
    st.session_state.ignored_issue_keys = set()
if 'doc_type_choice' not in st.session_state:
    st.session_state.doc_type_choice = 'Auto'
if 'min_severity' not in st.session_state:
    # Default to medium to show only essential items unless user lowers it
    st.session_state.min_severity = 'medium'
if 'sort_by' not in st.session_state:
    st.session_state.sort_by = 'position'
if 'ignored_issue_categories' not in st.session_state:
    st.session_state.ignored_issue_categories = []
if 'analysis_salt' not in st.session_state:
    st.session_state.analysis_salt = ''

proc: DocumentProcessor = st.session_state.analyzer['processor']
clf: OfflineClassifier = st.session_state.analyzer['classifier']
gram: GrammarAnalyzer = st.session_state.analyzer['grammar']
score: OfflineQualityScorer = st.session_state.analyzer['scorer']

@st.cache_data(show_spinner=False)
def analyze_file(path: Path, fast: bool, file_hash: str, force_doc_type: str | None, score_mode: str = "Balanced", salt: str = ""):
    t0 = time.perf_counter()
    # Parse with robust error capture
    errors: list[dict] = []
    try:
        parsed = proc.parse_document_with_text(str(path), cache_key=file_hash)
        t_parse = time.perf_counter() - t0
    except Exception as e:
        logger.exception("Parsing failed")
        parsed = {'sections': [], 'text': ''}
        t_parse = time.perf_counter() - t0
        errors.append({'stage': 'parse', 'message': str(e)})
    sections = parsed.get('sections', [])
    full_text = parsed.get('text', '')
    enriched = []
    # Classification with per-section isolation to avoid total failure
    for s in sections:
        try:
            # Try meta prediction, fallback to rule-based
            if hasattr(clf, 'predict_section_meta'):
                meta = clf.predict_section_meta(s.get('title',''), s.get('content',''))
                stype = meta.get('type','other')
                s_source = meta.get('source','rules')
                s_conf = float(meta.get('confidence') or 0.0)
            else:
                stype = clf.predict_section_type(s.get('title',''), s.get('content',''))
                s_source = 'rules'
                s_conf = 0.0
        except Exception as e:
            logger.exception("Classification failed for section")
            stype = 'other'; s_source = 'rules'; s_conf = 0.0
            # Record only one classifier error (avoid flooding)
            if not any(er.get('stage')=='classify' for er in errors):
                errors.append({'stage': 'classify', 'message': str(e)})
        wc = len((s.get('content') or '').split())
        enriched.append({ **s, 'type': stype, 'word_count': wc, 'clf_source': s_source, 'clf_conf': s_conf })
    # Robust document type detection
    def detect_doc_type(fname: str, text: str, secs: list[dict]) -> str:
        name = (fname or '').lower()
        t = (text or '').lower()
        # filename hints
        if 'srs' in name:
            name_bias = 2
        elif 'sds' in name:
            name_bias = -2
        else:
            name_bias = 0
        # token counts
        srs_tokens = [r"requirement", r"functional requirement", r"non[- ]?functional", r"shall\b", r"use case", r"user story"]
        sds_tokens = [r"architecture", r"system design", r"component", r"pseudocode", r"api", r"deployment", r"class diagram", r"sequence diagram", r"data model"]
        def score(tokens):
            s = 0
            for patt in tokens:
                s += len(re.findall(patt, t, flags=re.IGNORECASE))
            return s
        srs_score = score(srs_tokens)
        sds_score = score(sds_tokens)
        # section-based evidence
        srs_cues = 0
        sds_cues = 0
        for sec in secs:
            ty = (sec.get('type') or '').lower()
            ttl = (sec.get('title') or '').lower()
            if ty in {'functional_requirements','non_functional_requirements','user_interface','external_interface'}:
                srs_cues += 2
            if any(k in ttl for k in ['requirement','use case','user story']):
                srs_cues += 1
            if ty in {'system_architecture','data_model','api_design','pseudocode','deployment','detailed_components'}:
                sds_cues += 2
            if any(k in ttl for k in ['architecture','design','component','pseudocode','api','deployment']):
                sds_cues += 1
        # weight and decide
        final_srs = srs_score*2 + srs_cues + max(0, name_bias)
        final_sds = sds_score*2 + sds_cues + max(0, -name_bias)
        if final_srs >= 6 and final_sds >= 6:
            return 'COMBINED'
        if final_srs >= final_sds:
            return 'SRS'
        return 'SDS'
    t_dt0 = time.perf_counter()
    doc_type_auto = detect_doc_type(path.name, full_text, enriched)
    t_detect = time.perf_counter() - t_dt0
    choice = (force_doc_type or '').strip().upper()
    doc_type = doc_type_auto if choice in ('', 'AUTO') else choice
    # Safe execution wrapper per stage
    def _safe_stage(name: str, fn, default_val):
        t0s = time.perf_counter()
        try:
            val = fn()
            return val, (time.perf_counter() - t0s), None
        except Exception as e:
            logger.exception(f"Stage {name} failed")
            return default_val, (time.perf_counter() - t0s), {'stage': name, 'message': str(e)}

    # errors list already started above

    gram_res, t_gram, err = _safe_stage('grammar', lambda: gram.analyze_offline(full_text), {'issues': [], 'summary': {'error': 'failed'}})
    if err: errors.append(err)

    mvp, t_mvp, err = _safe_stage('mvp_checks', lambda: run_mvp_checks(full_text, enriched, doc_type), {'issues': [], 'summary': {'error': 'failed'}})
    if err: errors.append(err)

    # Expand deep analysis when not in fast mode
    deep_scope = set(["vocabulary","clarity"]) if fast else set(["vocabulary","clarity","readability","tone","consistency"])
    deep, t_deep, err = _safe_stage('deep_audit', lambda: run_deep_audit(full_text, enriched, doc_type, deep_scope), {'issues': [], 'summary': {'error': 'failed'}})
    if err: errors.append(err)

    fmt, t_fmt, err = _safe_stage('format', lambda: run_format_audit(enriched, doc_type, full_text), {'issues': [], 'summary': {'error': 'failed'}})
    if err: errors.append(err)

    # Overall quality score (lightweight)
    weights = {"grammar":0.3, "structure":0.4, "completeness":0.3} if score_mode == "Balanced" else {"grammar":0.5, "structure":0.35, "completeness":0.15}
    quality, t_quality, err = _safe_stage('quality', lambda: score.calculate_score(enriched, gram_res, weights=weights, doc_type=doc_type), {'overall_score': '-', 'overall_grade': '-', 'details': {}})
    if err: errors.append(err)

    timings = {
        'parse_s': round(t_parse, 3),
        'detect_doc_type_s': round(t_detect, 3),
        'grammar_s': round(t_gram, 3),
        'mvp_s': round(t_mvp, 3),
        'deep_audit_s': round(t_deep, 3),
        'format_s': round(t_fmt, 3),
        'quality_s': round(t_quality, 3),
        'total_s': round(time.perf_counter() - t0, 3)
    }
    return {
        'file_name': path.name,
        'sections': enriched,
        'grammar': gram_res,
        'mvp': mvp,
        'deep_audit': deep,
        'format': fmt,
        'full_text': full_text,
        'quality': quality,
    'doc_type': doc_type,
    'timings': timings,
    'errors': errors,
    }

# Top bar with left text logo and right compact uploader (strict to wireframe)
col_logo, col_up = st.columns([2,1])
with col_logo:
    # Use actual university logo image in the header
    st.markdown('<div class="topbar">', unsafe_allow_html=True)
    st.image("images.png", caption=None, width=120)
    st.markdown('</div>', unsafe_allow_html=True)
with col_up:
    st.markdown('<div id="top-uploader-scope" class="uploader-top">', unsafe_allow_html=True)
    up = st.file_uploader("Upload File", type=["pdf","docx","doc"], label_visibility="collapsed", key="top_uploader")
    st.markdown('</div>', unsafe_allow_html=True)
    # make uploader adopt compact button styling (scoped)
    st.markdown('<script>(function(){const root=document.getElementById("top-uploader-scope"); if(!root) return; const el=root.querySelector("[data-testid=stFileUploader]"); if(el) el.classList.add("topupload");})();</script>', unsafe_allow_html=True)
    # Quick settings
    doc_type_choice = st.selectbox("Doc Type", ["Auto","SRS","SDS"], index=["Auto","SRS","SDS"].index(st.session_state.get('doc_type_choice','Auto')))
    st.session_state.doc_type_choice = doc_type_choice
    score_mode = "Balanced"

if up:
    temp = Path(f"temp_{up.name}")
    up_bytes = up.getvalue()
    temp.write_bytes(up_bytes)
    file_hash = hashlib.md5(up_bytes).hexdigest()
    with st.spinner("Analyzing…"):
        res = analyze_file(temp, st.session_state.fast_mode, file_hash, doc_type_choice, score_mode, st.session_state.analysis_salt)
    try:
        # Only unlink if it was a temp file we created
        if up and temp.name.startswith("temp_"):
            temp.unlink(missing_ok=True)
    except Exception:
        pass

    # Group issues by type for tabs
    def group_items(res):
        # Grammar: only show basic grammar issues (spelling, punctuation, agreement)
        g = []
        for it in res.get('grammar',{}).get('issues', []):
            cat = (it.get('category') or '').lower()
            if cat.startswith(('tone_','clarity_','consistency_','readability_','vocab_','ambiguous_','passive_','format_')):
                continue
            g.append(it)
        # Format issues
        f = res.get('format', {}).get('issues', [])
        # Deep analysis: ambiguous, passive, tone, clarity, consistency, readability
        a = res.get('deep_audit', {}).get('issues', [])
        return g, f, a

    g_items, f_items, a_items = group_items(res)
    # Show any errors from analysis prominently
    for err in (res.get('errors') or []):
        stage = err.get('stage','stage')
        msg = err.get('message','')
        st.error(f"{stage} error: {msg}")
    # Validate and enrich issues to avoid half-errors and broken jumps
    g_items = validate_and_enrich_issues(g_items, res.get('full_text',''), res.get('sections',[]))
    f_items = validate_and_enrich_issues(f_items, res.get('full_text',''), res.get('sections',[]))
    a_items = validate_and_enrich_issues(a_items, res.get('full_text',''), res.get('sections',[]))

    # Enrich issues with section context and filter out likely false positives (e.g., references/appendix)
    def _attach_section(items, sections):
        if not items:
            return []
        # Build index by span
        indexed = []
        for s in sections:
            s_start = int(s.get('start') or 0)
            s_end = int(s.get('end') or 0) or (s_start + max(1, len(s.get('content',''))))
            indexed.append((s_start, s_end, s))
        indexed.sort(key=lambda x: x[0])
        out = []
        for it in items:
            pos = int(it.get('position') or -1)
            sec = None
            if pos >= 0:
                # binary-like scan (list is small; linear is fine)
                for s_start, s_end, s in indexed:
                    if s_start <= pos < s_end:
                        sec = s
                        break
            if sec and 'section_title' not in it:
                it['section_title'] = sec.get('title','')
                it['section_type'] = sec.get('type','')
            out.append(it)
        return out

    def _filter_non_content_noise(items):
        if not items:
            return []
        filtered = []
        for it in items:
            cat = (it.get('category') or '').lower()
            stype = (it.get('section_type') or '').lower()
            # Drop language/style issues from refs/appendix/glossary
            if stype in {'references','appendix','glossary'} and (cat.startswith('vocab_') or cat.startswith('tone_') or cat.startswith('ambiguous_') or cat.startswith('passive_')):
                continue
            filtered.append(it)
        return filtered

    g_items = _filter_non_content_noise(_attach_section(g_items, res['sections']))
    f_items = _filter_non_content_noise(_attach_section(f_items, res['sections']))
    a_items = _filter_non_content_noise(_attach_section(a_items, res['sections']))

    # Ensure we show absolutely all extracted text (fill uncovered gaps) unless hidden by toggle
    combined_sections_all = ensure_full_coverage_sections(res.get('full_text',''), res.get('sections',[]))
    combined_sections_base = [s for s in combined_sections_all if not (st.session_state.hide_unassigned and s.get('synthetic'))]
    coverage = compute_text_coverage(res.get('full_text',''), res.get('sections',[]))
    # Default effective list (can be filtered later)
    combined_sections = combined_sections_base
    # Quick maps to support filters
    title_to_sec = { (s.get('title') or '').strip(): s for s in combined_sections_base }
    issue_section_titles = set([ (it.get('section_title') or '').strip() for it in (g_items + f_items + a_items) if (it.get('section_title') or '').strip() ])

    # Compute filtered sections and issue lists based on current view state
    def _allow_by_view(sec: dict) -> bool:
        vc = st.session_state.view_choice
        if vc == 'All':
            return True
        inferred = infer_section_doc_type(sec)
        if vc == 'SRS only':
            return inferred == 'SRS'
        if vc == 'SDS only':
            return inferred == 'SDS'
        return True

    filtered_sections = [s for s in combined_sections if _allow_by_view(s)]
    if st.session_state.only_issue_secs:
        filtered_sections = [s for s in filtered_sections if (s.get('title') or '').strip() in issue_section_titles]

    def _issue_passes_view(it: dict) -> bool:
        ttl = (it.get('section_title') or '').strip()
        sec = title_to_sec.get(ttl)
        if not sec:
            sec_ok = True
        else:
            sec_ok = _allow_by_view(sec)
        # Severity threshold
        sev = (it.get('severity') or 'low').lower()
        sev_rank = {'low':0,'medium':1,'high':2}.get(sev, 0)
        min_rank = {'low':0,'medium':1,'high':2}.get((st.session_state.get('min_severity') or 'low').lower(), 0)
        sev_ok = sev_rank >= min_rank
        # Ignore categories
        cat = (it.get('category') or '').lower()
        ignored = set([c.lower() for c in (st.session_state.get('ignored_issue_categories') or [])])
        cat_ok = (cat not in ignored) if cat else True
        return bool(sec_ok and sev_ok and cat_ok)

    g_items_v = [it for it in g_items if _issue_passes_view(it)]
    f_items_v = [it for it in f_items if _issue_passes_view(it)]
    a_items_v = [it for it in a_items if _issue_passes_view(it)]
    # Sort lists per preference
    def _sort(items: list[dict]) -> list[dict]:
        mode = (st.session_state.get('sort_by') or 'position').lower()
        if mode == 'severity':
            rank = {'high':2,'medium':1,'low':0}
            return sorted(items, key=lambda it: -rank.get((it.get('severity') or 'low').lower(), 0))
        if mode == 'category':
            return sorted(items, key=lambda it: (it.get('category') or ''))
        # default: by position
        def _ipos(x):
            try:
                return int(x.get('position') or 0)
            except Exception:
                return 0
        return sorted(items, key=_ipos)
    g_items_v = _sort(g_items_v)
    f_items_v = _sort(f_items_v)
    a_items_v = _sort(a_items_v)

    # Layout
    left, right = st.columns([2,1])
    with left:
        st.markdown("<div class='viewer-card'>", unsafe_allow_html=True)
        # Find-in-document controls
        with st.expander("Find in document"):
            q = st.text_input("Find", value=st.session_state.find_query, key="find_input")
            cols = st.columns([1,1,3])
            with cols[0]:
                if st.button("Find next"):
                    st.session_state.find_query = q
                    # compute next match offset after current selection
                    cur = int(st.session_state.selected_issue.get('position')) if (st.session_state.selected_issue and st.session_state.selected_issue.get('position') is not None) else -1
                    txt = res.get('full_text','') or ''
                    if q:
                        start_at = max(0, cur + 1)
                        m = re.search(re.escape(q), txt[start_at:], flags=re.IGNORECASE)
                        if not m:
                            # wrap around
                            m = re.search(re.escape(q), txt, flags=re.IGNORECASE)
                            start_at = 0
                        if m:
                            pos = start_at + m.start()
                            endp = start_at + m.end()
                            st.session_state.selected_issue = {'position': pos, 'end': endp}
                            st.rerun()
            with cols[1]:
                if st.button("Find prev"):
                    st.session_state.find_query = q
                    cur = int(st.session_state.selected_issue.get('position')) if (st.session_state.selected_issue and st.session_state.selected_issue.get('position') is not None) else len(res.get('full_text','') or '')
                    txt = res.get('full_text','') or ''
                    if q and txt:
                        # naive prev: scan all matches then pick last before cur
                        matches = [m for m in re.finditer(re.escape(q), txt, flags=re.IGNORECASE)]
                        prev = None
                        for m in matches:
                            if m.start() < cur:
                                prev = m
                            else:
                                break
                        if prev:
                            st.session_state.selected_issue = {'position': prev.start(), 'end': prev.end()}
                            st.rerun()
        st.markdown(f"<h1>{html.escape(Path(res['file_name']).stem).replace('_',' ')}</h1>", unsafe_allow_html=True)
        sel = st.session_state.selected_issue or {}
        sel_pos = int(sel.get('position')) if ('position' in sel and sel.get('position') is not None) else None
        sel_end = int(sel.get('end')) if ('end' in sel and sel.get('end') is not None) else None
        # Render filtered sections in the viewer
        try:
            _viewer_sections = filtered_sections
        except NameError:
            _viewer_sections = combined_sections
        # Build per-section issue counts for badges
        _sec_issue_counts = {}
        for it in (g_items_v + f_items_v + a_items_v):
            ttl = (it.get('section_title') or '').strip()
            if ttl:
                _sec_issue_counts[ttl] = _sec_issue_counts.get(ttl, 0) + 1
        for s in _viewer_sections:
            raw_title = (s.get('title','') or '').strip()
            title = html.escape(raw_title)
            content_raw = (s.get('content','') or '').strip()
            tag = 'h2' if re.match(r"^\d+\.", raw_title) else 'h3'
            # Stable offset-based anchor to avoid collisions
            s_start = int(s.get('start') or 0)
            anchor = f"sec-{s_start}"
            # Per-section classifier badge (skip synthetic fillers)
            badge_html = ''
            if not s.get('synthetic'):
                src = (s.get('clf_source') or '').strip().title() or 'Rules'
                try:
                    conf = float(s.get('clf_conf') or 0.0)
                    badge_html = f"<span class='pill' style='margin-left:.5rem'>{html.escape(src)} {int(conf*100)}%</span>"
                except Exception:
                    badge_html = f"<span class='pill' style='margin-left:.5rem'>{html.escape(src)}</span>"
            # Inferred doc-type chip
            sec_dt = infer_section_doc_type(s)
            if sec_dt:
                badge_html += f"<span class='pill' style='margin-left:.35rem'>{sec_dt}</span>"
            # Issue count chip (filtered)
            c = int(_sec_issue_counts.get(raw_title, 0))
            color = ('#ef4444' if c >= 4 else ('#f59e0b' if c >= 1 else '#10b981'))
            badge_html += f"<span class='pill' style='margin-left:.35rem;border-color:{color};color:{color}'>{c} issues</span>"
            st.markdown(f"<a id='{anchor}'></a><{tag}>{title}{badge_html}</{tag}>", unsafe_allow_html=True)
            # Inline highlight if the selected issue is within this section
            s_end = int(s.get('end') or (s_start + len(content_raw)))
            if sel_pos is not None and s_start <= sel_pos < s_end:
                # Snap highlight to sentence boundaries
                sents = sentences_with_spans(content_raw)
                pick = None
                abs_pos = sel_pos - s_start
                for a,b,_seg in sents:
                    if a <= abs_pos < b:
                        pick = (a,b)
                        break
                if not pick:
                    a = max(0, abs_pos - 20)
                    b = min(len(content_raw), abs_pos + 40)
                    pick = (a,b)
                a,b = pick
                pre = html.escape(content_raw[:a])
                hit = html.escape(content_raw[a:b])
                post = html.escape(content_raw[b:])
                content_html = pre + f"<a id='hit-pos-{sel_pos}'></a><mark class='hl'>" + hit + "</mark>" + post
                if st.session_state.collapse_long and len(content_raw.split()) > 250:
                    with st.expander("Show section content"):
                        st.markdown(content_html.replace('\n\n','<br/><br/>').replace('\n','<br/>'), unsafe_allow_html=True)
                else:
                    st.markdown(content_html.replace('\n\n','<br/><br/>').replace('\n','<br/>'), unsafe_allow_html=True)
            else:
                content = html.escape(content_raw)
                if st.session_state.collapse_long and len(content_raw.split()) > 250:
                    words = content_raw.split()
                    head = html.escape(" ".join(words[:200]))
                    tail = html.escape(" ".join(words[200:]))
                    st.markdown(head.replace('\n\n','<br/><br/>').replace('\n','<br/>'), unsafe_allow_html=True)
                    with st.expander("Show full section"):
                        st.markdown((head + " " + tail).replace('\n\n','<br/><br/>').replace('\n','<br/>'), unsafe_allow_html=True)
                else:
                    st.markdown(content.replace('\n\n','<br/><br/>').replace('\n','<br/>'), unsafe_allow_html=True)
        # Raw full-document view for completeness
        with st.expander("Show full extracted text"):
            st.text(res.get('full_text',''))
        st.markdown("</div>", unsafe_allow_html=True)

    with right:
        st.markdown('<div class="right-panel">', unsafe_allow_html=True)
        # Summary counts and quick stats (sticky)
        # Use filtered issue lists if available (fallback to originals)
        try:
            total_issues = len(g_items_v) + len(f_items_v) + len(a_items_v)
            _g_ct, _f_ct, _a_ct = len(g_items_v), len(f_items_v), len(a_items_v)
        except NameError:
            total_issues = len(g_items) + len(f_items) + len(a_items)
            _g_ct, _f_ct, _a_ct = len(g_items), len(f_items), len(a_items)
        total_words = len((res.get('full_text') or '').split())
        sec_count = len(res.get('sections') or [])
        grade = (res.get('quality') or {}).get('overall_grade','-')
        score_val = (res.get('quality') or {}).get('overall_score','-')
        # Classifier source summary (model vs rules)
        srcs = [ (sec.get('clf_source') or 'rules') for sec in res.get('sections',[]) ]
        src_label = 'Model' if any(s=='model' for s in srcs) else 'Rules'
        _err_ct = len(res.get('errors') or [])
        st.markdown(
            f"<div class='summary-sticky'>"
            f"<span class='pill'>Score {score_val}</span>"
            f"<span class='pill'>Grade {grade}</span>"
            f"<span class='pill'>Type {html.escape(res.get('doc_type','Auto'))}</span>"
            f"<span class='pill'>Classifier {src_label}</span>"
            f"<span class='pill'>{sec_count} sections</span>"
            f"<span class='pill'>{total_words} words</span>"
            f"<span class='pill'>{int(coverage*100)}% text covered</span>"
            + (f"<span class='pill' style='border-color:#ef4444;color:#ef4444'>{_err_ct} errors</span>" if _err_ct else "") +
            f"<div style='margin-top:.35rem;color:#6b7280'>Issues: <b>{total_issues}</b> · Grammar {_g_ct} · Format {_f_ct} · Analysis {_a_ct}</div>"
            f"</div>",
            unsafe_allow_html=True
        )
    # Jump to section ToC with filter
        with st.expander("Filters & Settings", expanded=False):
            # View choice
            vc = st.radio("View", ["All","SRS only","SDS only"], index=["All","SRS only","SDS only"].index(st.session_state.get('view_choice','All')), horizontal=True)
            st.session_state.view_choice = vc
            colfs1, colfs2, colfs3 = st.columns(3)
            with colfs1:
                st.session_state.only_issue_secs = st.checkbox("Sections with issues only", value=bool(st.session_state.get('only_issue_secs', False)))
                st.session_state.hide_unassigned = st.checkbox("Hide unassigned content", value=bool(st.session_state.get('hide_unassigned', False)))
            with colfs2:
                st.session_state.collapse_long = st.checkbox("Collapse long sections", value=bool(st.session_state.get('collapse_long', True)))
            with colfs3:
                st.session_state.min_severity = st.selectbox("Min severity", ["low","medium","high"], index=["low","medium","high"].index((st.session_state.get('min_severity') or 'medium').lower()))
            # Ignore categories and sorting
            all_cats = sorted({ (it.get('category') or '').lower() for it in (g_items + f_items + a_items) if (it.get('category') or '').strip() })
            st.session_state.ignored_issue_categories = st.multiselect("Ignore categories", options=all_cats, default=[c for c in (st.session_state.get('ignored_issue_categories') or []) if c in all_cats])
            st.session_state.sort_by = st.selectbox("Sort by", ["position","severity","category"], index=["position","severity","category"].index(st.session_state.get('sort_by','position')))
            colx1, colx2, colx3 = st.columns(3)
            with colx1:
                fm = st.checkbox("Fast mode (lighter deep audit)", value=bool(st.session_state.get('fast_mode', False)))
                if fm != bool(st.session_state.get('fast_mode', False)):
                    st.session_state.fast_mode = fm
                    try:
                        st.session_state.analyzer['classifier'].fast_mode = fm
                    except Exception:
                        pass
            with colx2:
                if st.button("Clear filters"):
                    st.session_state.ignored_issue_categories = []
                    st.session_state.min_severity = 'medium'
                    st.session_state.view_choice = 'All'
                    st.session_state.only_issue_secs = False
                    st.rerun()
            with colx3:
                if st.button("Re-analyze (force)"):
                    st.session_state.analysis_salt = str(int((st.session_state.get('analysis_salt') or '0') + '1') if str(st.session_state.get('analysis_salt') or '').isdigit() else '1')
                    st.rerun()
        # Section issue counts (filtered) for ToC indicators
        sec_counts = {}
        for it in (g_items_v + f_items_v + a_items_v):
            ttl = (it.get('section_title') or '').strip()
            if ttl:
                sec_counts[ttl] = sec_counts.get(ttl, 0) + 1
        toc_query = st.text_input("Filter sections", "", placeholder="Search title…")
        # ToC with colored dots based on per-section counts
        _toc_counts = {}
        for it in (g_items_v + f_items_v + a_items_v):
            ttl = (it.get('section_title') or '').strip()
            if ttl:
                _toc_counts[ttl] = _toc_counts.get(ttl, 0) + 1
        def _toc_with_dots(sections, query):
            if not sections:
                return ""
            items = []
            prev_level = 1
            opened = 0
            for s in sections:
                ttl = (s.get('title') or '').strip()
                if not ttl or s.get('synthetic'):
                    continue
                if query and query.strip():
                    q = query.strip().lower()
                    if q not in ttl.lower():
                        continue
                lvl = int(s.get('level') or _infer_level(ttl, 1))
                lvl = max(1, min(lvl, 4))
                try:
                    stt = int(s.get('start') or -1)
                except Exception:
                    stt = -1
                anchor = f"sec-{stt}" if stt >= 0 else (re.sub(r"[^a-z0-9]+","-", ttl.lower()).strip('-') or f"sec-{abs(hash(ttl))%100000}")
                if lvl > prev_level:
                    for _ in range(lvl - prev_level):
                        items.append('<ul class="toc-list">'); opened += 1
                elif lvl < prev_level:
                    for _ in range(prev_level - lvl):
                        if opened > 0:
                            items.append('</ul>'); opened -= 1
                safe = html.escape(ttl)
                c = int(_toc_counts.get(ttl, 0))
                color = ('#ef4444' if c >= 4 else ('#f59e0b' if c >= 1 else '#10b981'))
                dot = f"<span style='display:inline-block;width:8px;height:8px;border-radius:50%;background:{color};margin-left:.4rem;vertical-align:middle'></span>"
                items.append(f'<li class="toc-item level-{lvl}"><a href="#{anchor}" data-anchor="{anchor}">{safe}{dot}</a></li>')
                prev_level = lvl
            for _ in range(opened):
                items.append('</ul>')
            return '<div class="toc">' + "".join(items) + '</div>'
        toc_html = _toc_with_dots(filtered_sections, query=toc_query)
        if toc_html:
            st.caption("Jump to section:")
            st.markdown(toc_html, unsafe_allow_html=True)
        tabs = st.tabs(["Grammar", "Format", "Analysis"])
        def render(items, tab_prefix):
            if items is None:
                items = []
            # Dedupe similar entries and cap list
            seen = set()
            filtered = []
            for it in items:
                key = (it.get('category'), int(it.get('position') or -1), int(it.get('end') or -1), it.get('section_title'))
                if key in seen:
                    continue
                seen.add(key)
                filtered.append(it)
            # Stricter cap in fast mode
            cap = 80 if st.session_state.get('fast_mode') else 150
            items = filtered[:cap]
            if not items:
                st.caption("No suggestions")
                return
            st.markdown('<div class="sugg-group">', unsafe_allow_html=True)
            st.markdown(f"<div class='sugg-sub' style='margin:.25rem 0 .5rem'><b>{len(items)}</b> Suggestions</div>", unsafe_allow_html=True)
            for idx, it in enumerate(items):
                sev = (it.get('severity','low') or 'low').lower()
                # active first item = blue dot, others grey; fallback to severity colors when high
                if sev == 'high':
                    color = '#ef4444'
                elif idx == 0:
                    color = '#2563eb'  # active blue
                else:
                    color = '#9ca3af'  # grey
                title = (it.get('title') or it.get('category','issue')).replace('_',' ').title()
                sub = html.escape(it.get('suggestion','Review'))
                ctx = it.get('context') or ''
                if ctx:
                    # sanitize and trim context
                    _ctx = html.escape(ctx.strip().replace('\n',' ').replace('\r',' '))
                    if len(_ctx) > 220:
                        _ctx = _ctx[:220] + '…'
                    sub += f"<div class='sugg-sub' style='margin-top:.15rem'><code>{_ctx}</code></div>"
                col1, col2, col3 = st.columns([5,1,1])
                with col1:
                    st.markdown(
                        f"<div class='sugg-card'><span class='dot' style='background:{color}'></span>"
                        f"<span class='sugg-title'>{html.escape(title)}</span>"
                        f"<div class='sugg-sub'>{sub}</div></div>",
                        unsafe_allow_html=True,
                    )
                with col2:
                    raw_pos = it.get('position')
                    try:
                        pos = int(raw_pos) if raw_pos is not None else -1
                    except Exception:
                        pos = -1
                    try:
                        endp = int(it.get('end')) if it.get('end') is not None else -1
                    except Exception:
                        endp = -1
                    # Unique key per tab and item to avoid collisions
                    if st.button("Jump", key=f"jump_{tab_prefix}_{pos}_{endp}_{idx}_{(it.get('category') or '')[:8]}"):
                        if pos < 0:
                            target = (it.get('section_title') or '').strip()
                            start_off = None
                            if target:
                                for sec in res.get('sections', []):
                                    if (sec.get('title') or '').strip() == target:
                                        start_off = int(sec.get('start') or 0)
                                        break
                            pos = start_off if start_off is not None else 0
                        if endp < 0 or endp < pos:
                            endp = pos + 1
                        st.session_state.selected_issue = { 'position': pos, 'end': endp }
                        # trigger rerun to highlight
                        st.rerun()
                with col3:
                    # Per-issue ignore action by category
                    cat = (it.get('category') or '').lower()
                    if st.button("Ignore", key=f"ign_{tab_prefix}_{cat}_{idx}"):
                        if cat:
                            # Add to ignored categories for this session
                            cur = set([c.lower() for c in (st.session_state.get('ignored_issue_categories') or [])])
                            cur.add(cat)
                            st.session_state.ignored_issue_categories = sorted(list(cur))
                            st.rerun()
            st.markdown('</div>', unsafe_allow_html=True)
        with tabs[0]:
            render(g_items_v, 'g')
        with tabs[1]:
            render(f_items_v, 'f')
        with tabs[2]:
            # Show overall score and doc type (small caption), then suggestions
            if res.get('quality'):
                q = res['quality']
                st.caption(f"Overall: {q['overall_score']}/100 (Grade {q['overall_grade']}) · Type: {res.get('doc_type','Auto')}")
            # Coverage checklist (doc-type-aware)
            cov = compute_coverage(res.get('sections',[]), res.get('doc_type','COMBINED'))
            ok = cov['present']; tot = cov['total']
            st.markdown(f"**Coverage:** {ok}/{tot} required sections present")
            # Show missing as chips
            missing = [k for k,v in cov['details'].items() if not v['ok']]
            if missing:
                st.caption("Missing or light sections:")
                st.markdown(" ".join([f"<span style='display:inline-block;padding:.15rem .5rem;border:1px solid #e5e7eb;border-radius:999px;margin:.15rem .25rem'>{html.escape(m.title())}</span>" for m in missing]), unsafe_allow_html=True)
            # Quick tips for FYP
            with st.expander("Tips for a strong FYP SRS/SDS"):
                st.markdown("""
                - Be explicit: use “shall” for FRs; quantify NFRs (latency, uptime, security).
                - Keep architecture high-level in SRS; deep component details in SDS.
                - Include interface specs (UI/HW/SW/Comms) with examples/screens.
                - Add testing/validation approach and, if applicable, deployment outline.
                - Keep a glossary and references; avoid orphan sections with 1–2 lines only.
                """
                )
            # Download report
            report_md = build_markdown_report(res, cov)
            st.download_button("Download Report (Markdown)", report_md, file_name=f"{Path(res.get('file_name','report')).stem}_report.md")
            st.download_button("Download Clean Text (MD)", res.get('full_text',''), file_name=f"{Path(res.get('file_name','report')).stem}_clean.md")
            sections_json = json.dumps(res.get('sections',[]), ensure_ascii=False, indent=2)
            st.download_button("Download Sections (JSON)", sections_json, file_name=f"{Path(res.get('file_name','report')).stem}_sections.json")
            all_issues = {
                'grammar': res.get('grammar',{}).get('issues',[]),
                'format': res.get('format',{}).get('issues',[]),
                'analysis': res.get('deep_audit',{}).get('issues',[])
            }
            st.download_button("Download Full Issues (JSON)", json.dumps(all_issues, ensure_ascii=False, indent=2), file_name=f"{Path(res.get('file_name','report')).stem}_issues.json")
            filtered_issues = {
                'grammar': g_items_v,
                'format': f_items_v,
                'analysis': a_items_v,
            }
            st.download_button("Download Filtered Issues (JSON)", json.dumps(filtered_issues, ensure_ascii=False, indent=2), file_name=f"{Path(res.get('file_name','report')).stem}_issues_filtered.json")
            # CSV export (flat)
            try:
                buf = io.StringIO()
                writer = csv.writer(buf)
                writer.writerow(["category","severity","suggestion","position","end","section_title","source"])
                def flat(items, source):
                    for it in items or []:
                        writer.writerow([
                            it.get('category',''), it.get('severity',''), (it.get('suggestion','') or '').replace('\n',' ').strip(),
                            it.get('position',''), it.get('end',''), it.get('section_title',''), source
                        ])
                flat(all_issues['grammar'], 'grammar')
                flat(all_issues['format'], 'format')
                flat(all_issues['analysis'], 'analysis')
                st.download_button("Download Issues (CSV)", buf.getvalue(), file_name=f"{Path(res.get('file_name','report')).stem}_issues.csv")
                buf2 = io.StringIO(); writer2 = csv.writer(buf2)
                writer2.writerow(["category","severity","suggestion","position","end","section_title","source"])
                def flat2(items, source):
                    for it in items or []:
                        writer2.writerow([
                            it.get('category',''), it.get('severity',''), (it.get('suggestion','') or '').replace('\n',' ').strip(),
                            it.get('position',''), it.get('end',''), it.get('section_title',''), source
                        ])
                flat2(g_items_v, 'grammar'); flat2(f_items_v, 'format'); flat2(a_items_v, 'analysis')
                st.download_button("Download Filtered Issues (CSV)", buf2.getvalue(), file_name=f"{Path(res.get('file_name','report')).stem}_issues_filtered.csv")
            except Exception:
                pass
            render(a_items_v, 'a')
        st.markdown('</div>', unsafe_allow_html=True)
    # Auto-scroll to selected highlight and enable keyboard navigation (JS injected safely)
    pos_val = int(st.session_state.selected_issue['position']) if (st.session_state.get('selected_issue') and st.session_state.selected_issue.get('position') is not None) else -1
    _script = """
                        <script>
                            (function() {
                                var pos = POS_HERE;
                                if (pos >= 0) {
                                    var el = document.getElementById('hit-pos-' + pos);
                                    if (el && el.scrollIntoView) el.scrollIntoView({behavior:'smooth', block:'center'});
                                }
                            })();
                            (function(){
                                // Smooth scroll for ToC links
                                var toc = document.querySelectorAll('.toc a[data-anchor]');
                                toc.forEach(function(a){
                                    a.addEventListener('click', function(e){
                                        try{ e.preventDefault(); }catch(err){}
                                        var id = a.getAttribute('data-anchor');
                                        var el = document.getElementById(id);
                                        if (el && el.scrollIntoView) el.scrollIntoView({behavior:'smooth', block:'start'});
                                        // focus the first Jump to aid keyboard flow
                                        var btn = Array.from(document.querySelectorAll('button')).find(b=>b.innerText.trim()==='Jump');
                                        if (btn) btn.focus();
                                    });
                                });
                            })();
                            (function() {
                                var cards = Array.from(document.querySelectorAll('.sugg-card'));
                                cards.forEach(function(c){
                                    c.addEventListener('mouseenter', function(){ c.classList.add('focus'); });
                                    c.addEventListener('mouseleave', function(){ c.classList.remove('focus'); });
                                });
                            })();
                            (function() {
                                function triggerNext(dir) {
                                    var btns = Array.from(document.querySelectorAll('button')).filter(function(b){ return b.innerText.trim()==='Jump'; });
                                    if (btns.length === 0) return;
                                    var idx = 0;
                                    for (var i=0;i<btns.length;i++) { if (btns[i]===document.activeElement) { idx=i; break; } }
                                    var next = idx + dir;
                                    if (next < 0) next = btns.length - 1;
                                    if (next >= btns.length) next = 0;
                                    btns[next].focus();
                                }
                                document.addEventListener('keydown', function(e){
                                    if (e.key === 'j' || e.key === 'J') { e.preventDefault(); triggerNext(1); }
                                    if (e.key === 'k' || e.key === 'K') { e.preventDefault(); triggerNext(-1); }
                                });
                            })();
                            (function(){
                                // Scroll spy for ToC: highlight link of nearest heading in view
                                var links = Array.from(document.querySelectorAll('.toc a[data-anchor]'));
                                if (links.length === 0) return;
                                var map = {};
                                links.forEach(function(a){ map[a.getAttribute('data-anchor')] = a; });
                                var headings = Array.from(document.querySelectorAll('.viewer-card h2, .viewer-card h3'));
                                function updateActive(){
                                    var winTop = window.scrollY || document.documentElement.scrollTop || document.body.scrollTop || 0;
                                    var nearest = null, nearestDist = Infinity;
                                    headings.forEach(function(h){
                                        var id = (h.previousElementSibling && h.previousElementSibling.id) ? h.previousElementSibling.id : null;
                                        if (!id || !map[id]) return;
                                        var rect = h.getBoundingClientRect();
                                        var top = rect.top + winTop;
                                        var dist = Math.abs(top - winTop - 100);
                                        if (dist < nearestDist) { nearest = id; nearestDist = dist; }
                                    });
                                    links.forEach(function(a){ a.classList.remove('active'); });
                                    if (nearest && map[nearest]) map[nearest].classList.add('active');
                                }
                                document.addEventListener('scroll', function(){
                                    try { updateActive(); } catch(err) {}
                                }, { passive: true });
                                setTimeout(updateActive, 300);
                            })();
                        </script>
                """.replace("POS_HERE", str(pos_val))
    components_html(_script, height=0)
else:
    st.info("Upload a document to begin.")
