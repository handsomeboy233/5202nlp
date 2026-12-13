"""Task-scoped, self-contained HTML slide export for one agent workspace.

The generic file tools remain strictly ``.md``/``.txt``.  This module is the
single narrow exception for a task that is explicitly enabled for HTML slides.
Markdown is rendered with the standard library only; every source character is
HTML-escaped and there is no raw HTML, external asset or remote fetch support.
"""

from __future__ import annotations

import hashlib
import html
import os
import re
import uuid
from pathlib import Path, PurePosixPath

from nlp_agents.workspace import Workspace, WorkspaceError

DEFAULT_MAX_SOURCE_BYTES = 128 * 1024
DEFAULT_MAX_SLIDES = 100
DEFAULT_MAX_OUTPUT_BYTES = 512 * 1024
MAX_TITLE_LENGTH = 200
HTML_SLIDES_TOOL = "render_html_slides"
_HTML_SUFFIX = ".html"
_SLIDE_BREAK_RE = re.compile(r"^\s*---\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_BULLET_RE = re.compile(r"^\s*[-*+]\s+(.+?)\s*$")
_WINDOWS_DRIVE_RE = re.compile(r"[A-Za-z]:")


class SlidesError(ValueError):
    """A rejected HTML slide export with a stable machine-readable code."""

    def __init__(self, message: str, code: str = "slides_error"):
        super().__init__(message)
        self.code = code


def _validate_title(title: object) -> str:
    if not isinstance(title, str) or not title.strip():
        raise SlidesError("title must be a non-empty string", "invalid_title")
    value = title.strip()
    if len(value) > MAX_TITLE_LENGTH:
        raise SlidesError(f"title exceeds {MAX_TITLE_LENGTH} characters", "invalid_title")
    return value


def _check_relative_path(raw_path: object, suffix: str) -> PurePosixPath:
    if not isinstance(raw_path, str) or not raw_path:
        raise SlidesError("path must be a non-empty string", "invalid_path")
    if "\x00" in raw_path or "\\" in raw_path:
        raise SlidesError("path contains unsupported characters", "invalid_path")
    path = PurePosixPath(raw_path)
    if path.is_absolute() or raw_path.startswith("/") or _WINDOWS_DRIVE_RE.match(raw_path):
        raise SlidesError("Absolute paths are not allowed", "absolute_path")
    parts = raw_path.split("/")
    if any(part in {"", ".", ".."} for part in parts):
        raise SlidesError("Path traversal is not allowed", "path_escape")
    if path.parts != tuple(parts):
        raise SlidesError("Path is not a normalized relative path", "invalid_path")
    if any(part.startswith(".") for part in parts):
        raise SlidesError("Hidden paths are not allowed", "hidden_path")
    if path.suffix.lower() != suffix:
        raise SlidesError(f"Only {suffix} files are allowed here", "invalid_suffix")
    return path


def _output_target(workspace: Workspace, relative: PurePosixPath) -> Path:
    current = workspace.agent_dir
    for part in relative.parts:
        current = current / part
        if current.is_symlink():
            raise SlidesError("Output path must not contain symlinks", "symlink_escape")
    try:
        resolved = current.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise SlidesError("Output path cannot be resolved", "invalid_path") from exc
    if not resolved.is_relative_to(workspace.agent_dir):
        raise SlidesError("Output path escapes the agent workspace", "path_escape")
    if resolved.suffix.lower() != _HTML_SUFFIX:
        raise SlidesError("Only .html output is allowed here", "invalid_suffix")
    if resolved.exists() and not resolved.is_file():
        raise SlidesError("Output path is not a regular file", "not_a_file")
    return resolved


def _slide_chunks(text: str) -> list[list[str]]:
    chunks: list[list[str]] = [[]]
    for line in text.splitlines():
        if _SLIDE_BREAK_RE.match(line):
            chunks.append([])
        else:
            chunks[-1].append(line)
    # Explicit separators may leave blank edge slides; they are not content.
    meaningful = [chunk for chunk in chunks if any(line.strip() for line in chunk)]
    return meaningful


def _render_lines(lines: list[str]) -> str:
    output: list[str] = []
    paragraph: list[str] = []
    bullet_items: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            output.append(f"<p>{' '.join(html.escape(line.strip()) for line in paragraph)}</p>")
            paragraph.clear()

    def flush_bullets() -> None:
        if bullet_items:
            items = "".join(f"<li>{html.escape(item)}</li>" for item in bullet_items)
            output.append(f"<ul>{items}</ul>")
            bullet_items.clear()

    for line in lines:
        if not line.strip():
            flush_paragraph()
            flush_bullets()
            continue
        heading = _HEADING_RE.match(line)
        if heading is not None:
            flush_paragraph()
            flush_bullets()
            level = len(heading.group(1))
            output.append(f"<h{level}>{html.escape(heading.group(2).strip())}</h{level}>")
            continue
        bullet = _BULLET_RE.match(line)
        if bullet is not None:
            flush_paragraph()
            bullet_items.append(bullet.group(1).strip())
            continue
        flush_bullets()
        paragraph.append(line)
    flush_paragraph()
    flush_bullets()
    if not output:
        output.append("<p></p>")
    return "\n".join(output)


# Shared by new decks and the local presentation view of frozen HTML.
RESPONSIVE_SLIDE_STYLE = """main { overflow-wrap: anywhere; }
.controls { flex-wrap: wrap; }
@media (max-width: 480px) {
  body { padding: 1rem 0.75rem 2rem; }
  .slide { padding: 1rem; }
  .slide ul { padding-left: 1.125rem; }
  .controls button { padding: 0.5rem 0.75rem; }
}"""


_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{
  margin: 0; padding: 2rem 1rem 4rem; background: #f4f5f7; color: #1f2933;
  font-family: system-ui, -apple-system, "Segoe UI", sans-serif; line-height: 1.5;
}}
main {{ max-width: 960px; margin: 0 auto; }}
.deck-title {{ font-size: 1.4rem; margin: 0 0 1rem; }}
.slide {{
  background: #fff; border: 1px solid #d8dee6; border-radius: 12px;
  padding: 2rem; margin: 0 0 1.5rem; min-height: 18rem;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.06);
}}
body.js .slide {{ display: none; }}
body.js .slide.active {{ display: block; }}
.slide h1, .slide h2, .slide h3, .slide h4, .slide h5, .slide h6 {{
  margin: 0 0 0.75rem; line-height: 1.25;
}}
.slide p {{ margin: 0 0 0.75rem; }}
.slide ul {{ margin: 0 0 0.75rem; padding-left: 1.5rem; }}
.controls {{
  display: none; align-items: center; gap: 0.75rem; margin: 0 0 1rem;
}}
body.js .controls {{ display: flex; }}
.controls button {{
  border: 1px solid #9aa5b1; background: #fff; color: #1f2933;
  border-radius: 8px; padding: 0.5rem 1rem; font: inherit; cursor: pointer;
}}
.controls button:disabled {{ opacity: 0.45; cursor: default; }}
.slide-count {{ margin-left: auto; font-variant-numeric: tabular-nums; }}
.noscript-note {{ margin: 0 0 1rem; padding: 0.75rem; background: #fff8e1; }}
{responsive}
</style>
</head>
<body>
<noscript><p class="noscript-note">JavaScript is disabled; all slides are shown below.</p></noscript>
<main>
<h1 class="deck-title">{title}</h1>
<div class="controls" aria-label="Slide controls">
<button type="button" id="prev" aria-label="Previous slide">Previous</button>
<button type="button" id="next" aria-label="Next slide">Next</button>
<span class="slide-count" id="slide-count" aria-live="polite"></span>
</div>
{slides}
</main>
<script>
(function () {{
  document.body.classList.add('js');
  var slides = Array.prototype.slice.call(document.querySelectorAll('.slide'));
  var counter = document.getElementById('slide-count');
  var previous = document.getElementById('prev');
  var next = document.getElementById('next');
  var index = 0;
  function show(target) {{
    index = Math.max(0, Math.min(slides.length - 1, target));
    slides.forEach(function (slide, position) {{
      slide.classList.toggle('active', position === index);
    }});
    counter.textContent = (index + 1) + ' / ' + slides.length;
    previous.disabled = index === 0;
    next.disabled = index === slides.length - 1;
  }}
  previous.addEventListener('click', function () {{ show(index - 1); }});
  next.addEventListener('click', function () {{ show(index + 1); }});
  document.addEventListener('keydown', function (event) {{
    if (event.key === 'ArrowLeft') {{ show(index - 1); }}
    if (event.key === 'ArrowRight') {{ show(index + 1); }}
  }});
  show(0);
}})();
</script>
</body>
</html>
"""


def build_slides_html(
    source_text: str,
    title: str,
    *,
    max_slides: int = DEFAULT_MAX_SLIDES,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> tuple[str, int]:
    """Render escaped Markdown slides without any filesystem access."""
    title = _validate_title(title)
    if not isinstance(source_text, str):
        raise SlidesError("Source must be UTF-8 text", "invalid_content")
    if not isinstance(max_slides, int) or isinstance(max_slides, bool) or max_slides < 1:
        raise SlidesError("max_slides must be a positive integer", "invalid_limit")
    if (
        not isinstance(max_output_bytes, int)
        or isinstance(max_output_bytes, bool)
        or max_output_bytes < 1
    ):
        raise SlidesError("max_output_bytes must be a positive integer", "invalid_limit")
    chunks = _slide_chunks(source_text)
    if not chunks:
        raise SlidesError("Source contains no non-empty slides", "empty_source")
    if len(chunks) > max_slides:
        raise SlidesError(f"Source has more than {max_slides} slides", "too_many_slides")

    sections: list[str] = []
    for number, chunk in enumerate(chunks, start=1):
        body = _render_lines(chunk)
        sections.append(
            f'<section class="slide" data-slide="{number}" aria-label="Slide {number}">\n'
            f"{body}\n</section>"
        )
    document = _TEMPLATE.format(
        title=html.escape(title), slides="\n".join(sections), responsive=RESPONSIVE_SLIDE_STYLE
    )
    encoded = document.encode("utf-8")
    if len(encoded) > max_output_bytes:
        raise SlidesError(f"HTML output exceeds {max_output_bytes} bytes", "output_too_large")
    return document, len(chunks)


def render_slides(
    workspace: Workspace,
    source_path: str,
    output_path: str,
    title: str,
    *,
    task_id: str,
    agent_id: str,
    max_source_bytes: int = DEFAULT_MAX_SOURCE_BYTES,
    max_slides: int = DEFAULT_MAX_SLIDES,
    max_output_bytes: int = DEFAULT_MAX_OUTPUT_BYTES,
) -> dict:
    """Render one standalone HTML slide artifact inside the owning workspace.

    Success is returned only after the written file is re-read and its size and
    SHA-256 match the generated document.
    """
    if not isinstance(workspace, Workspace):
        raise SlidesError("A workspace is required", "workspace_unavailable")
    if not isinstance(task_id, str) or not task_id:
        raise SlidesError("task_id is required", "invalid_task")
    if not isinstance(agent_id, str) or not agent_id:
        raise SlidesError("agent_id is required", "invalid_agent")
    if agent_id != workspace.agent_id:
        raise SlidesError("Agent does not own this workspace", "agent_mismatch")
    if (
        not isinstance(max_source_bytes, int)
        or isinstance(max_source_bytes, bool)
        or max_source_bytes < 1
    ):
        raise SlidesError("max_source_bytes must be a positive integer", "invalid_limit")

    source_suffix = Path(str(source_path)).suffix.lower()
    if source_suffix not in {".md", ".txt"}:
        raise SlidesError("Source must be an .md or .txt file", "invalid_suffix")
    source_relative = _check_relative_path(source_path, source_suffix)
    current = workspace.agent_dir
    for part in source_relative.parts:
        current = current / part
        if current.is_symlink():
            raise SlidesError("Source path must not contain symlinks", "symlink_escape")
    try:
        source = workspace.read_text(source_relative.as_posix())
    except WorkspaceError as exc:
        raise SlidesError(str(exc), exc.code) from exc
    encoded_source = source["content"].encode("utf-8")
    if len(encoded_source) > max_source_bytes:
        raise SlidesError(f"Source exceeds {max_source_bytes} bytes", "source_too_large")

    output_relative = _check_relative_path(output_path, _HTML_SUFFIX)
    target = _output_target(workspace, output_relative)
    document, slide_count = build_slides_html(
        source["content"],
        title,
        max_slides=max_slides,
        max_output_bytes=max_output_bytes,
    )
    data = document.encode("utf-8")
    digest = hashlib.sha256(data).hexdigest()

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        with temporary.open("wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    except OSError as exc:
        raise SlidesError(f"Cannot write HTML output: {exc}", "io_error") from exc
    finally:
        try:
            if "temporary" in locals() and temporary.exists():
                temporary.unlink()
        except OSError:
            pass

    try:
        actual = target.read_bytes()
    except OSError as exc:
        raise SlidesError("Written HTML could not be verified", "io_error") from exc
    actual_digest = hashlib.sha256(actual).hexdigest()
    if not target.is_file() or len(actual) != len(data) or actual_digest != digest:
        raise SlidesError("Written HTML did not match the generated content", "verification_failed")
    if len(actual) > max_output_bytes:
        raise SlidesError(f"HTML output exceeds {max_output_bytes} bytes", "output_too_large")

    return {
        "status": "ok",
        "path": output_relative.as_posix(),
        "source_path": source_relative.as_posix(),
        "size_bytes": len(actual),
        "sha256": actual_digest,
        "slides": slide_count,
        "task_id": task_id,
        "agent_id": agent_id,
        "title": _validate_title(title),
    }


# A descriptive alias for callers/tests that use the tool name as the verb.
render_html_slides = render_slides


def slides_tool_definition() -> dict:
    """Provider-facing definition injected only for an enabled active task."""
    return {
        "type": "function",
        "function": {
            "name": HTML_SLIDES_TOOL,
            "description": (
                "Render a .md/.txt source from this agent workspace into one standalone "
                "HTML slide artifact. Slides are separated by explicit '---' lines. "
                "Only available when the active task is explicitly HTML-enabled."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "source_path": {
                        "type": "string",
                        "description": "Relative .md or .txt source path in this workspace.",
                    },
                    "output_path": {
                        "type": "string",
                        "description": "Relative .html output path in this workspace.",
                    },
                    "title": {
                        "type": "string",
                        "description": "Deck title shown on the page and in the browser tab.",
                    },
                },
                "required": ["source_path", "output_path", "title"],
                "additionalProperties": False,
            },
        },
    }


__all__ = [
    "DEFAULT_MAX_OUTPUT_BYTES",
    "DEFAULT_MAX_SLIDES",
    "DEFAULT_MAX_SOURCE_BYTES",
    "HTML_SLIDES_TOOL",
    "SlidesError",
    "build_slides_html",
    "render_html_slides",
    "render_slides",
    "slides_tool_definition",
]
