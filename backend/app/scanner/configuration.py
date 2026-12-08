import posixpath
import re

import yaml

from app.scanner.findings import finding


def docker(files):
    for path, content in files.items():
        name = posixpath.basename(path)
        if name == "Dockerfile" or name.startswith("Dockerfile."):
            instructions = [(index, line.strip()) for index, line in enumerate(content.splitlines(), 1)
                            if line.strip() and not line.lstrip().startswith("#")]
            stage = []
            for number, line in instructions:
                parts = line.split(maxsplit=1)
                command = parts[0]
                value = parts[1] if len(parts) > 1 else ''
                command, value = command.upper(), value.strip()
                if command == "FROM":
                    stage = []
                    image = next((part for part in value.split() if not part.startswith("--")), "")
                    if image and image != "scratch" and "@sha256:" not in image:
                        yield finding("Container", "Base image is not pinned by digest", "medium", path,
                                      "Pin a reviewed base image by digest and update it regularly.",
                                      impact="A mutable base image can change between builds.", line=number)
                stage.append((command, value))
                if command == "EXPOSE" and any(port.split("/")[0] in {"22", "2375", "3306", "5432", "6379"}
                                               for port in value.split()):
                    yield finding("Container", "Sensitive service port declared", "low", path,
                                  "Confirm this port is needed and restrict access at deployment.",
                                  impact="The deployment may expose an administrative or data service.", line=number)
                if command == "RUN" and re.search(r"\bchmod\s+(?:-\w+\s+)*[0-7]*[2367][0-7]*[2367]\b", value):
                    yield finding("Container", "Broad file permissions", "medium", path,
                                  "Grant write permissions only to the intended user or group.",
                                  impact="Other container users may be able to modify application files.", line=number)
            users = [value for command, value in stage if command == "USER"]
            if stage and (not users or users[-1].split(":")[0] in {"root", "0"}):
                yield finding("Container", "Final stage has no explicit non-root user", "medium", path,
                              "Create an unprivileged runtime user and set USER in the final stage.",
                              impact="The application may run with root privileges.")
        if re.fullmatch(r"(?:.*/)?(?:compose|docker-compose)(?:\.[^.\/]+)?\.ya?ml", path):
            for number, line in enumerate(content.splitlines(), 1):
                if re.match(r"\s*privileged:\s*(?:true|yes)\b", line, re.I):
                    yield finding("Container", "Privileged service", "high", path,
                                  "Disable privileged mode and grant only required capabilities.",
                                  impact="A privileged container has broader access to the host.", line=number, exposure=.8)


def workflows(files):
    for path, content in files.items():
        if not re.search(r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$", path):
            continue
        if len(content) > 300_000 or any(isinstance(token, (yaml.AliasToken, yaml.AnchorToken))
                                         for token in yaml.scan(content)):
            raise ValueError("Workflow exceeds YAML analysis limits.")
        document = yaml.load(content, Loader=yaml.BaseLoader)
        if not isinstance(document, dict):
            continue
        scopes = [document]
        jobs = document.get("jobs") or {}
        scopes.extend(job for job in jobs.values() if isinstance(job, dict))
        triggers = document.get("on", [])
        for scope in scopes:
            permissions = scope.get("permissions", {})
            if permissions == "write-all" or isinstance(permissions, dict) and "write" in permissions.values():
                yield finding("CI/CD", "Workflow grants write permissions", "medium", path,
                              "Use read-only permissions by default and scope required writes to individual jobs.",
                              impact="A compromised job can modify repository resources.")
            for step in scope.get("steps") or []:
                if not isinstance(step, dict):
                    continue
                action = step.get("uses", "")
                command = step.get("run", "")
                if isinstance(action, str) and "@" in action and not re.fullmatch(r"[a-fA-F0-9]{40}", action.rsplit("@", 1)[1]):
                    yield finding("CI/CD", "Third-party action uses a mutable ref", "medium", path,
                                  "Pin the action to a reviewed full commit SHA.",
                                  impact="The workflow can execute changed action code without a repository change.")
                if isinstance(command, str) and re.search(r"\$\{\{\s*(?:github\.event\.|inputs\.)", command):
                    yield finding("CI/CD", "Event data is interpolated into a shell step", "high", path,
                                  "Pass event data via environment variables and quote it when using it.",
                                  impact="Untrusted event data can affect shell execution.", exposure=.75)
                if isinstance(command, str) and re.search(r"\b(?:echo|printenv)\b[^\n]*\$\{\{\s*secrets\.", command):
                    yield finding("CI/CD", "Shell step prints a secret expression", "high", path,
                                  "Remove secret values from command output.",
                                  impact="Workflow logs may expose credentials.", exposure=.75)
        if isinstance(triggers, (str, list, dict)) and "pull_request_target" in triggers:
            yield finding("CI/CD", "Workflow runs with pull request target context", "medium", path,
                          "Keep this workflow read-only and avoid executing pull-request head code.",
                          impact="Handling untrusted contributions in a privileged context increases exposure.")
