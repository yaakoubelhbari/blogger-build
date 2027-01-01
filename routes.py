#!/usr/bin/env python3
"""Shared route registry and Blogger conditional block renderer."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import html
import json
from pathlib import Path
import re
import sys


URL_PATH_PATTERN = re.compile(r"/(?:[A-Za-z0-9._~!$&'()*+,;=:@/-]|%[0-9A-Fa-f]{2})*")
ROUTE_FILE_NAME = "route.json"
ROUTE_ALLOWED_KEYS = frozenset({"path"})
RESERVED_PAGE_DIRS = frozenset({"home"})


class RouteError(Exception):
    """Raised when a page route declaration is missing or invalid."""


@dataclass(frozen=True)
class Route:
    """A single Blogger route (page folder or built-in view)."""

    name: str
    kind: str
    path: str | None
    cond: str | None
    page_dir: Path | None


BUILTIN_ROUTES: tuple[Route, ...] = (
    Route(name="error", kind="builtin", path=None, cond="data:view.isError", page_dir=None),
    Route(name="archive", kind="builtin", path=None, cond="data:view.isArchive", page_dir=None),
    Route(name="search", kind="builtin", path=None, cond="data:view.isSearch", page_dir=None),
    Route(name="default", kind="default", path=None, cond=None, page_dir=None),
)


def _indent_lines(text: str, prefix: str) -> str:
    lines = text.strip("\n").splitlines()
    return "\n".join(f"{prefix}{line}" if line else "" for line in lines)


def route_condition(path: str) -> str:
    """Return the Blogger `cond` expression matching a route path."""
    if path == "/":
        return "data:view.isHomepage"
    escaped_path = html.escape(path, quote=True)
    return (
        "data:view.isPage and "
        "data:view.url.canonical == "
        f"path(data:blog.homepageUrl.canonical, &quot;{escaped_path}&quot;)"
    )


def _read_route_path(route_file: Path, root: Path) -> str:
    rel = route_file.relative_to(root).as_posix()
    try:
        data = json.loads(route_file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RouteError(f"{rel} is not valid JSON: {exc}") from exc
    except UnicodeDecodeError as exc:
        raise RouteError(f"{rel} is not valid UTF-8: {exc}") from exc

    if not isinstance(data, dict):
        raise RouteError(f"{rel} must contain a JSON object.")

    unknown_keys = sorted(set(data) - ROUTE_ALLOWED_KEYS)
    if unknown_keys:
        raise RouteError(f"{rel} contains unknown field(s): {', '.join(unknown_keys)}.")

    raw_path = data.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise RouteError(f"{rel}: required field 'path' must be a non-empty URL path.")

    path_val = raw_path.strip()
    if not URL_PATH_PATTERN.fullmatch(path_val):
        raise RouteError(
            f"{rel}: 'path' must be a valid URL path starting with '/' (got {path_val!r})."
        )
    return path_val


def _has_scoped_page_files(page_dir: Path) -> bool:
    name = page_dir.name
    candidates = (
        page_dir / "seo.json",
        page_dir / f"{name}.css",
        page_dir / "tags.html",
        page_dir / "head.js",
        page_dir / "body.js",
    )
    return any(path.is_file() for path in candidates)


def discover_routes(pages_dir: Path, warnings: list[str] | None = None) -> tuple[Route, ...]:
    """Discover and validate all folder routes plus built-in Blogger views."""
    if not pages_dir.is_dir():
        raise RouteError(f"Missing required pages directory: {pages_dir}")

    root = pages_dir.resolve().parent
    seen_paths: dict[str, str] = {}

    home_dir = pages_dir / "home"
    if not home_dir.is_dir():
        raise RouteError("Missing required pages directory: pages/home")
    home_route_file = home_dir / ROUTE_FILE_NAME
    if not home_route_file.is_file():
        raise RouteError("Missing required route file: pages/home/route.json")

    home_path = _read_route_path(home_route_file, root)
    if home_path != "/":
        raise RouteError(
            f"pages/home/route.json: homepage 'path' must be '/' (got {home_path!r})."
        )
    seen_paths[home_path] = "pages/home/route.json"
    home_route = Route(
        name="home",
        kind="home",
        path="/",
        cond=route_condition("/"),
        page_dir=home_dir,
    )

    page_routes: list[Route] = []
    for entry in sorted(pages_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_dir():
            continue
        if entry.name.startswith(".") or entry.name.startswith("__"):
            continue
        if entry.name in RESERVED_PAGE_DIRS:
            continue

        route_file = entry / ROUTE_FILE_NAME
        if not route_file.is_file():
            has_html = (entry / f"{entry.name}.html").is_file()
            if _has_scoped_page_files(entry) or not has_html:
                raise RouteError(
                    f"pages/{entry.name}/ is missing route.json "
                    f"(required unless the page only has {entry.name}.html)."
                )
            msg = (
                f"pages/{entry.name}/ has no route.json "
                "(skipping route-scoped head/body blocks)."
            )
            if warnings is None:
                print(f"Route warning: {msg}", file=sys.stderr)
            else:
                warnings.append(msg)
            continue

        path_val = _read_route_path(route_file, root)
        if path_val == "/":
            raise RouteError(
                f"pages/{entry.name}/route.json: 'path' '/' is reserved for pages/home/."
            )
        rel_route = f"pages/{entry.name}/{ROUTE_FILE_NAME}"
        if path_val in seen_paths:
            raise RouteError(
                f"Duplicate route path {path_val!r} in {rel_route} "
                f"(already declared in {seen_paths[path_val]})."
            )
        seen_paths[path_val] = rel_route
        page_routes.append(
            Route(
                name=entry.name,
                kind="page",
                path=path_val,
                cond=route_condition(path_val),
                page_dir=entry,
            )
        )

    return (home_route, *page_routes, *BUILTIN_ROUTES)


def render_conditional(branches: Sequence[tuple[Route, str]], indent: str = "") -> str:
    """Render non-empty (route, content) branches as a single Blogger <b:if> chain."""
    inner_indent = f"{indent}    "
    lines: list[str] = []
    emitted_if = False

    for route, content in branches:
        stripped = content.strip("\n")
        if not stripped.strip():
            continue

        if route.cond is None:
            if emitted_if:
                lines.append("")
                lines.append(f"{indent}<b:else/>")
                lines.append(_indent_lines(stripped, inner_indent))
            else:
                lines.append(_indent_lines(stripped, indent))
            continue

        if not emitted_if:
            lines.append(f"{indent}<b:if cond='{route.cond}'>")
            emitted_if = True
        else:
            lines.append("")
            lines.append(f"{indent}<b:elseif cond='{route.cond}'/>")
        lines.append(_indent_lines(stripped, inner_indent))

    if emitted_if:
        lines.append(f"{indent}</b:if>")

    return "\n".join(lines)
