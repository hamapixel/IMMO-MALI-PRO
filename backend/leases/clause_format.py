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
        return format_html('<p class="text">{}</p>',value)
    lines=[]
    for line in value[len(PREFIX):].split("\n"):
        if line.startswith("# "):
            lines.append(format_html("<h3>{}</h3>",inline(line[2:])))
        else:
            lines.append(format_html("<p>{}</p>",inline(line) if line else "\u00a0"))
    return format_html_join("", "{}", ((line,) for line in lines))
