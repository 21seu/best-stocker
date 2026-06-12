"""Report exporters — save reports to files (.md, .json)."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape

from src.reports.builders import AnalysisReport

# Jinja2 environment
_TEMPLATE_DIR = Path(__file__).parent / "templates"
_jinja_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATE_DIR)),
    autoescape=select_autoescape(["html"]),
)


def _report_to_context(report: AnalysisReport) -> dict[str, Any]:
    """Convert an AnalysisReport to a Jinja2 template context."""
    return {
        "stock_code": report.stock_code,
        "stock_name": report.stock_name,
        "generated_at": report.generated_at.strftime("%Y-%m-%d %H:%M"),
        "data_cutoff": report.data_cutoff,
        "sources": report.sources,
        "data_quality_warning": report.data_quality_warning,
        "profile": report.profile,
        "fundamentals": report.fundamentals,
        "technical": report.technical,
        "valuation": report.valuation,
        "capital_flow": report.capital_flow,
        "news": report.news_items,
        "industry": report.industry,
        "bull_factors": report.bull_factors,
        "bear_factors": report.bear_factors,
        "risk_reward_summary": report.risk_reward_summary,
        "risk_checks": report.risk_checks,
        "roe_assessment": report.roe_assessment,
    }


def export_markdown(report: AnalysisReport, output_dir: str | Path = "output") -> Path:
    """Export analysis report to a markdown file.

    Returns the path to the created file.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # Generate filename
    date_str = report.generated_at.strftime("%Y%m%d_%H%M")
    filename = f"{report.stock_code}_{report.stock_name}_{date_str}.md"
    filepath = output_path / filename

    # Render template
    template = _jinja_env.get_template("analysis.md.j2")
    context = _report_to_context(report)
    content = template.render(**context)

    filepath.write_text(content, encoding="utf-8")
    return filepath


def export_json(report: AnalysisReport, output_dir: str | Path = "output") -> Path:
    """Export analysis report to a JSON file.

    Returns the path to the created file.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    date_str = report.generated_at.strftime("%Y%m%d_%H%M")
    filename = f"{report.stock_code}_{report.stock_name}_{date_str}.json"
    filepath = output_path / filename

    context = _report_to_context(report)

    # Convert non-serializable types
    def default_serializer(obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, "model_dump"):
            return obj.model_dump()
        if hasattr(obj, "__dataclass_fields__"):
            import dataclasses
            return dataclasses.asdict(obj)
        return str(obj)

    filepath.write_text(
        json.dumps(context, default=default_serializer, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return filepath
