from sqlalchemy import select

from app.models.results import Dependency, DependencyRelationship, Finding


def save_report(db, analysis, report):
    scan_id = analysis.scan_id
    positions = {package["id"]: index for index, package in enumerate(report["packages"])}
    db.add_all(Dependency(scan_id=scan_id, position=index, data=package)
               for index, package in enumerate(report["packages"]))
    db.add_all(Finding(scan_id=scan_id, position=index, data=item)
               for index, item in enumerate(report["findings"]))
    db.flush()
    db.add_all(DependencyRelationship(scan_id=scan_id, parent=positions[parent], child=positions[child])
               for parent, child in report["relationships"])
    analysis.report = {key: value for key, value in report.items()
                       if key not in {"packages", "findings", "relationships"}}


def load_report(db, analysis):
    summary = analysis.report
    if summary is None or "packages" in summary:
        return summary
    scan_id = analysis.scan_id
    packages = list(db.scalars(select(Dependency.data).where(Dependency.scan_id == scan_id).order_by(Dependency.position)))
    findings = list(db.scalars(select(Finding.data).where(Finding.scan_id == scan_id).order_by(Finding.position)))
    links = db.execute(select(DependencyRelationship.parent, DependencyRelationship.child)
                       .where(DependencyRelationship.scan_id == scan_id)
                       .order_by(DependencyRelationship.parent, DependencyRelationship.child))
    return {**summary, "packages": packages, "findings": findings,
            "relationships": [(packages[parent]["id"], packages[child]["id"]) for parent, child in links]}
