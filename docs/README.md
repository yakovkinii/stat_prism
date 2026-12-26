# Building the docs

The StatPrism user guide is built with **Sphinx** + **MyST** (Markdown). It is hosted on
**Read the Docs**, which rebuilds automatically on every push (web only; see
`.readthedocs.yaml` at the repo root).

## Edit

Content lives in `docs/*.md`, `docs/data-processing/`, `docs/analyses/` and `docs/guides/`; the few
screenshots are in `docs/_static/img/`. Add new pages to the `toctree` of the relevant `index.md`.

## Build locally (optional)

```
pip install -r docs/requirements.txt
sphinx-build -b html docs docs/_build/html
```

Open `docs/_build/html/index.html`.

## Versions & languages

- Read the Docs maps git branches/tags to documentation versions.
- The guide is English first. The Ukrainian translation is in `docs/locales/uk` (gettext, one `.po` file
  per page) and is a separate RTD language. After editing a page, update it with
  `sphinx-build -b gettext docs docs/_build/gettext` and
  `sphinx-intl update -p docs/_build/gettext -l uk -d docs/locales --no-obsolete`.
