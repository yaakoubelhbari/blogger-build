# Blogger Build

Zero-dependency Python 3 bundler that compiles modular HTML, CSS, JS, SVG, and SEO configs into a validated Blogger `theme.xml` and standalone page HTML files.

![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-none-10B981?style=flat-square)
![Output](https://img.shields.io/badge/output-XML%20%26%20HTML-FF5722?style=flat-square&logo=blogger&logoColor=white)

## Usage

```bash
python3 build.py          # Build and validate output/theme.xml and output/<page>.html
python3 seo.py --check    # Validate routes and SEO configs only
python3 seo.py            # Print generated <head> SEO conditional XML
```

Builds and validates `output/theme.xml` and `output/<page>.html` without modifying `template.xml`.

```text
Build succeeded:
[ * ]  output/theme.xml     |  66.7 KB  [UPDATED]
[ 1 ]  output/contact.html  |   4.3 KB  [UNCHANGED]
```

**Deploy:** Upload `output/theme.xml` in Blogger (**Theme → Edit HTML** / **Restore**), then paste each `output/<page>.html` into its matching Blogger page in HTML view.

## Project Structure

```text
.
├── build.py          # Bundler, token hydrator, XML & icon validator
├── routes.py         # Route registry & <b:if>/<b:elseif>/<b:else/> renderer
├── seo.py            # Per-route SEO tag provider (uses routes.py for CLI)
├── template.xml      # Base Blogger XML shell (8 placeholder markers)
├── global/
│   ├── config.json   # Site tokens (merged with global/seo.json)
│   ├── seo.json      # Global SEO defaults
│   ├── icons.svg     # <symbol id="..."> sprite -> <!-- {{SVG_SPRITE}} -->
│   ├── global.css    # CSS for all pages -> /* {{GLOBAL_CSS}} */
│   ├── tags.html     # [opt] <link>, <meta>, external <script> -> <!-- {{GLOBAL_TAGS}} -->
│   ├── head.js       # [opt] Inline pre-DOM JS -> <!-- {{GLOBAL_HEAD_JS}} -->
│   └── body.js       # [opt] Inline post-DOM JS -> <!-- {{GLOBAL_BODY_JS}} -->
├── pages/
│   ├── home/         # Homepage (route.json required: {"path": "/"})
│   │   ├── route.json
│   │   ├── seo.json
│   │   ├── home.html
│   │   ├── home.css
│   │   ├── tags.html
│   │   ├── head.js
│   │   └── body.js
│   └── <page>/       # Standalone pages (e.g. contact/)
│       ├── route.json
│       ├── seo.json
│       ├── <page>.html
│       ├── <page>.css
│       ├── tags.html
│       ├── head.js
│       └── body.js
└── output/           # Generated files (git-ignored)
    ├── theme.xml
    └── <page>.html
```

## How Route Scoping Works

Everything is split into **global** assets (always loaded from `global/`) and **route-scoped** assets (loaded only on matching URLs from `pages/<page>/`).

`routes.py` is the single source of truth shared by `build.py` and `seo.py`. It reads each folder's `route.json` plus built-in Blogger views (`error`, `archive`, `search`, `default`) and renders two `<b:if>` / `<b:elseif>` blocks:

- **Inside `<head>`** (order on every page):
  1. Baseline meta tags and favicon (`template.xml`)
  2. `global/tags.html` (fonts, preconnects, verification meta, external scripts)
  3. `<b:skin>` and Blogger resets
  4. `global/head.js` (pre-DOM JS; runs before CSS to prevent FOUC)
  5. `global/global.css`
  6. **One `<b:if>` / `<b:elseif>` / `<b:else/>` block (`ROUTE_HEAD`)** containing, for the active route: `SEO` → `tags.html` → `head.js` → `<page>.css` (page CSS overrides `global.css` and stylesheets in `tags.html`)
- **At the end of `<body>`** (right before `</body>`, after `<header>`, `<main>`, and `<footer>`):
  1. `global/body.js`
  2. **One `<b:if>` / `<b:elseif>` block (`ROUTE_BODY_JS`)** containing the active route's `body.js` (omitted entirely if no page has a non-empty `body.js`)

Blogger evaluates `<b:if>` on the server, so visitors on `/` never download another page's CSS, tags, or JS. Empty or missing optional files emit nothing — no blank `<script>` or `<style>` tags.

## Creating Pages

### Homepage (`pages/home/`)

| File | Required | Destination |
| :--- | :--- | :--- |
| `route.json` | Yes | Must be `{"path": "/"}` (`data:view.isHomepage`) |
| `home.html` | Yes | Injected at `<!-- {{HOME_HTML}} -->` |
| `home.css` | No | Scoped inside homepage `<b:if>` in `<!-- {{ROUTE_HEAD}} -->` |
| `tags.html` | No | Scoped inside homepage `<b:if>` in `<!-- {{ROUTE_HEAD}} -->` |
| `head.js` | No | Scoped inside homepage `<b:if>` in `<!-- {{ROUTE_HEAD}} -->` |
| `body.js` | No | Scoped inside homepage `<b:if>` in `<!-- {{ROUTE_BODY_JS}} -->` |
| `seo.json` | No | Homepage SEO overrides (falls back to `global/seo.json` + warning) |

### Standalone Pages (`pages/<page>/`)

Create a folder under `pages/`. `route.json` is required whenever the folder contains any file besides `<page>.html` (`seo.json`, `<page>.css`, `tags.html`, `head.js`, or `body.js`). An HTML-only folder emits a warning and still outputs `output/<page>.html`.

| File | Required | Destination |
| :--- | :--- | :--- |
| `route.json` | Yes* | `{"path": "/p/<slug>.html"}` — generates the shared `<b:elseif>` condition |
| `<page>.html` | No | Written to `output/<page>.html` |
| `<page>.css` | No | Scoped inside route's `<b:elseif>` in `<!-- {{ROUTE_HEAD}} -->` |
| `tags.html` | No | Scoped inside route's `<b:elseif>` in `<!-- {{ROUTE_HEAD}} -->` |
| `head.js` | No | Scoped inside route's `<b:elseif>` in `<!-- {{ROUTE_HEAD}} -->` |
| `body.js` | No | Scoped inside route's `<b:if>`/`<b:elseif>` in `<!-- {{ROUTE_BODY_JS}} -->` |
| `seo.json` | No | Per-route SEO overrides (missing falls back to `global/seo.json` + warning) |

*\*Required unless the folder only contains `<page>.html`.*

## Template Markers (`template.xml`)

Each marker must appear **exactly once**:

| Marker | Source |
| :--- | :--- |
| `<!-- {{GLOBAL_TAGS}} -->` | `global/tags.html` (after favicon, before `<b:skin>`) |
| `<!-- {{GLOBAL_HEAD_JS}} -->` | `global/head.js` (before `global.css`) |
| `/* {{GLOBAL_CSS}} */` | `global/global.css` |
| `<!-- {{ROUTE_HEAD}} -->` | Single `<b:if>`/`<b:elseif>`/`<b:else/>` block: SEO + `tags.html` + `head.js` + `<page>.css` per route |
| `<!-- {{SVG_SPRITE}} -->` | `global/icons.svg` |
| `<!-- {{HOME_HTML}} -->` | Hydrated `pages/home/home.html` |
| `<!-- {{GLOBAL_BODY_JS}} -->` | `global/body.js` (right before `</body>`) |
| `<!-- {{ROUTE_BODY_JS}} -->` | Single `<b:if>`/`<b:elseif>` block of per-route `body.js` scripts (omitted if none) |

## Token Syntax

| Token | Output |
| :--- | :--- |
| `{{KEY}}` | HTML-escaped value from `global/config.json` or `global/seo.json` |
| `{{href:EMAIL*}}` | `mailto:<val>` |
| `{{href:PHONE*}}` | `tel:<digits>` (keeps leading `+`; `#` if no digits) |
| `{{href:WHATSAPP*}}` | `https://wa.me/<digits>` (fails build if no digits) |
| `{{href:KEY}}` (other) | Raw stripped value (HTML-escaped) |
| `{{DYNAMIC_NAME}}` | `WEBSITE_NAME` on `/`, or Blogger `<data:blog.pageName/>` on other routes |

## `global/config.json`

Flat `"KEY": "string"` pairs (merged with `global/seo.json`; no duplicate or circular keys). Any extra key becomes a `{{KEY}}` / `{{href:KEY}}` token.

```json
{
  "WEBSITE_NAME": "Site Name",
  "COMPANY_NAME": "Company Name",
  "CONTACT_PATH": "/p/contact.html",
  "HOMEPAGE_LOGO_URL": "",
  "EMAIL_SUPPORT": "hello@example.com",
  "PHONE_CONTACT": "+1 555 010 0200",
  "WHATSAPP_NUMBER": "+15550100200",
  "BUSINESS_ADDRESS": "123 Example Street, City, Country",
  "WORKING_HOURS": "Mon–Fri: 9:00 AM – 5:00 PM UTC"
}
```

| Variable | Required | Notes |
| :--- | :--- | :--- |
| `WEBSITE_NAME` | Yes | Used in SEO `og:site_name`, titles, and drawer copyright |
| `COMPANY_NAME` | Yes* | Used in `template.xml` footer |
| `CONTACT_PATH` | Yes* | Contact link in `template.xml` |
| `HOMEPAGE_LOGO_URL` | No | Validated as HTTP/HTTPS; empty or invalid resets to `""` |
| `EMAIL_SUPPORT` | Custom* | Used by `pages/contact/contact.html` (`mailto:`) |
| `PHONE_CONTACT` | Custom* | Used by `pages/contact/contact.html` (`tel:`) |
| `WHATSAPP_NUMBER` | Custom* | WhatsApp link (`https://wa.me/...`; must contain digits) |
| `BUSINESS_ADDRESS` | Custom* | Used by `pages/contact/contact.html` |
| `WORKING_HOURS` | Custom* | Used by `pages/contact/contact.html` |

*\*Required as long as referenced in `template.xml` or a page's HTML.*

## `global/seo.json`

```json
{
  "SEP": "|",
  "TAGLINE": "Short Site Tagline",
  "HOMEPAGE_TITLE": "{{WEBSITE_NAME}} {{SEP}} {{TAGLINE}}",
  "DEFAULT_TITLE": "{{DYNAMIC_NAME}} {{SEP}} {{WEBSITE_NAME}}",
  "DEFAULT_DESCRIPTION": "Default meta description.",
  "DEFAULT_ROBOTS": "index, follow, max-image-preview:large",
  "OG_TYPE": "website",
  "OG_LOCALE": "en_US",
  "OG_IMAGE_URL": "",
  "OG_IMAGE_ALT": "",
  "OG_IMAGE_WIDTH": "",
  "OG_IMAGE_HEIGHT": "",
  "TWITTER_CARD": "summary_large_image"
}
```

| Variable | Required | Fallback if omitted | Notes |
| :--- | :--- | :--- | :--- |
| `SEP` | No | `"\|"` | Title separator |
| `TAGLINE` | Only if referenced | `""` | Errors if `{{TAGLINE}}` is used while empty |
| `HOMEPAGE_TITLE` | Yes | — | Must be non-empty |
| `DEFAULT_TITLE` | Yes | — | Must be non-empty |
| `DEFAULT_DESCRIPTION` | Yes | — | Must be non-empty |
| `DEFAULT_ROBOTS` | No | `"index, follow"` | `meta[name='robots']` |
| `OG_TYPE` | No | `"website"` | `og:type` |
| `OG_LOCALE` | No | `"en_US"` | `og:locale` |
| `OG_IMAGE_URL` | No | `""` | Optional; omitted when empty |
| `OG_IMAGE_ALT` | No | `""` | Optional; omitted when empty |
| `OG_IMAGE_WIDTH` | No | `"1200"` | Set `""` to omit (omitting key uses `"1200"`) |
| `OG_IMAGE_HEIGHT` | No | `"630"` | Set `""` to omit (omitting key uses `"630"`) |
| `TWITTER_CARD` | No | `"summary_large_image"` | `twitter:card` |

## `pages/<page>/route.json`

Declares the page's unique URL path (used by `routes.py` for both `<head>` and end-of-`<body>` `<b:if>`/`<b:elseif>` blocks). Only `"path"` is allowed; unknown keys, missing values, empty values, or duplicate paths fail the build.

```json
{
  "path": "/p/example.html"
}
```

- `pages/home/route.json` is required and must be `{"path": "/"}`.
- `"/"` is reserved for `pages/home/` and rejected in other folders.
- Built-in Blogger views (`error`, `archive`, `search`, and fallback `default` `<b:else/>`) are registered directly in `routes.py`.

## `pages/<page>/seo.json`

Values must be strings or `0`. Unknown keys (including `"path"`, which belongs in `route.json`) fail the build.

- Omit or `""` → inherits default (omits tag if default is empty)
- `0` or `"0"` → disables/omits that tag
- `canonical_url` / `og_url` starting with `data:` render `expr:href` / `expr:content`

```json
{
  "title": "{{DYNAMIC_NAME}} {{SEP}} {{WEBSITE_NAME}}",
  "description": "",
  "robots": "index, follow, max-image-preview:large",
  "canonical_url": "data:view.url.canonical",
  "og_type": "website",
  "og_locale": "en_US",
  "og_site_name": "{{WEBSITE_NAME}}",
  "og_url": "data:view.url.canonical",
  "image_url": "",
  "og_image_width": "",
  "og_image_height": "",
  "image_alt": "",
  "twitter_card": "summary_large_image",
  "schema_enabled": "1",
  "schema_context": "https://schema.org",
  "schema_type": "WebPage",
  "schema_url": "<data:view.url.canonical.jsonEscaped/>"
}
```

| Variable | Required | Default (home / page) | Output |
| :--- | :--- | :--- | :--- |
| `title` | No | `HOMEPAGE_TITLE` / `DEFAULT_TITLE` | `<title>`, `og:title`, `twitter:title`, JSON-LD `name` |
| `description` | No | `DEFAULT_DESCRIPTION` | `description`, `og:description`, `twitter:description`, JSON-LD `description` |
| `robots` | No | `DEFAULT_ROBOTS` | `meta[name='robots']` |
| `canonical_url` | No | `"data:view.url.canonical"` | `<link rel='canonical'>` |
| `og_type` | No | `OG_TYPE` | `og:type` |
| `og_locale` | No | `OG_LOCALE` | `og:locale` |
| `og_site_name` | No | `WEBSITE_NAME` | `og:site_name` |
| `og_url` | No | `"data:view.url.canonical"` | `og:url` |
| `image_url` | No | `OG_IMAGE_URL` | `og:image`, `twitter:image` |
| `og_image_width` | No | `OG_IMAGE_WIDTH` | `og:image:width` |
| `og_image_height` | No | `OG_IMAGE_HEIGHT` | `og:image:height` |
| `image_alt` | No | `OG_IMAGE_ALT` | `og:image:alt`, `twitter:image:alt` |
| `twitter_card` | No | `TWITTER_CARD` | `twitter:card` |
| `schema_enabled` | No | `"1"` | Set `0`/`"0"` to omit JSON-LD block |
| `schema_context` | No | `"https://schema.org"` | JSON-LD `@context` |
| `schema_type` | No | `"WebSite"` / `"WebPage"` | JSON-LD `@type` |
| `schema_url` | No | homepage / page canonical `.jsonEscaped` | JSON-LD `url` |

Also generated automatically via `routes.py`: `404`, archive, search (`noindex, follow`), and fallback `<b:else/>` (no JSON-LD).

## Head Tags (`tags.html`)

Both `global/tags.html` and `pages/<page>/tags.html` inject raw `<head>` markup directly into XML (not CDATA). `{{KEY}}` tokens and `<use href="#id"/>` icon checks run automatically, and each file is validated as an XML fragment with Blogger namespaces (`xmlns`, `xmlns:b`, `xmlns:data`, `xmlns:expr`).

```html
<link href='https://fonts.googleapis.com' rel='preconnect'/>
<link crossorigin='anonymous' href='https://fonts.gstatic.com' rel='preconnect'/>
<link href='https://fonts.googleapis.com/css2?family=Inter:wght@400;600&amp;display=swap' rel='stylesheet'/>
```

Use XHTML/XML syntax: self-close `<meta .../>` and `<link .../>`, escape `&` as `&amp;` in URLs, use explicit attribute values (e.g. `crossorigin='anonymous'`), and wrap inline `<script>` bodies containing `<`, `>`, or `&` in `//<![CDATA[ ... //]]>`.

## JavaScript Execution

Each non-empty `head.js` and `body.js` is emitted as its own standalone CDATA `<script type='text/javascript'>` block (no forced outer IIFE or `'use strict'`), so third-party snippets keep global scope. Empty or missing files emit nothing.

- **`head.js`** (`global/` and `pages/<page>/`): runs inside `<head>` before page CSS and before `<body>` exists (use for pre-DOM setup, anti-FOUC classes, or globals). If code in `head.js` needs the DOM, use `document.addEventListener('DOMContentLoaded', ...)`. Page `head.js` is scoped inside the route's `<head>` `<b:if>`/`<b:elseif>` branch.
- **`body.js`** (`global/` and `pages/<page>/`): runs at the end of `<body>`, right before `</body>`, so the DOM already exists and no ready wrapper is needed. Page `body.js` is scoped inside the shared end-of-`<body>` `<b:if>`/`<b:elseif>` block.
- `global/body.js` wraps its own variables in `(function () { 'use strict'; ... })();` so nothing leaks onto `window`.

## Rules & Gotchas

- All JavaScript lives in `head.js` or `body.js` (`global/global.js` and `pages/<page>/<page>.js` fail the build).
- Putting `"path"` in `seo.json` fails the build — declare `"path"` in `route.json`.
- Missing or empty `route.json` / `"path"` fails the build for `pages/home/` and any standalone page containing `seo.json`, `<page>.css`, `tags.html`, `head.js`, or `body.js`. An HTML-only standalone folder emits a warning and still writes `output/<page>.html`.
- No `]]>` inside CSS, `head.js`, or `body.js` files (breaks XML CDATA blocks).
- All `<use href="#id"/>` in `tags.html`, `head.js`, `body.js`, and page HTML must exist in `global/icons.svg` (note: `template.xml` itself is not checked).
- Optional missing/empty keys allowed by `build.py`: `OG_IMAGE_URL`, `OG_IMAGE_ALT`, `HOMEPAGE_LOGO_URL`.
- Any unresolved `{{...}}` fails the build (including inside `head.js` and `body.js`); escape literal braces in HTML as `&#123;&#123;...&#125;&#125;`.
- Use explicit XML boolean attributes (e.g. `hidden="hidden"`, not `hidden`).
- Removing a folder from `pages/` does not delete its old file in `output/` — clean `output/` manually.
- `REQUIRED_ROOT_IDS` in `build.py` (`{}` by default) can require a specific `id="..."` in a page's HTML.
