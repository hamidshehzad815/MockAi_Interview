"""Reports: the scores and the final review combined into what the user sees (no LLM)."""

from app.reports.builder import build_report
from app.reports.markdown import render_markdown

__all__ = ["build_report", "render_markdown"]
