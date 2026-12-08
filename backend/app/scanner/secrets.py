import re

from app.scanner.findings import finding

PATTERNS = (
    ("Private key", re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b")),
    ("AWS access key ID", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("Cloud secret access key", re.compile(r"(?i)\b(?:aws_secret_access_key|azure_client_secret)\s*[:=]\s*['\"]?[A-Za-z0-9_./+=@-]{20,}")),
    ("Slack token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{15,}\b")),
    ("Credential in connection URL", re.compile(r"(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^:\s]+:[^@\s]+@")),
    ("Hardcoded credential", re.compile(r"(?i)\b(?:api[_-]?key|client[_-]?secret|password|access[_-]?token)\s*[:=]\s*['\"][A-Za-z0-9_./+!=@#-]{10,}['\"]")),
)


def scan(files):
    for path, content in files.items():
        private_env = path.rsplit("/", 1)[-1] == ".env"
        if private_env:
            yield finding("Secret", "Environment file committed", "medium", path,
                          "Keep local environment files out of version control and commit an example with placeholders.",
                          impact="Local configuration may contain credentials.", confidence=.6)
        for title, pattern in PATTERNS:
            match = pattern.search(content)
            if match:
                yield finding("Secret", title, "high", path,
                              "Verify the credential, revoke or rotate it, and store its replacement in a secret manager.",
                              impact="Exposed credentials may grant access to connected services.",
                              line=content.count("\n", 0, match.start()) + 1, exposure=.85,
                              confidence=.65 if title == "Hardcoded credential" else .95)
