"""Small versioned text format. No raw HTML, links, or executable content."""
import re
from django.utils.html import format_html, format_html_join

PREFIX = "#!immo-clauses-v1\n"
TOKEN = re.compile(r"(\*\*[^*\n]+\*\*|__[^_\n]+__)")

def inline(value):
    parts=[]
    for part in TOKEN.split(value):
        if part.startswith("**") and part.endswith("**") and len(part)>4:
            parts.append(format_html("<strong>{}</strong>",part[2:-2]))
        elif part.startswith("__") and part.endswith("__") and len(part)>4:
            parts.append(format_html("<u>{}</u>",part[2:-2]))
        else:
            parts.append(format_html("{}",part))
    return format_html_join("", "{}", ((part,) for part in parts))

def render_clauses(value):
    if not value.startswith(PREFIX):
        # Older templates were pasted from Markdown. Only recognize article headings;
        # keep all other text literal, including any HTML, without changing the snapshot.
        heading = re.compile(r"^\s*\*\*(Article\s+\d+\b[^*\r\n]*?)(?:\*\*)?\s*$", re.IGNORECASE)
        if not any(heading.fullmatch(line) for line in value.splitlines()):
            return format_html('<p class="text">{}</p>',value)
        blocks=[]
        paragraph=[]
        def flush():
            if paragraph:
                blocks.append(format_html('<p class="text">{}</p>',"\n".join(paragraph)))
                paragraph.clear()
        for line in value.splitlines():
            match=heading.fullmatch(line)
            if match:
                flush()
                blocks.append(format_html("<h3>{}</h3>",match.group(1).strip()))
            else:
                paragraph.append(line)
        flush()
        return format_html_join("", "{}", ((block,) for block in blocks))
    lines=[]
    for line in value[len(PREFIX):].split("\n"):
        if line.startswith("# "):
            lines.append(format_html("<h3>{}</h3>",inline(line[2:])))
        else:
            lines.append(format_html("<p>{}</p>",inline(line) if line else "\u00a0"))
    return format_html_join("", "{}", ((line,) for line in lines))
