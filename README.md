# Blogger Build

Build script and SEO generator for maintaining Blogger themes and static pages as separate source files instead of editing one large XML file.

![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/dependencies-none-10B981?style=flat-square)
![Output](https://img.shields.io/badge/output-XML%20%26%20HTML-FF5722?style=flat-square&logo=blogger&logoColor=white)

## What it does

- Splits a Blogger theme into `template.xml`, `global/` (CSS, JS, SVG sprite, config), `SEO/`, and `pages/`.
- Bundles CSS into `<style>` blocks, wraps JS in a single IIFE, inlines `icons.svg`, and leaves `template.xml` untouched.
- Generates `<b:if>` / `<b:elseif>` SEO tags (meta, canonical, Open Graph, Twitter Card, JSON-LD) from `SEO/config.json` and per-page `seo.json` files.
- Replaces `{{KEY}}` with HTML-escaped config values and `{{href:KEY}}` with `mailto:`, `tel:`, or `https://wa.me/` URLs.
- Checks template markers, `]]>` inside CDATA blocks, SVG `<use href="#id">` references, duplicate or circular config keys, leftover placeholders, and XML validity before writing anything to `output/`.
- Uses only the Python 3 standard library.

## Usage

Requires Python 3.9+.

```bash
python3 build.py            # build output/theme.xml and output/<page>.html
python3 SEO/seo.py --check  # validate SEO configs only
python3 SEO/seo.py          # print generated <!-- {{SEO_TAGS}} --> block
```

Sample output:

```text
Build succeeded:
[ * ]  output/theme.xml     |  70.2 KB  [UPDATED]
[ 1 ]  output/contact.html  |   4.5 KB  [UNCHANGED]
```

## Layout

```text
.
├── build.py          # asset bundler, token hydrator, validator
├── build.md          # full variable, marker, and edge-case reference
├── template.xml      # base Blogger XML with 7 markers
├── global/
│   ├── config.json   # site variables
│   ├── global.css    # shared styles
│   ├── global.js     # shared scripts
│   └── icons.svg     # <symbol id="..."> sprite
├── SEO/
│   ├── config.json   # global SEO defaults
│   └── seo.py        # per-route SEO tag generator
├── pages/
│   ├── home/         # home.html, home.css, optional seo.json
│   └── contact/      # standalone page example (.html, .css, .js, seo.json)
└── output/           # generated files (ignored by git)
```

## Adding a page

Add a directory under `pages/<name>/`. Folders named `home`, starting with `.`, or starting with `__` are skipped.

```text
pages/about/
├── about.html   # written to output/about.html
├── about.css    # optional, injected into <!-- {{CUSTOM_PAGES_CSS}} -->
├── about.js     # optional, bundled into /* {{APP_JS}} */
└── seo.json     # optional, adds a <b:elseif> SEO branch
```

Minimal `pages/about/seo.json`:

```json
{
  "path": "/p/about.html",
  "title": "About {{SEP}} {{WEBSITE_NAME}}",
  "description": "About page description."
}
```

Run `python3 build.py` after making changes.

## Deploying to Blogger

1. Run `python3 build.py`.
2. In Blogger, go to **Theme → Edit HTML** (or **Restore**) and upload `output/theme.xml`.
3. Create or open each standalone page in HTML view and paste the matching file from `output/` (e.g. `output/contact.html`).

## Reference

See [build.md](./build.md) for every config key, marker, token rule, fallback default, and validation edge case.
