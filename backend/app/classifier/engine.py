import re
from typing import Optional

from app.models import ClipCategory


class ContentClassifier:
    CODE_KEYWORDS = {
        "python", "javascript", "typescript", "java", "go", "rust",
        "function", "class ", "import ", "from ", "def ", "const ",
        "let ", "var ", "return ", "if ", "for ", "while ",
        "public ", "private ", "protected ", "void ", "int ",
        "string", "bool ", "async ", "await ", "=>", "->",
        "#include", "using ", "namespace", "package ", "module ",
    }

    CODE_PATTERNS = [
        r"def\s+\w+\s*\(",
        r"class\s+\w+",
        r"function\s+\w+\s*\(",
        r"(const|let|var)\s+\w+\s*=",
        r"import\s+.*from\s+['\"]",
        r"from\s+\w+\s+import\s+",
        r"public\s+(static\s+)?(void|int|String)",
        r"if\s*\(.+\)\s*\{",
        r"for\s*\(.+;.+;.\+\)\s*\{",
        r"async\s+function",
        r"=>\s*\{",
        r"try\s*\{",
        r"catch\s*\(",
    ]

    URL_PATTERN = re.compile(
        r"https?://[^\s<>\{\}|\\^`\[\]]+", re.IGNORECASE
    )

    EMAIL_PATTERN = re.compile(
        r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"
    )

    PHONE_PATTERN = re.compile(
        r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{4}"
    )

    IP_PATTERN = re.compile(
        r"\b(?:(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\.){3}"
        r"(?:25[0-5]|2[0-4]\d|[01]?\d\d?)\b"
    )

    SENSITIVE_PATTERNS = {
        "api_key": re.compile(
            r"(?i)(api[_-]?key|apikey|secret[_-]?key)\s*[:=]\s*['\"]?[\w\-]{16,}"
        ),
        "password": re.compile(
            r"(?i)(password|passwd|pwd)\s*[:=]\s*['\"]?[^\s'\"]{6,}"
        ),
        "token": re.compile(
            r"(?i)(token|bearer|auth)\s*[:=]\s*['\"]?[\w\-\.]{20,}"
        ),
        "private_key": re.compile(
            r"-----BEGIN (?:RSA |EC |DSA )?PRIVATE KEY-----"
        ),
        "aws_key": re.compile(
            r"(?:AKIA|ABIA|ACCA|ASIA)[0-9A-Z]{16}"
        ),
        "credit_card": re.compile(
            r"\b(?:\d{4}[-\s]?){3}\d{4}\b"
        ),
    }

    def classify(self, content: str, content_type: str) -> list[ClipCategory]:
        if content_type != "text":
            return [ClipCategory.PLAIN_TEXT]

        categories: list[ClipCategory] = []

        if self._is_code(content):
            categories.append(ClipCategory.CODE)

        if self._is_url(content):
            categories.append(ClipCategory.URL)

        if self._is_email(content):
            categories.append(ClipCategory.EMAIL)

        if self._is_phone(content):
            categories.append(ClipCategory.PHONE)

        if self._is_ip(content):
            categories.append(ClipCategory.IP_ADDRESS)

        if self._is_sensitive(content):
            categories.append(ClipCategory.SENSITIVE)

        if not categories:
            categories.append(ClipCategory.PLAIN_TEXT)

        return categories

    def _is_code(self, content: str) -> bool:
        keyword_hits = sum(
            1 for kw in self.CODE_KEYWORDS if kw in content
        )
        if keyword_hits >= 2:
            return True

        pattern_hits = sum(
            1 for p in self.CODE_PATTERNS if re.search(p, content)
        )
        return pattern_hits >= 1

    def _is_url(self, content: str) -> bool:
        return bool(self.URL_PATTERN.search(content))

    def _is_email(self, content: str) -> bool:
        return bool(self.EMAIL_PATTERN.search(content))

    def _is_phone(self, content: str) -> bool:
        return bool(self.PHONE_PATTERN.search(content))

    def _is_ip(self, content: str) -> bool:
        return bool(self.IP_PATTERN.search(content))

    def _is_sensitive(self, content: str) -> bool:
        for name, pattern in self.SENSITIVE_PATTERNS.items():
            if pattern.search(content):
                return True
        return False

    def extract_metadata(self, content: str, content_type: str) -> dict:
        metadata: dict = {}
        if content_type != "text":
            metadata["length"] = len(content)
            return metadata

        metadata["length"] = len(content)
        metadata["line_count"] = content.count("\n") + 1
        metadata["word_count"] = len(content.split())

        urls = self.URL_PATTERN.findall(content)
        if urls:
            metadata["urls"] = urls[:10]

        emails = self.EMAIL_PATTERN.findall(content)
        if emails:
            metadata["emails"] = emails[:10]

        ips = self.IP_PATTERN.findall(content)
        if ips:
            metadata["ip_addresses"] = ips[:10]

        return metadata


classifier = ContentClassifier()
