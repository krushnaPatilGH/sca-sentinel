def finding(category, title, severity, path, remediation, *, impact, line=None,
            dependency=None, confidence=0.9, exploitability=0.3, reachability=0.3, exposure=0.3, **details):
    severity_factor = {"critical": 1, "high": .75, "medium": .5, "low": .25}
    score = round(100 * (.45 * severity_factor[severity] + .20 * exploitability
                         + .15 * reachability + .10 * exposure + .10 * confidence))
    priority = "critical" if score >= 85 else "high" if score >= 65 else "medium" if score >= 40 else "low"
    return {
        "category": category, "title": title, "severity": severity, "priority": priority, "score": score,
        "path": path, "line": line, "dependency": dependency, "impact": impact, "remediation": remediation,
        "factors": {"exploitability": exploitability, "reachability": reachability,
                    "exposure": exposure, "confidence": confidence}, **details,
    }
