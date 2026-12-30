#!/usr/bin/env python3
"""Per-page SEO tag generator and validator for Blogger templates."""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
GLOBAL_CONFIG_FILE = ROOT / "global" / "config.json"
SEO_CONFIG_FILE = ROOT / "SEO" / "config.json"
PAGES_DIR = ROOT / "pages"

DYNAMIC_NAME_TOKEN = "{{DYNAMIC_NAME}}"
TOKEN_PATTERN = re.compile(r"\{\{([A-Za-z0-9_]+)\}\}")
RESERVED_DYNAMIC_TOKENS = frozenset({"DYNAMIC_NAME"})
SEO_TAG_FIELDS = (
    "title",
    "description",
    "robots",
    "canonical_url",
    "og_type",
    "og_locale",
    "og_site_name",
    "og_url",
    "image_url",
    "og_image_width",
    "og_image_height",
    "image_alt",
    "twitter_card",
    "schema_enabled",
    "schema_context",
    "schema_type",
    "schema_url",
)
PAGE_SEO_KEYS = frozenset(("path", *SEO_TAG_FIELDS))
URL_PATH_PATTERN = re.compile(r"/(?:[A-Za-z0-9._~!$&'()*+,;=:@/-]|%[0-9A-Fa-f]{2})*")


class SeoError(Exception):
    """Raised when an SEO config or page declaration is invalid."""


@dataclass(frozen=True)
class PageSeo:
    path: str
    tags: dict[str, str | None]


@dataclass(frozen=True)
class DiscoveredPageSeo:
    homepage: PageSeo | None
    pages: tuple[PageSeo, ...]
    warnings: tuple[str, ...]


def _escape_xml_text(value: str) -> str:
    return html.escape(value, quote=False)


def _escape_xml_attr(value: str) -> str:
    return html.escape(value, quote=True)


def _escape_blogger_expr_literal(value: str) -> str:
    escaped = (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )
    return f"&quot;{escaped}&quot;"


def _render_title_tag(title_value: str, indent: str) -> str:
    if DYNAMIC_NAME_TOKEN not in title_value:
        return f"{indent}<title>{_escape_xml_text(title_value)}</title>"
    parts = title_value.split(DYNAMIC_NAME_TOKEN)
    joined = "<data:blog.pageName/>".join(_escape_xml_text(part) for part in parts)
    return f"{indent}<title>{joined}</title>"


def _render_meta_tag(attr_kind: str, attr_name: str, value: str, indent: str) -> str:
    if DYNAMIC_NAME_TOKEN not in value:
        content = _escape_xml_attr(value)
        name = _escape_xml_attr(attr_name)
        return f"{indent}<meta content='{content}' {attr_kind}='{name}'/>"

    parts = value.split(DYNAMIC_NAME_TOKEN)
    expr_segments: list[str] = []
    for idx, part in enumerate(parts):
        if part:
            expr_segments.append(_escape_blogger_expr_literal(part))
        if idx < len(parts) - 1:
            expr_segments.append("data:blog.pageName")
    expr = " + ".join(expr_segments) if expr_segments else "data:blog.pageName"
    return f"{indent}<meta expr:content='{expr}' {attr_kind}='{_escape_xml_attr(attr_name)}'/>"


def _resolve_tokens(
    raw: str, config: dict[str, str], source_label: str, is_home: bool = False
) -> str:
    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key in RESERVED_DYNAMIC_TOKENS:
            if is_home and key == "DYNAMIC_NAME":
                return config["WEBSITE_NAME"]
            return match.group(0)
        if key not in config:
            raise SeoError(f"{source_label} references missing config variable: {match.group(0)!r}")
        if key == "TAGLINE" and not config[key].strip():
            raise SeoError(f"{source_label} references TAGLINE, but TAGLINE is empty.")
        return config[key]

    return TOKEN_PATTERN.sub(_replace, raw)


def _is_disabled(val: object) -> bool:
    if isinstance(val, bool):
        return False
    return val == 0 or (isinstance(val, str) and val.strip() == "0")


def _read_json_dict(path: Path, allow_zero: bool = False) -> dict[str, str | int]:
    rel = path.relative_to(ROOT).as_posix()
    if not path.is_file():
        raise SeoError(f"Missing SEO file: {rel}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SeoError(f"{rel} is not valid JSON: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise SeoError(f"{rel} is not valid UTF-8: {exc}") from exc
    if not isinstance(data, dict):
        raise SeoError(f"{rel} must contain a JSON object.")
    result: dict[str, str | int] = {}
    for key, val in data.items():
        if not isinstance(key, str):
            raise SeoError(f"{rel} keys must be strings.")
        if isinstance(val, str):
            result[key] = val
        elif allow_zero and isinstance(val, int) and not isinstance(val, bool) and val == 0:
            result[key] = 0
        else:
            expected = "strings or 0" if allow_zero else "strings"
            raise SeoError(f"{rel} value for {key!r} must be {expected}.")
    return result


def _resolve_optional_field(
    raw: dict[str, str | int],
    key: str,
    default_val: str,
    config: dict[str, str],
    rel: str,
    is_home: bool,
) -> str | None:
    if key in raw and _is_disabled(raw[key]):
        return None
    val = str(raw.get(key, "")).strip() or default_val
    resolved = _resolve_tokens(val, config, rel, is_home=is_home).strip()
    return resolved or None


def _default_tag_values(config: dict[str, str], is_home: bool, source_label: str) -> dict[str, str]:
    for key in ("DEFAULT_TITLE", "DEFAULT_DESCRIPTION", "HOMEPAGE_TITLE"):
        if not config.get(key, "").strip():
            raise SeoError(f"{source_label}: {key} must not be missing or empty.")

    website_name = config.get("WEBSITE_NAME", "").strip()
    title_key = "HOMEPAGE_TITLE" if is_home else "DEFAULT_TITLE"
    title_default = config[title_key]
    title = _resolve_tokens(title_default, config, source_label, is_home=is_home).strip()
    description = _resolve_tokens(
        config.get("DEFAULT_DESCRIPTION", ""), config, source_label, is_home
    ).strip()
    if not title:
        raise SeoError(f"{source_label}: {title_key} must not be empty.")
    if not description:
        raise SeoError(f"{source_label}: DEFAULT_DESCRIPTION must not be empty.")
    robots = config.get("DEFAULT_ROBOTS", "index, follow").strip()
    schema_type = "WebSite" if is_home else "WebPage"

    return {
        "title": title,
        "description": description,
        "robots": robots,
        "canonical_url": "data:view.url.canonical",
        "og_type": config.get("OG_TYPE", "website").strip(),
        "og_locale": config.get("OG_LOCALE", "en_US").strip(),
        "og_site_name": website_name,
        "og_url": "data:view.url.canonical",
        "image_url": config.get("OG_IMAGE_URL", "").strip(),
        "og_image_width": config.get("OG_IMAGE_WIDTH", "1200").strip(),
        "og_image_height": config.get("OG_IMAGE_HEIGHT", "630").strip(),
        "image_alt": config.get("OG_IMAGE_ALT", "").strip(),
        "twitter_card": config.get("TWITTER_CARD", "summary_large_image").strip(),
        "schema_enabled": "1",
        "schema_context": "https://schema.org",
        "schema_type": schema_type,
        "schema_url": (
            "<data:blog.homepageUrl.canonical.jsonEscaped/>"
            if is_home
            else "<data:view.url.canonical.jsonEscaped/>"
        ),
    }


def _resolve_tag_values(
    raw: dict[str, str | int],
    defaults: dict[str, str],
    config: dict[str, str],
    source_label: str,
    is_home: bool,
) -> dict[str, str | None]:
    return {
        key: _resolve_optional_field(raw, key, defaults[key], config, source_label, is_home)
        for key in SEO_TAG_FIELDS
    }


def _load_page_seo(page_dir: Path, config: dict[str, str]) -> PageSeo:
    seo_file = page_dir / "seo.json"
    rel = seo_file.relative_to(ROOT).as_posix()
    raw = _read_json_dict(seo_file, allow_zero=True)

    unknown_keys = sorted(set(raw) - PAGE_SEO_KEYS)
    if unknown_keys:
        raise SeoError(f"{rel} contains unknown field(s): {', '.join(unknown_keys)}.")

    raw_path = raw.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise SeoError(f"{rel}: required field 'path' must be a non-empty URL path.")
    path_val = raw_path.strip()
    if not URL_PATH_PATTERN.fullmatch(path_val):
        raise SeoError(
            f"{rel}: 'path' must be a valid URL path starting with '/' (got {path_val!r})."
        )

    is_home = path_val == "/"

    defaults = _default_tag_values(config, is_home, rel)
    tags = _resolve_tag_values(raw, defaults, config, rel, is_home)

    return PageSeo(path=path_val, tags=tags)


def discover_page_seos(pages_dir: Path, config: dict[str, str]) -> DiscoveredPageSeo:
    if not pages_dir.is_dir():
        raise SeoError(f"Missing pages directory: {pages_dir}")

    home_seo: PageSeo | None = None
    other_seos: list[PageSeo] = []
    warnings: list[str] = []
    seen_paths: dict[str, str] = {}

    for entry in sorted(pages_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name.startswith("__"):
            continue
        seo_file = entry / "seo.json"
        if not seo_file.is_file():
            warnings.append(
                f"pages/{entry.name} has no seo.json "
                "(skipping page-specific SEO condition)."
            )
            continue

        page_seo = _load_page_seo(entry, config)
        if page_seo.path in seen_paths:
            raise SeoError(
                f"Duplicate SEO path {page_seo.path!r} in pages/{entry.name}/seo.json "
                f"(already declared in {seen_paths[page_seo.path]})."
            )
        seen_paths[page_seo.path] = f"pages/{entry.name}/seo.json"

        if page_seo.path == "/":
            home_seo = page_seo
        else:
            other_seos.append(page_seo)

    return DiscoveredPageSeo(homepage=home_seo, pages=tuple(other_seos), warnings=tuple(warnings))


def _page_condition(path: str) -> str:
    escaped_path = _escape_xml_attr(path)
    return (
        "<b:elseif cond='data:view.isPage and "
        "data:view.url.canonical == "
        f"path(data:blog.homepageUrl.canonical, &quot;{escaped_path}&quot;)"
        "'/>"
    )


def _render_json_ld(schema_obj: dict[str, str], indent: str) -> str:
    raw_json = json.dumps(schema_obj, ensure_ascii=False, indent=4)
    safe_json = raw_json.replace("</", "<\\/")

    blogger_tags: list[str] = []

    def protect_tag(tag: str) -> str:
        blogger_tags.append(tag)
        return f"\x00BLOGGER_TAG_{len(blogger_tags) - 1}\x00"

    safe_json = safe_json.replace(
        DYNAMIC_NAME_TOKEN,
        protect_tag("<data:blog.pageName.jsonEscaped/>"),
    )
    safe_json = re.sub(
        r"<data:[A-Za-z0-9_.-]+/>",
        lambda match: protect_tag(match.group(0)),
        safe_json,
    )
    safe_json = html.escape(safe_json, quote=False)
    for index, tag in enumerate(blogger_tags):
        safe_json = safe_json.replace(f"\x00BLOGGER_TAG_{index}\x00", tag)
    pretty_json = "\n".join(f"{indent}{line}" for line in safe_json.splitlines())
    return "\n".join(
        [
            f"{indent}<script type='application/ld+json'>",
            pretty_json,
            f"{indent}</script>",
        ]
    )


def _append_meta_if_enabled(
    lines: list[str],
    tags: dict[str, str | None],
    field: str,
    attr_kind: str,
    attr_name: str,
    indent: str,
) -> None:
    value = tags[field]
    if value is not None:
        if value.startswith("data:"):
            escaped_name = _escape_xml_attr(attr_name)
            lines.append(f"{indent}<meta expr:content='{value}' {attr_kind}='{escaped_name}'/>")
        else:
            lines.append(_render_meta_tag(attr_kind, attr_name, value, indent))


def _append_link_if_enabled(
    lines: list[str], tags: dict[str, str | None], field: str, rel: str, indent: str
) -> None:
    value = tags[field]
    if value is None:
        return
    if value.startswith("data:"):
        lines.append(f"{indent}<link expr:href='{value}' rel='{_escape_xml_attr(rel)}'/>")
    else:
        escaped_value = _escape_xml_attr(value)
        escaped_rel = _escape_xml_attr(rel)
        lines.append(f"{indent}<link href='{escaped_value}' rel='{escaped_rel}'/>")


def _build_schema_object(tags: dict[str, str | None]) -> dict[str, str]:
    schema_obj: dict[str, str] = {}
    for field, schema_key in (
        ("schema_context", "@context"),
        ("schema_type", "@type"),
        ("title", "name"),
        ("schema_url", "url"),
        ("description", "description"),
    ):
        value = tags[field]
        if value is not None:
            schema_obj[schema_key] = value
    return schema_obj


def _render_route_tags(tags: dict[str, str | None], indent: str) -> list[str]:
    lines: list[str] = []
    if tags["title"] is not None:
        lines.append(_render_title_tag(tags["title"], indent))

    _append_meta_if_enabled(lines, tags, "description", "name", "description", indent)
    _append_meta_if_enabled(lines, tags, "robots", "name", "robots", indent)
    _append_link_if_enabled(lines, tags, "canonical_url", "canonical", indent)

    for field, attr_name in (
        ("og_type", "og:type"),
        ("og_locale", "og:locale"),
        ("og_site_name", "og:site_name"),
        ("og_url", "og:url"),
        ("title", "og:title"),
        ("description", "og:description"),
        ("image_url", "og:image"),
        ("og_image_width", "og:image:width"),
        ("og_image_height", "og:image:height"),
        ("image_alt", "og:image:alt"),
    ):
        _append_meta_if_enabled(lines, tags, field, "property", attr_name, indent)

    for field, attr_name in (
        ("twitter_card", "twitter:card"),
        ("title", "twitter:title"),
        ("description", "twitter:description"),
        ("image_url", "twitter:image"),
        ("image_alt", "twitter:image:alt"),
    ):
        _append_meta_if_enabled(lines, tags, field, "name", attr_name, indent)

    if tags["schema_enabled"] is not None:
        schema_obj = _build_schema_object(tags)
        if schema_obj:
            lines.append(_render_json_ld(schema_obj, indent))
            lines.append("")
    return lines


def _append_section_break(lines: list[str]) -> None:
    if lines and lines[-1] != "":
        lines.append("")


def build_seo_tags(
    pages_dir: Path,
    config: dict[str, str],
    warnings: list[str] | None = None,
) -> str:
    """Build Blogger conditional SEO/meta/OpenGraph/Twitter/JSON-LD block."""
    discovered = discover_page_seos(pages_dir, config)
    if warnings is None:
        for warning in discovered.warnings:
            print(f"SEO warning: {warning}", file=sys.stderr)
    else:
        warnings.extend(discovered.warnings)

    sep = config.get("SEP", "|").strip()
    website_name = config.get("WEBSITE_NAME", "").strip()
    default_tags = _resolve_tag_values(
        {},
        _default_tag_values(config, is_home=False, source_label="SEO/config.json"),
        config,
        "SEO/config.json",
        False,
    )
    home_tags = discovered.homepage.tags if discovered.homepage else _resolve_tag_values(
        {},
        _default_tag_values(config, is_home=True, source_label="SEO/config.json"),
        config,
        "SEO/config.json",
        True,
    )

    lines: list[str] = []
    lines.append("<b:if cond='data:view.isHomepage'>")
    lines.extend(_render_route_tags(home_tags, indent="    "))

    for page_seo in discovered.pages:
        _append_section_break(lines)
        lines.append(_page_condition(page_seo.path))
        lines.extend(_render_route_tags(page_seo.tags, indent="    "))

    error_title = f"404 {sep} {website_name}".strip() if website_name else "404"
    _append_section_break(lines)
    lines.append("<b:elseif cond='data:view.isError'/>")
    lines.append(_render_meta_tag("name", "robots", "noindex, follow", "    "))
    lines.append(_render_title_tag(error_title, "    "))

    _append_section_break(lines)
    lines.append("<b:elseif cond='data:view.isArchive'/>")
    lines.append(_render_meta_tag("name", "robots", "noindex, follow", "    "))
    lines.append(
        "    <title><data:view.archive.rangeMessage/> "
        f"{_escape_xml_text(sep)} {_escape_xml_text(website_name)}</title>"
    )

    _append_section_break(lines)
    lines.append("<b:elseif cond='data:view.isSearch'/>")
    lines.append(_render_meta_tag("name", "robots", "noindex, follow", "    "))
    lines.append(
        "    <title><data:view.search.query.escaped/> "
        f"{_escape_xml_text(sep)} {_escape_xml_text(website_name)}</title>"
    )

    _append_section_break(lines)
    lines.append("<b:else/>")
    for field in ("schema_enabled", "schema_context", "schema_type", "schema_url"):
        default_tags[field] = None
    lines.extend(_render_route_tags(default_tags, indent="    "))
    lines.append("</b:if>")

    return "\n".join(lines)


def _load_merged_config_standalone() -> dict[str, str]:
    raw_config: dict[str, str] = {}
    sources: dict[str, str] = {}
    for cfg_path in (GLOBAL_CONFIG_FILE, SEO_CONFIG_FILE):
        source = cfg_path.relative_to(ROOT).as_posix()
        for key, value in _read_json_dict(cfg_path).items():
            if key in raw_config:
                previous_source = sources[key]
                raise SeoError(
                    f"Duplicate config key {key!r} in {source} "
                    f"(already defined in {previous_source})."
                )
            raw_config[key] = str(value)
            sources[key] = source

    if not raw_config.get("SEP", "").strip():
        raw_config["SEP"] = "|"
        sources["SEP"] = "default"
    if not raw_config.get("WEBSITE_NAME", "").strip():
        raise SeoError("global/config.json: WEBSITE_NAME must not be missing or empty.")
    for key in ("DEFAULT_TITLE", "DEFAULT_DESCRIPTION", "HOMEPAGE_TITLE"):
        if not raw_config.get(key, "").strip():
            raise SeoError(f"SEO/config.json: {key} must not be missing or empty.")

    resolved: dict[str, str] = {}

    def resolve_key(key: str, stack: set[str]) -> str:
        if key in resolved:
            return resolved[key]
        if key in stack:
            raise SeoError(f"Circular config reference involving {key!r} in {sources[key]}.")

        stack.add(key)

        def replace_token(match: re.Match[str]) -> str:
            referenced_key = match.group(1)
            if referenced_key in RESERVED_DYNAMIC_TOKENS:
                return match.group(0)
            if referenced_key not in raw_config:
                raise SeoError(
                    f"{sources[key]} references missing config variable: {match.group(0)!r}"
                )
            if referenced_key == "TAGLINE" and not raw_config[referenced_key].strip():
                raise SeoError(f"{sources[key]} references TAGLINE, but TAGLINE is empty.")
            return resolve_key(referenced_key, stack)

        value = TOKEN_PATTERN.sub(replace_token, raw_config[key])
        stack.remove(key)
        resolved[key] = value
        return value

    for key in raw_config:
        resolve_key(key, set())
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or validate Blogger SEO tags.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Validate SEO configs without printing generated XML.",
    )
    args = parser.parse_args()

    try:
        config = _load_merged_config_standalone()
        rendered = build_seo_tags(PAGES_DIR, config)
    except SeoError as exc:
        print(f"SEO error: {exc}", file=sys.stderr)
        return 1

    if args.check:
        print("SEO validation passed.")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
