"""Small local Streamlit component for Cloudflare Turnstile."""
from pathlib import Path

import streamlit.components.v1 as components


_widget = components.declare_component(
    "complaint_triage_turnstile",
    path=str(Path(__file__).parent / "deploy" / "turnstile"),
)


def turnstile_widget(site_key: str, *, key: str) -> str:
    return _widget(site_key=site_key, key=key, default="") or ""
