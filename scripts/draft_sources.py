"""Read local PDF page ranges and reject ambiguous matches in review drafts."""

import re

from pdfminer.high_level import extract_text


def read_pages(path, start, count):
    text = extract_text(path, page_numbers=range(start - 1, start + count - 1))
    return {start + i: " ".join(page.split()) for i, page in enumerate(text.split("\f")) if page.strip()}


def single(pattern, text):
    matches = list(re.finditer(pattern, text, re.I))
    return matches[0] if len(matches) == 1 else None
