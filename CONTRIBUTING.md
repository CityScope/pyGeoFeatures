# Contributing to pygeofeatures

## 1. What goes here

| In | Out |
|---|---|
| downloading and reading geographic features (OpenStreetMap, buildings, land use, parks, water, streets, rail, stops, points of interest, terrain), their schemas | areas, H3, resampling (geohierarchy); census and statistics; drawing; **anything that reads GTFS** |

### Located data or statistics

This package holds geographic data with a clear location. Statistics and aggregated data belong in a census package.

| Question | Located data, here | Statistics, not here |
|---|---|---|
| What is one row or pixel? | one thing or one place | a total, mean, share or estimate of many things or people |
| What is its geometry? | its own shape or position | a zone or cell chosen to count in |
| Would another zoning change the value? | no | yes |

| Example | Where |
|---|---|
| building, road, school, fault, land use polygon | here |
| elevation model, one height per place, even with 30 m pixels | here |
| Vs30, as a published raster | here |
| population grid such as WorldPop (census counts spread over cells by a model), households per tract, income per municipality | statistics |
| GHSL (degree of urbanisation, built surface, building height) and WSF settlement year | statistics, a cell summarises the settlement inside it |
| mean elevation or number of schools per census zone | statistics, computed from the layers of this package |

The size of a pixel does not decide. A raster belongs here when its pixels measure the ground itself, such as elevation and Vs30.

The metrics per zone of `buildings` are at the limit and stay here. They only summarise the buildings of this package.

* An independent package on top of `geohierarchy`; its code and docs name no other package of ours.
* Search the dependencies before writing a function: shared code goes in the lowest package that needs it.
* Check `pyproject.toml` before adding a dependency.

## 2. Structure

| Folder or file | What |
|---|---|
| `src/pygeofeatures/osm/` | extracts, DuckDB reader, Overpass, choice of source, features, relations |
| `src/pygeofeatures/clients/` | clients of data services, shared by sources |
| `src/pygeofeatures/overture/` | every Overture type for an area, order of the sources of combined functions |
| `src/pygeofeatures/priority.py` | rules to combine sources |
| `src/pygeofeatures/buildings/` | building sources, `global_schema.json` |
| `src/pygeofeatures/landuse/` | parks, water, sea, protected areas, forest |
| `src/pygeofeatures/terrain/` | elevation |
| `src/pygeofeatures/geology/` | faults, Vs30, geological units, as published |
| `src/pygeofeatures/api_keys.py` | keys (only `terrain` needs one) |
| `src/pygeofeatures/cache.py` | cache folders |
| `src/pygeofeatures/schema.py`, `global_schema.json` | field definitions and validation |
| `src/pygeofeatures/transport/` | stations and roads with opening dates, matching of points; `streets/`, `railways/`, `transit_lines/` |
| `src/pygeofeatures/poi/` | points of interest and green areas |
| `src/pygeofeatures/education/` | schools and universities |
| `<topic>/{worldwide\|regions/<country>}/` | a source of a topic; made when it holds code |
| `examples/` | one folder per example, with its notebook, script and `data/`. Downloads and results go to `data/`, which git ignores. A private example has its own `.gitignore` with `*` |
| `tests/` | pytest, no network (network tests marked `network`, skipped by default) |
| `docs/` | guides, theory, `gen_api.py` (API pages) |
| `tools/check_large_files.py` | large-file check |
| `tools/docs_outputs.py` | outputs of the notebooks and result pages, kept in the release `docs-outputs` |
| `.github/workflows/` | `docs.yml` (Pages from `main`), `large_files.yml` |

## 3. Set up and test

```bash
uv sync --extra test
uv run pytest
uv run --no-project --with-requirements docs/requirements.txt --with-requirements requirements.txt mkdocs build --strict
python3 tools/check_large_files.py --untracked   # over 10 MB refused once, over 49 MB always
python3 tools/check_large_files.py --install     # as git pre-commit hook
```

## 4. Standards

### Only in this package

- Overpass only through `osm.choose_source`: no extract on disk and a very small area.
- A source returns the column names of its schema; global names are in `global_schema.json`.

### Add a buildings source

1. `buildings/regions/<country>/[<part>/]<source>/` with `__init__.py`, `loader.py`, `schema.json`.
2. `loader.load(aoi, cache_dir=None)`: cache in `buildings.cache_root(cache_dir)`, map uses with `map_use`, areas with `true_area_m2`, return `standardize(df, source, country)` (one row per building).
3. `schema.json`: `source` (`<iso2>_<name>`), `country` (ISO3), `name`, `url`, `license`, `coverage`, `coverage_bbox` (W, S, E, N), `api_key`, `use_map`, `fields` (how each unified field is obtained), `measurement`, `country_columns`.
4. `buildings/__init__.py`: `SOURCES["<key>"] = "regions.<country>.<source>"` and `BY_COUNTRY["<ISO3>"]`, most local first.
5. Offline test on a tiny fixture: unified columns, areas, floors.

Keep the source's use codes in `use_original`. Building stock is never rescaled to census totals.

### Add a protected areas source

1. `landuse/regions/<country>/<source>/` with `__init__.py` and the loader.
2. `LAYERS`: the service addresses. `load(aoi, layers=None, data_dir=None)`: ask only for the box of the area.
3. Return through `clients.protected_areas.frame` and `stack` (`kind`, `layer`, `name`, `type`, `strict`, geometry).
4. State publisher, page and licence in the module docstring; add the row to `docs/sources.md`.

<!-- shared standards: the same text in every repository -->

### Organising modules

- One folder per topic, one purpose per file. A name says what is inside: `h3_convolution.py`, not `helpers2.py`.
- Folders inside a package are layers too: general modules never import the specific ones, and no two modules import each other.
- `__init__.py` is the facade: a docstring that lists the modules, the public imports and `__all__`. No logic.
- Public functions first in the file, private helpers (`_name`) next to the function that uses them. Another module never imports a `_name`: make it public or move it.
- Keep apart: reading and downloading, computing, drawing, writing. Computing functions take tables and return tables.
- Country, city or source differences are data (a schema, a table, a settings object), not `if country == ...` in general code.
- A file near 1,000 lines becomes a folder with one file per topic and the same public names.
- New module: code file, its line in the facade, its test file, its docs. Then its row in *Structure* above.

### Code

| Topic | Practice |
|---|---|
| Size | files under about 1,000 lines, functions under about 100; a function does one thing |
| Names | full words in `snake_case`, classes in `CamelCase`, constants in `UPPER_CASE`; the unit at the end: `radius_m`, `headway_min`, `area_km2` |
| Types | on every argument and return value |
| Arguments | explicit, with safe defaults; more than about 6: a dataclass; never a mutable default |
| State | no global that changes; no environment variable, file or network read at import |
| Errors | fail early with a message that names the value and what was expected; never `except: pass`; catch only the error you expect |
| Missing data | absent or null, never 0 and never invented |
| Tables | Polars first, lazy or by columns; pandas only where a library needs it (GeoDataFrames); no Python loop over rows |
| Geometry | the coordinate system is explicit; distances and areas in a metric one, never in degrees |
| Buffers on cells | convolution on H3 (`geohierarchy.h3_convolution`), not geometric buffers |
| Speed | measure before optimising; GPU and compiled code optional, with a CPU path that gives the same numbers |
| Memory | process by chunks; write a table to a temporary name and rename it, so an interrupted run leaves no broken file |
| Randomness | a fixed seed as an argument |
| Messages | `logging` or `warnings` in library code; `print` only in scripts |
| Reuse | search this package and the ones below first; one implementation of each thing |
| Refactors | same results before and after; change every caller, leave no alias, wrapper or commented-out code |
| Paths and cache | `pathlib`; cache folder from an argument, an environment variable or a temporary folder; nothing hard-coded |
| Web | at least 0.5 s between calls, cached, with retries; stop when a site refuses |
| Dependencies | in `pyproject.toml`, heavy or rare ones as an extra imported inside the function; `uv.lock` updated |

Check: `uvx ruff check --select E9,F <changed files>` gives no new error.

### Docstrings and comments

Every module, class and public function has a Google docstring; private ones, one line.

```python
def walk_time(distance_m: float, speed_kmh: float = 5.0) -> float:
    """Minutes to walk a distance.

    Args:
        distance_m: Distance along the street, in metres.
        speed_kmh: Walking speed, in km/h.

    Returns:
        Time in minutes.

    Raises:
        ValueError: ``speed_kmh`` is not positive.
    """
    if speed_kmh <= 0:
        raise ValueError(f"speed_kmh must be positive, got {speed_kmh}")
    return 60 * distance_m / (1000 * speed_kmh)
```

- First line: what it does, in one sentence. Then only what the name and the types do not say: units, columns of a table, files written, a method's reference.
- For tables: the required columns and the ones returned.
- Comments give the reason for something unexpected. No dates, authors, history, or repetition of the code.

### Files

| Kind | Where |
|---|---|
| code, docs, small settings, small test data | tracked |
| downloads | the cache, never the repository |
| results, maps, figures, logs | untracked output folders |
| keys, passwords, server names, local paths | never, not even in a notebook output |
| private notes | `*.local.md`, ignored by git |

UTF-8, LF line ends, lower-case names without spaces. Over 10 MB a commit is refused once, over 49 MB always.

### Documentation

Markdown in `docs/`, built with Material for MkDocs.

| Page | Content |
|---|---|
| `README.md` | one line of purpose, install, table of Colab examples, link to the docs |
| `docs/index.md` | what the package is for, where to start |
| `docs/getting-started/` | installation, first result in a few lines |
| `docs/guide/` | how to do one thing per page, with code that runs |
| `docs/theory/` | formulas, meaning of each symbol, assumptions, defaults, references (`references.md`) |
| API reference | written by `docs/gen_api.py` from the docstrings; never by hand |
| `examples/<name>/<name>.ipynb` | Colab badge, install cell, **Area**, **Parameters**, one short text per step with its table or plot, map, download; runs by default in Cambridge, Massachusetts; run it before the upload of its outputs |

Git keeps the notebooks without outputs; the outputs and result pages are in the release `docs-outputs`, which the docs are built from.

```bash
uv tool install nbstripout && nbstripout --install   # once per clone: outputs stay on your disk, not in git
python3 tools/docs_outputs.py fetch                  # outputs of the release, to build the docs
python3 tools/docs_outputs.py upload                 # after running a notebook (needs `gh auth login`), before the push
```

A new page goes in `nav` of `mkdocs.yml`.

- Plain words, short sentences, tables, one idea per line. What it does now, not how it came to be. No praise, no repetition.
- A change of behaviour, argument or column changes its docs in the same pull request.
- Every link, path and command in the docs has been tried. `mkdocs build --strict` passes without warnings.

### Tests

- One `tests/test_<module>.py` per module, on small synthetic data whose right answer you can work out by hand.
- No network and no untracked file. A test that needs the network is marked and skipped by default.
- A bug fix comes with the test that failed before it. Test the edges: empty table, one row, nulls, border of the area.
- Slow tests are split so that they can run in parallel. A skipped test says why.

### Git

- Branch from `main`, one subject per pull request, a title that says what changes for the user.
- Do not mix a refactor with a change of results.

<!-- end of the shared standards -->
