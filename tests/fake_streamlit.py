"""A tiny fake ``streamlit`` (and folium/plotly stubs) so page render code can be smoke-tested without a browser.

Widgets return their default values; ``clicks`` lets a test make chosen buttons return True."""
from __future__ import annotations

import contextlib
import sys
import types
from unittest import mock


class _SS(dict):
    __getattr__ = dict.get

    def __setattr__(self, k, v):
        self[k] = v


class Rerun(Exception):
    pass


class _Ctx:
    """Works as a context manager AND exposes the st.* functions as methods (columns, tabs, sidebar...)."""
    def __init__(self, st): self._st = st
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __getattr__(self, name): return getattr(self._st, name)
    def update(self, **kw): pass
    def progress(self, *a, **k): pass
    def empty(self): pass


def make_streamlit(clicks: set[str] | None = None, state: dict | None = None):
    clicks = clicks or set()
    st = types.ModuleType("streamlit")
    st.session_state = _SS(state or {})
    st.log = []
    ctx = lambda *a, **k: _Ctx(st)  # noqa: E731
    noop = lambda *a, **k: None  # noqa: E731

    def record(name):
        def f(*a, **k):
            st.log.append((name, a[0] if a else ""))
        return f

    for n in ("markdown", "write", "caption", "info", "warning", "error", "success", "subheader", "header", "title", "divider", "dataframe", "table",
              "plotly_chart", "metric", "toast", "code", "json", "set_page_config", "html", "image"):
        setattr(st, n, record(n))
    st.container = st.expander = st.form = st.status = st.spinner = st.chat_message = ctx
    st.sidebar = _Ctx(st)
    st.columns = lambda spec, **k: [_Ctx(st) for _ in range(spec if isinstance(spec, int) else len(spec))]
    st.tabs = lambda labels: [_Ctx(st) for _ in labels]
    st.button = lambda label, *a, **k: label in clicks or any(c in str(label) for c in clicks if c.endswith("*") and c[:-1] in str(label))
    st.form_submit_button = lambda label, *a, **k: label in clicks
    st.checkbox = lambda label, value=False, **k: value or label in clicks
    st.text_input = lambda label, value="", *a, **k: value
    st.text_area = lambda label, value="", *a, **k: value
    st.number_input = lambda label, min_value=None, max_value=None, value=None, *a, **k: value if value is not None else (min_value or 0)
    st.date_input = lambda label, value=None, *a, **k: value
    st.selectbox = lambda label, options, index=0, *a, **k: list(options)[index] if len(list(options)) else None
    st.radio = st.selectbox
    st.multiselect = lambda label, options, default=None, *a, **k: list(default or [])
    st.slider = lambda label, min_value=0, max_value=100, value=None, *a, **k: value if value is not None else min_value
    st.chat_input = lambda *a, **k: None
    st.download_button = lambda label, data, *a, **k: bool(data) and False
    st.progress = lambda *a, **k: _Ctx(st)
    st.stop = lambda: (_ for _ in ()).throw(Rerun("stop"))
    def rerun():
        raise Rerun("rerun")
    st.rerun = rerun
    st.cache_resource = lambda f=None, **k: (f if f else (lambda g: g))
    st.cache_data = st.cache_resource
    st.Page = lambda fn, **k: fn
    st.navigation = lambda pages, **k: types.SimpleNamespace(run=lambda: pages[0]())
    return st


@contextlib.contextmanager
def fake_ui(clicks=None, state=None):
    """Install fake streamlit/folium/plotly; afterwards restore the real modules (if any) and forget pages/components
    that were imported against the fake.  Only these names are touched, so NumPy/pandas are never reloaded."""
    import pandas  # noqa: F401  (import C extensions BEFORE swapping anything)
    st = make_streamlit(clicks, state)
    stubs = {"streamlit": st, "folium": mock.MagicMock(), "streamlit_folium": types.SimpleNamespace(st_folium=lambda *a, **k: {}),
             "plotly": mock.MagicMock(), "plotly.express": mock.MagicMock(), "plotly.graph_objects": mock.MagicMock()}
    owned = lambda name: name.split(".")[0] in {"pages", "components", "app"} or name == "utils.map_utils"  # noqa: E731
    saved = {k: sys.modules.get(k) for k in stubs}
    saved_owned = {k: v for k, v in sys.modules.items() if owned(k)}
    for k in saved_owned:
        sys.modules.pop(k)
    sys.modules.update(stubs)
    try:
        yield st
    finally:
        for k in [m for m in sys.modules if owned(m)]:
            sys.modules.pop(k, None)
        sys.modules.update(saved_owned)
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
