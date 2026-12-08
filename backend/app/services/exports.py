import io
import re
from html import escape

from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def report_lines(project, report):
    yield 1, project + " — SCA Sentinel"
    unscored = not report["findings"] and report["advisory_status"] in {"skipped", "unavailable"}
    score = "Not scored" if unscored else f"{report['risk_score']}/100"
    yield 0, f"Risk score: {score} · {report['files']} text files"
    if report.get("repository_url"):
        yield 0, "Repository: " + report["repository_url"]
    yield 0, f"{len(report['packages'])} dependency entries · {len(report['findings'])} findings"
    if report["notes"]:
        yield 2, "Coverage"
        for note in report["notes"]:
            yield 0, note
    yield 2, "Findings and remediation"
    for item in report["findings"]:
        yield 3, f"{item['title']} · {item['priority']} priority · {item['score']}/100"
        location = item["path"] + (f":{item['line']}" if item["line"] else "")
        yield 0, f"{item['category']} · {location} · CVSS {item.get('cvss') or 'unavailable'}"
        yield 0, item["impact"]
        yield 0, item["remediation"]
        for affected_range in item.get("affected", []):
            events = [f"{key} {value}" for event in affected_range["events"] for key, value in event.items()]
            yield 0, "Affected range: " + ", ".join(events)
    yield 2, "Dependencies"
    for package in report["packages"]:
        yield 0, f"{package['name']} {package['version'] or '(unresolved)'} · {package['ecosystem']} · " + (
            "direct" if package["direct"] else "transitive"
        )

    if report["relationships"]:
        yield 2, "Dependency relationships"
        names = {item["id"]: f"{item['name']} {item['version'] or ''}".strip() for item in report["packages"]}
        for parent, child in report["relationships"]:
            yield 0, names[parent] + " → " + names[child]


def markdown(project, report):
    return "\n\n".join(
        ("#" * level + " " if level else "") + re.sub(r"([\\`*_\[\]<>|#])", r"\\\1", text).replace("\n", " ")
        for level, text in report_lines(project, report)
    ) + "\n"


def pdf(project, report):
    target = io.BytesIO()
    styles = getSampleStyleSheet()
    names = {0: "BodyText", 1: "Title", 2: "Heading2", 3: "Heading3"}
    blocks = []
    for level, text in report_lines(project, report):
        blocks.extend((Paragraph(escape(text), styles[names[level]]), Spacer(1, 4)))
    SimpleDocTemplate(target, title="SCA Sentinel report").build(blocks)
    return target.getvalue()
