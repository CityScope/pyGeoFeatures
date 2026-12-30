# Schools and universities

```python
from pygeofeatures import education

schools = education.load_osm((-71.11, 42.36, -71.09, 42.37))   # worldwide
both = education.load_schools((-71.11, 42.36, -71.09, 42.37))   # several sources
spain = education.load_spain((-2.49, 36.82, -2.43, 36.86))     # official list
```

`load_schools` joins the sources by [priority](priority.md). `load_overture` reads school grounds and places of [Overture](overture.md), without ownership or students.

| Column | Scope | Content |
|---|---|---|
| `name`, `source`, `source_id` | global | - |
| `ownership` | global | `public` or `private` |
| `level_early`, `level_primary`, `level_secondary`, `level_university`, `level_other_tertiary` | global | levels taught; null = not stated |
| `students` | global | number of students; null = not stated |
| `es_formacion_profesional` | Spain | vocational training |
| `es_concertado` | Spain | privately run, publicly funded |
| `es_center_type` | Spain | type of centre |

| Source | Levels | Ownership | Students |
|---|---|---|---|
| OpenStreetMap | `isced:level`, else `amenity` or `school` | `operator:type` | `students` |
| Spain | state register, by province (`detail=True`) | yes | none |

Spain: non-university centres only. Vocational training is not split by level, so it sets neither `level_secondary` nor `level_other_tertiary`.
