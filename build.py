#!/usr/bin/env python3
"""Build script for Blogger theme and pages.

Combines template.xml, routes.py, seo.py, global/ assets, and route-scoped
pages/ HTML/CSS/tags/JS into validated Blogger artifacts under output/ without
modifying template.xml.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import html
import json
import os
import re
import sys
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from routes import Route, RouteError, discover_routes, render_conditional
from seo import RESERVED_DYNAMIC_TOKENS, SeoError, build_seo_by_route


ROOT = Path(__file__).resolve().parent
GLOBAL_DIR = ROOT / "global"
PAGES_DIR = ROOT / "pages"
TEMPLATE_FILE = ROOT / "template.xml"
ICONS_FILE = GLOBAL_DIR / "icons.svg"
CONFIG_FILE = GLOBAL_DIR / "config.json"
SEO_CONFIG_FILE = GLOBAL_DIR / "seo.json"
CONFIG_FILES = (CONFIG_FILE, SEO_CONFIG_FILE)
OUTPUT_DIR = ROOT / "output"
FINAL_XML = OUTPUT_DIR / "theme.xml"

GLOBAL_CSS_FILE = Path("global/global.css")
GLOBAL_TAGS_FILE = Path("global/tags.html")
GLOBAL_HEAD_JS_FILE = Path("global/head.js")
GLOBAL_BODY_JS_FILE = Path("global/body.js")
LEGACY_GLOBAL_JS_FILE = Path("global/global.js")
HOME_HTML_FILE = Path("pages/home/home.html")

OPTIONAL_CONFIG_KEYS = frozenset({"OG_IMAGE_URL", "OG_IMAGE_ALT", "HOMEPAGE_LOGO_URL"})

GLOBAL_TAGS_MARKER = "<!-- {{GLOBAL_TAGS}} -->"
GLOBAL_HEAD_JS_MARKER = "<!-- {{GLOBAL_HEAD_JS}} -->"
GLOBAL_CSS_MARKER = "/* {{GLOBAL_CSS}} */"
ROUTE_HEAD_MARKER = "<!-- {{ROUTE_HEAD}} -->"
SVG_MARKER = "<!-- {{SVG_SPRITE}} -->"
HOME_HTML_MARKER = "<!-- {{HOME_HTML}} -->"
GLOBAL_BODY_JS_MARKER = "<!-- {{GLOBAL_BODY_JS}} -->"
ROUTE_BODY_JS_MARKER = "<!-- {{ROUTE_BODY_JS}} -->"

RESERVED_PAGE_DIRS = frozenset({"home"})
REQUIRED_ROOT_IDS: dict[str, str] = {}


class BuildError(Exception):
    """Raised when a source file or template validation check fails."""


@dataclass(frozen=True)
class BuildArtifact:
    """A validated generated file, ready to be written to the output directory."""

    path: Path
    content: str


@dataclass(frozen=True)
class ArtifactResult:
    """A generated artifact with its pre-write status and displayed size."""

    artifact: BuildArtifact
    status: str
    size_bytes: int


ANSI_RESET = "\033[0m"
ANSI_LIGHT_GREY = "\033[37m"
ANSI_DARK_GREY = "\033[90m"
ANSI_GREEN = "\033[32m"
ANSI_ORANGE = "\033[38;5;208m"
ANSI_RED = "\033[31m"


def read_text(path: Path) -> str:
    if not path.is_file():
        raise BuildError(f"Missing required source file: {path.relative_to(ROOT)}")
    return path.read_text(encoding="utf-8")


def validate_cdata_safe(content: str, label: str) -> None:
    if "]]>" in content:
        raise BuildError(f"{label} contains ']]>', which would break XML CDATA blocks.")


def indent_lines(text: str, prefix: str) -> str:
    lines = text.strip("\n").splitlines()
    return "\n".join(f"{prefix}{line}" if line else "" for line in lines)


def inject_marker(template: str, marker: str, content: str, label: str) -> str:
    pattern = re.compile(rf"^(?P<indent>[ \t]*){re.escape(marker)}[ \t]*$", re.MULTILINE)
    matches = list(pattern.finditer(template))
    if not matches:
        if marker not in template:
            raise BuildError(f"Placeholder {marker!r} not found in {TEMPLATE_FILE.name} (needed for {label}).")
        if template.count(marker) != 1:
            raise BuildError(f"Placeholder {marker!r} appears multiple times in {TEMPLATE_FILE.name}.")
        return template.replace(marker, content.strip("\n"), 1)

    if len(matches) != 1:
        raise BuildError(f"Placeholder {marker!r} appears multiple times in {TEMPLATE_FILE.name}.")

    match = matches[0]
    stripped = content.strip("\n")
    if not stripped:
        # Remove the whole placeholder line (and one trailing newline if present) so no blank gap remains.
        end = match.end()
        if end < len(template) and template[end : end + 1] == "\n":
            end += 1
        return template[: match.start()] + template[end:]

    indented = indent_lines(stripped, match.group("indent"))
    return template[: match.start()] + indented + template[match.end() :]


def extract_svg_symbol_ids(svg_text: str) -> set[str]:
    icons_rel = ICONS_FILE.relative_to(ROOT).as_posix()
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError as exc:
        raise BuildError(f"{icons_rel} is not valid XML: {exc}") from exc

    ids: set[str] = set()
    for elem in root.iter():
        if elem.tag.endswith("symbol"):
            sym_id = elem.attrib.get("id", "").strip()
            if sym_id:
                ids.add(sym_id)
    if not ids:
        raise BuildError(f"{icons_rel} defines no <symbol id='...'> elements.")
    return ids


def validate_icon_refs(text: str, label: str, available_ids: set[str]) -> None:
    refs = re.findall(r"""<use\b[^>]*\bhref=['"]#([a-zA-Z0-9_-]+)['"]""", text)
    missing = sorted({ref for ref in refs if ref not in available_ids})
    if missing:
        raise BuildError(f"{label} references unknown SVG symbol(s): {', '.join(missing)}")


def load_global_config(config_paths: tuple[Path, ...]) -> dict[str, str]:
    config: dict[str, str] = {}
    sources: dict[str, str] = {}

    for config_path in config_paths:
        raw = read_text(config_path)
        rel_posix = config_path.relative_to(ROOT).as_posix()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise BuildError(f"{rel_posix} is not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise BuildError(f"{rel_posix} must contain a JSON object.")
        for key, val in data.items():
            if not isinstance(key, str) or not isinstance(val, str):
                raise BuildError(f"{rel_posix} entries must be string key/value pairs.")
            if key in config:
                raise BuildError(f"Duplicate config key {key!r} in {rel_posix} (already defined in {sources[key]}).")
            config[key] = val
            sources[key] = rel_posix

    if not config.get("SEP", "").strip():
        config["SEP"] = "|"
        sources["SEP"] = "default"
    for key in ("DEFAULT_TITLE", "DEFAULT_DESCRIPTION", "HOMEPAGE_TITLE"):
        if not config.get(key, "").strip():
            source = sources.get(key, "global/seo.json")
            raise BuildError(f"{source}: {key} must not be missing or empty.")

    ref_pattern = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")

    def _resolve_value(target_key: str, stack: set[str]) -> str:
        if target_key in stack:
            raise BuildError(f"Circular config reference involving {target_key!r} in {sources[target_key]}.")
        stack.add(target_key)
        resolved = ref_pattern.sub(
            lambda m: _resolve_ref(m.group(1), stack, sources[target_key]),
            config[target_key],
        )
        stack.remove(target_key)
        config[target_key] = resolved
        return resolved

    def _resolve_ref(ref_key: str, stack: set[str], origin: str) -> str:
        if ref_key in RESERVED_DYNAMIC_TOKENS:
            return f"{{{{{ref_key}}}}}"
        if ref_key not in config:
            raise BuildError(f"{origin} references missing config variable: '{{{{{ref_key}}}}}'")
        if ref_key == "TAGLINE" and not config[ref_key].strip():
            raise BuildError(f"{origin} references TAGLINE, but TAGLINE is empty.")
        return _resolve_value(ref_key, stack)

    for key in list(config):
        _resolve_value(key, set())

    return config


def build_config_href(key: str, val: str, config: dict[str, str], allow_raw: bool = False) -> str | None:
    if key.startswith("EMAIL"):
        return f"mailto:{val}"
    if key.startswith("PHONE"):
        digits = re.sub(r"\D", "", val)
        if not digits:
            return "#"
        prefix = "+" if val.startswith("+") else ""
        return f"tel:{prefix}{digits}"
    if key.startswith("WHATSAPP"):
        digits = re.sub(r"\D", "", val)
        if not digits:
            raise BuildError(f"Config variable {key!r} must contain at least one digit for a WhatsApp link.")
        return f"https://wa.me/{digits}"
    return val if allow_raw else None


def is_valid_http_url(val: str) -> bool:
    if not val or any(ch.isspace() for ch in val):
        return False
    parsed = urlparse(val)
    host = parsed.hostname
    return (
        parsed.scheme.lower() in {"http", "https"}
        and bool(parsed.netloc)
        and bool(host)
        and ("." in host or host == "localhost")
    )


def hydrate_config_tokens(html_text: str, label: str, config: dict[str, str]) -> str:
    pattern = re.compile(r"\{\{(?:(href):)?([A-Za-z0-9_]+)\}\}")

    def _replace(match: re.Match[str]) -> str:
        mode = match.group(1)
        key = match.group(2)

        if key not in config:
            if key not in OPTIONAL_CONFIG_KEYS:
                raise BuildError(f"{label} references missing or empty config variable: {match.group(0)!r}")
            val = ""
        else:
            val = config[key].strip()
            if not val and key not in OPTIONAL_CONFIG_KEYS:
                raise BuildError(f"{label} references missing or empty config variable: {match.group(0)!r}")

        if key == "HOMEPAGE_LOGO_URL" and val and not is_valid_http_url(val):
            val = ""

        if mode == "href":
            href_val = build_config_href(key, val, config, allow_raw=True)
            return html.escape(href_val or "", quote=True)

        return html.escape(val, quote=True)

    result = pattern.sub(_replace, html_text)
    leftover = re.findall(r"\{\{[^}]+\}\}", result)
    if leftover:
        raise BuildError(f"{label} contains invalid or unresolved placeholder(s): {', '.join(sorted(set(leftover)))}")
    return result


def discover_standalone_pages() -> list[Path]:
    """Return sorted standalone page directories under pages/."""
    if not PAGES_DIR.is_dir():
        raise BuildError("Missing required pages directory: pages")

    pages: list[Path] = []
    for entry in sorted(PAGES_DIR.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        if entry.name.startswith(".") or entry.name.startswith("__"):
            continue
        if entry.name in RESERVED_PAGE_DIRS:
            continue
        pages.append(entry)
    return pages


def reject_legacy_js(page_dirs: list[Path]) -> None:
    """Fail immediately if deprecated global.js or <name>.js files exist."""
    legacy_paths: list[tuple[Path, str]] = [
        (ROOT / LEGACY_GLOBAL_JS_FILE, "global"),
    ]
    home_legacy = PAGES_DIR / "home" / "home.js"
    legacy_paths.append((home_legacy, "pages/home"))
    for page_dir in page_dirs:
        legacy_paths.append((page_dir / f"{page_dir.name}.js", f"pages/{page_dir.name}"))

    for path, target_dir in legacy_paths:
        if path.is_file():
            rel_posix = path.relative_to(ROOT).as_posix()
            raise BuildError(
                f"{rel_posix} is no longer supported; move it to {target_dir}/head.js or {target_dir}/body.js."
            )


def build_css_block(rel_path: Path) -> str:
    content = read_text(ROOT / rel_path).strip("\n")
    validate_cdata_safe(content, rel_path.as_posix())
    return content


def validate_xml_fragment(xml_fragment: str, label: str) -> None:
    """Validate an XML fragment using the same namespaces as template.xml."""
    wrapped = (
        "<head xmlns='http://www.w3.org/1999/xhtml' "
        "xmlns:b='http://www.google.com/2005/gml/b' "
        "xmlns:data='http://www.google.com/2005/gml/data' "
        "xmlns:expr='http://www.google.com/2005/gml/expr'>"
        f"{xml_fragment}</head>"
    )
    try:
        ET.fromstring(wrapped)
    except ET.ParseError as exc:
        raise BuildError(f"{label} is not valid XML: {exc}") from exc


def build_tags_block(rel_path: Path, config: dict[str, str], available_ids: set[str]) -> str:
    """Load, hydrate, and XML-validate an optional tags.html file."""
    path = ROOT / rel_path
    if not path.is_file():
        return ""
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return ""
    rel_posix = rel_path.as_posix()
    validate_icon_refs(raw, rel_posix, available_ids)
    hydrated = hydrate_config_tokens(raw, rel_posix, config)
    validate_xml_fragment(hydrated, rel_posix)
    return f"<!-- {rel_posix} -->\n{hydrated.strip(chr(10))}"


def build_style_block(rel_path: Path) -> str:
    """Wrap an optional CSS file in a CDATA-safe <style> block."""
    path = ROOT / rel_path
    if not path.is_file():
        return ""
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return ""
    rel_posix = rel_path.as_posix()
    validate_cdata_safe(raw, rel_posix)
    css_body = raw.strip("\n")
    return "\n".join(
        [
            f"<!-- {rel_posix} -->",
            "<style type='text/css'>",
            "/*<![CDATA[*/",
            css_body,
            "/*]]>*/",
            "</style>",
        ]
    )


def build_script_block(rel_path: Path, available_ids: set[str]) -> str:
    """Wrap an optional standalone JS file in a CDATA-safe <script> block."""
    path = ROOT / rel_path
    if not path.is_file():
        return ""
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return ""
    rel_posix = rel_path.as_posix()
    validate_cdata_safe(raw, rel_posix)
    validate_icon_refs(raw, rel_posix, available_ids)
    js_body = raw.strip("\n")
    return "\n".join(
        [
            f"<!-- {rel_posix} -->",
            "<script type='text/javascript'>",
            "//<![CDATA[",
            js_body,
            "//]]>",
            "</script>",
        ]
    )


def join_blocks(*blocks: str) -> str:
    return "\n\n".join(block for block in blocks if block.strip())


def validate_final_xml(xml_text: str) -> None:
    leftover = re.findall(r"\{\{[^}]+\}\}", xml_text)
    if leftover:
        raise BuildError(f"Unresolved template placeholder(s) in {FINAL_XML.name}: {', '.join(sorted(set(leftover)))}")
    try:
        ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise BuildError(f"Generated {FINAL_XML.name} is not valid XML: {exc}") from exc


def write_utf8(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = content.rstrip("\n") + "\n"
    path.write_text(normalized, encoding="utf-8", newline="\n")


def colorize(text: str, color: str, enabled: bool) -> str:
    return f"{color}{text}{ANSI_RESET}" if enabled else text


def terminal_color_enabled(stream: object) -> bool:
    return (
        bool(getattr(stream, "isatty", lambda: False)())
        and "NO_COLOR" not in os.environ
        and os.environ.get("TERM") != "dumb"
    )


def classify_artifact(artifact: BuildArtifact) -> ArtifactResult:
    """Compare generated content with the previous output before it is replaced."""
    normalized = artifact.content.rstrip("\n") + "\n"
    generated = normalized.encode("utf-8")
    if not artifact.path.is_file():
        status = "[NEW]"
    elif artifact.path.read_bytes() != generated:
        status = "[UPDATED]"
    else:
        status = "[UNCHANGED]"
    return ArtifactResult(artifact, status, len(generated))


def format_success_rows(results: list[ArtifactResult], color_enabled: bool) -> list[str]:
    """Render success rows with fixed marker, path, separator, and size columns."""
    if not results:
        return []

    path_width = max(len(result.artifact.path.relative_to(ROOT).as_posix()) for result in results)
    marker_value_width = max(1, len(str(len(results) - 1)))
    number_width = max(
        len(f"{result.size_bytes / 1024.0:.1f}") for result in results
    )
    rows: list[str] = []
    for index, result in enumerate(results):
        symbol = "*" if index == 0 else str(index)
        marker = colorize(
            f"[ {symbol:<{marker_value_width}} ]", ANSI_LIGHT_GREY, color_enabled
        )
        path_text = result.artifact.path.relative_to(ROOT).as_posix().ljust(path_width)
        separator = colorize("|", ANSI_DARK_GREY, color_enabled)
        size_text = f"{result.size_bytes / 1024.0:>{number_width}.1f} KB"
        if result.status == "[NEW]":
            status_color = ANSI_GREEN
        elif result.status == "[UPDATED]":
            status_color = ANSI_ORANGE
        else:
            status_color = ANSI_DARK_GREY
        status_text = colorize(result.status, status_color, color_enabled)
        rows.append(f"{marker}  {path_text}  {separator}  {size_text}  {status_text}")
    return rows


def format_warning_rows(warnings: list[str], color_enabled: bool) -> list[str]:
    parsed: list[tuple[str, str]] = []
    for warning in warnings:
        match = re.match(r"(pages/[^ ]+) has no (route|seo)\.json", warning)
        if match:
            parsed.append(
                (match.group(1).rstrip("/") + "/", f"This page has no {match.group(2)}.json")
            )
        else:
            parsed.append(("build", warning))

    path_width = max((len(path) for path, _ in parsed), default=0)
    rows: list[str] = []
    for path, message in parsed:
        marker = colorize("[ x ]", ANSI_ORANGE, color_enabled)
        separator = colorize("|", ANSI_DARK_GREY, color_enabled)
        rows.append(f"{marker}  {path.ljust(path_width)}  {separator}  {message}")
    return rows


def format_failure_row(error: Exception, color_enabled: bool) -> str:
    message = str(error)
    match = re.search(
        r"(?:global|pages|output)/[^\s:]+|routes\.py|seo\.py|template\.xml|theme\.xml",
        message,
    )
    if match:
        path = match.group(0)
        if path == "theme.xml":
            path = "output/theme.xml"
        before = message[: match.start()].strip(" :")
        after = message[match.end() :].strip(" :")
        if before == "Generated":
            before = ""
        elif before.endswith(" in"):
            before = before[:-3]
        details = ": ".join(part for part in (before, after) if part)
    else:
        path = "build"
        details = message
    marker = colorize("[ x ]", ANSI_RED, color_enabled)
    separator = colorize("|", ANSI_DARK_GREY, color_enabled)
    return f"{marker}  {path}  {separator}  {details}"


def emit_report(lines: list[str], stream: object, color_enabled: bool) -> None:
    """Write a report with one blank line before and after it."""
    write = getattr(stream, "write")
    write("\n" + "\n".join(lines) + "\n\n")


def prepare_build() -> tuple[list[BuildArtifact], list[str]]:
    """Generate and validate all output files without writing them."""
    template = read_text(TEMPLATE_FILE)
    icons_svg = read_text(ICONS_FILE)
    available_icons = extract_svg_symbol_ids(icons_svg)
    page_dirs = discover_standalone_pages()
    reject_legacy_js(page_dirs)
    global_config = load_global_config(CONFIG_FILES)

    warnings: list[str] = []
    routes = discover_routes(PAGES_DIR, warnings=warnings)
    seo_by_route = build_seo_by_route(routes, global_config, warnings=warnings)

    rendered = template

    global_tags = build_tags_block(GLOBAL_TAGS_FILE, global_config, available_icons)
    rendered = inject_marker(rendered, GLOBAL_TAGS_MARKER, global_tags, GLOBAL_TAGS_FILE.as_posix())

    global_head_js = build_script_block(GLOBAL_HEAD_JS_FILE, available_icons)
    rendered = inject_marker(
        rendered, GLOBAL_HEAD_JS_MARKER, global_head_js, GLOBAL_HEAD_JS_FILE.as_posix()
    )

    global_css = build_css_block(GLOBAL_CSS_FILE)
    rendered = inject_marker(rendered, GLOBAL_CSS_MARKER, global_css, GLOBAL_CSS_FILE.as_posix())

    head_branches: list[tuple[Route, str]] = []
    body_branches: list[tuple[Route, str]] = []
    for route in routes:
        head_parts = [seo_by_route.get(route.name, "")]
        if route.page_dir is not None:
            route_rel = route.page_dir.relative_to(ROOT)
            head_parts.append(
                build_tags_block(route_rel / "tags.html", global_config, available_icons)
            )
            head_parts.append(build_script_block(route_rel / "head.js", available_icons))
            head_parts.append(build_style_block(route_rel / f"{route.name}.css"))
            body_branches.append(
                (route, build_script_block(route_rel / "body.js", available_icons))
            )
        head_branches.append((route, join_blocks(*head_parts)))

    route_head = render_conditional(head_branches)
    rendered = inject_marker(rendered, ROUTE_HEAD_MARKER, route_head, "route-scoped head")

    rendered = inject_marker(rendered, SVG_MARKER, icons_svg, ICONS_FILE.relative_to(ROOT).as_posix())

    home_html = read_text(ROOT / HOME_HTML_FILE)
    validate_icon_refs(home_html, HOME_HTML_FILE.as_posix(), available_icons)
    home_html = hydrate_config_tokens(home_html, HOME_HTML_FILE.as_posix(), global_config)
    rendered = inject_marker(rendered, HOME_HTML_MARKER, home_html.strip(), HOME_HTML_FILE.as_posix())

    global_body_js = build_script_block(GLOBAL_BODY_JS_FILE, available_icons)
    rendered = inject_marker(
        rendered, GLOBAL_BODY_JS_MARKER, global_body_js, GLOBAL_BODY_JS_FILE.as_posix()
    )

    route_body_js = render_conditional(body_branches)
    rendered = inject_marker(
        rendered, ROUTE_BODY_JS_MARKER, route_body_js, "route-scoped body JS"
    )

    rendered = hydrate_config_tokens(rendered, TEMPLATE_FILE.name, global_config)

    validate_final_xml(rendered)
    artifacts = [BuildArtifact(FINAL_XML, rendered)]

    for page_dir in page_dirs:
        page_name = page_dir.name
        html_file = page_dir / f"{page_name}.html"
        if not html_file.is_file():
            continue
        page_html = html_file.read_text(encoding="utf-8")
        if not page_html.strip():
            continue
        rel_posix = html_file.relative_to(ROOT).as_posix()
        validate_icon_refs(page_html, rel_posix, available_icons)
        page_html = hydrate_config_tokens(page_html, rel_posix, global_config)
        expected_id = REQUIRED_ROOT_IDS.get(page_name)
        if expected_id and f'id="{expected_id}"' not in page_html and f"id='{expected_id}'" not in page_html:
            raise BuildError(f"{rel_posix} must contain root element id={expected_id!r}.")
        out_path = OUTPUT_DIR / f"{page_name}.html"
        artifacts.append(BuildArtifact(out_path, page_html))

    return artifacts, warnings


def run_build() -> None:
    artifacts, warnings = prepare_build()
    results = [classify_artifact(artifact) for artifact in artifacts]
    for artifact in artifacts:
        write_utf8(artifact.path, artifact.content)

    color_enabled = terminal_color_enabled(sys.stdout)
    lines = ["Build succeeded:", *format_success_rows(results, color_enabled)]
    if warnings:
        lines.extend(["", colorize("Warnings:", ANSI_ORANGE, color_enabled)])
        lines.extend(format_warning_rows(warnings, color_enabled))
    emit_report(lines, sys.stdout, color_enabled)


def main() -> int:
    try:
        run_build()
    except (BuildError, SeoError, RouteError) as exc:
        color_enabled = terminal_color_enabled(sys.stderr)
        emit_report(
            ["Build failed:", format_failure_row(exc, color_enabled)],
            sys.stderr,
            color_enabled,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
