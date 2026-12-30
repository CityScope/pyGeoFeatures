# Sources

"-": not recorded or no loader.

## Buildings

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | GlobalBuildingAtlas (TU Munich) | Footprint and modelled height of every building | see module | <https://doi.org/10.5194/essd-17-6647-2025> | `pygeofeatures.buildings.worldwide.gba` | implemented |
| Worldwide | Overture Maps | Footprints; use, floors and height where the underlying source has them | ODbL | <https://docs.overturemaps.org/guides/buildings/> | `pygeofeatures.buildings.worldwide.overture` | implemented |
| Worldwide | OpenStreetMap | Footprints, height, levels, use, start date where mapped | ODbL | <https://wiki.openstreetmap.org/wiki/Key:building> | `pygeofeatures.buildings.worldwide.osm` | implemented |
| Worldwide | Microsoft Global ML Building Footprints | Footprints; heights in part of the world | ODbL | <https://github.com/microsoft/GlobalMLBuildingFootprints> | `pygeofeatures.buildings.worldwide.microsoft` | implemented |
| Worldwide | GHS-BUILT-H R2023A (European Commission, JRC) | Average building height of cells of about 100 m, 2018 | CC BY 4.0 | <https://registry.opendata.aws/ghs-built-h/> | `pygeofeatures.buildings.worldwide.ghsl_height` | implemented |
| Germany | LoD2 (LGV) | Buildings, Hamburg, building, latest, CityGML | dl-de/by-2.0 | https://suche.transparenz.hamburg.de/dataset?q=LoD2-DE%20Hamburg | `pygeofeatures.buildings.regions.germany.hamburg.lod2` | implemented, not verified (earlier; unchanged) |
| Spain | INSPIRE buildings of the state cadastre (Dirección General del Catastro) | Buildings: outline, floors, use, year, dwellings, building, current, GML by Atom | - | https://www.catastro.hacienda.gob.es/INSPIRE/Buildings/ES.SDGC.BU.atom.xml | `pygeofeatures.buildings.regions.spain.catastro` | implemented |
| Spain | Their own cadastres (provincial governments) | Buildings of Navarre and the Basque provinces, building, current, GML | - | Navarre `https://filescartografia.navarra.es/2_CARTOGRAFIA_TEMATICA/2_7_CATASTRO/2_7_3_INSPIRE_ATOM/2_7_3_2_BU/Buildings_DatasetATOM_Navarra.xml` ; Gipuzkoa `https://b5m.gipuzkoa.eus/inspire/download/GML/ES.GFA.BU.zip` ; Araba `https://geo.araba.eus/deskargak/INSPIRE/BU/GML/25830/BU_25830_GML.zip` ; Bizkaia `https://apli.bizkaia.eus/apps/Danok/INSPIRE/buildings.xml` | `pygeofeatures.buildings.regions.spain.navarra`, `pygeofeatures.buildings.regions.spain.euskadi` | implemented |
| Canada | City of Toronto, 3D Massing (latest yearly shapefile, WGS84) | Buildings, City of Toronto (the rest of the metro area: GBA) | Open Government Licence - Toronto | https://open.toronto.ca/dataset/3d-massing/ | `pygeofeatures.buildings.regions.canada.toronto.massing` | implemented |
| USA | USACE National Structure Inventory (NSI) 2022, one point per structure | Buildings, United States (all structures; footprints from Bing / USA Structures) | Public (US federal) | https://nsi.sec.usace.army.mil/nsiapi/structures?fips=<county FIPS> | `pygeofeatures.buildings.regions.usa.nsi` | implemented |

## Land use and protected areas

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | Overture Maps | Parks, water, sea, protected areas, forest, uses | per source | <https://docs.overturemaps.org/> | `pygeofeatures.landuse.worldwide.overture` | implemented |
| Worldwide | OpenStreetMap | Parks, water, protected areas, forest, sea | ODbL | <https://download.geofabrik.de/> | `pygeofeatures.landuse.worldwide.osm` | implemented |
| Spain | Inventory of protected natural areas (ENP) and Natura 2000, end of 2025 (Ministry for the Ecological Transition) | Protected areas, polygon, 2025, shapefile, GML | - | `https://www.miteco.gob.es/content/dam/miteco/es/biodiversidad/servicios/banco-datos-naturaleza/enp/Enp2025_shp.zip` ; `.../3-rn2000/PS.Natura2000_2025_gml.zip` | `pygeofeatures.landuse.regions.spain.miteco` | implemented and verified |
| Spain | OpenStreetMap extract (the sea from the coastline) (OpenStreetMap) | Parks, water, forest, sea, polygon, current, PBF | - | <https://download.geofabrik.de/> | `pygeofeatures.landuse.worldwide.osm` | implemented and verified |

## Education

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | Overture Maps | School grounds and places | per source | <https://docs.overturemaps.org/> | `pygeofeatures.education.worldwide.overture` | implemented |
| Worldwide | OpenStreetMap | Schools, kindergartens, colleges, universities | ODbL | <https://download.geofabrik.de/> | `pygeofeatures.education.worldwide.osm` | implemented |
| Spain | State register of non-university centres (Ministry of Education) | Centres, ownership, levels, vocational training | not stated | <https://www.educacion.gob.es/centros/> | `pygeofeatures.education.regions.spain.rcd` | implemented |
| Spain | Education services (Eurostat GISCO, from the register) | Locations | not stated for Spain | <https://gisco-services.ec.europa.eu/pub/education/> | the same | implemented |

## Terrain

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | OpenTopography | Elevation GeoTIFF: COP30 (default), COP90, SRTMGL1, SRTMGL3, AW3D30 | per model, see publisher | <https://opentopography.org> | `pygeofeatures.terrain` | free API key |
| Worldwide | Copernicus DEM GLO-30 (AWS Open Data) | Surface elevation, 30 m | Copernicus DEM licence, free with attribution | <https://registry.opendata.aws/copernicus-dem/> | `pygeofeatures.terrain.copernicus_dem` | implemented |
| Worldwide | FABDEM V1-2 (University of Bristol and Fathom) | Bare earth elevation, 30 m | CC BY-NC-SA 4.0, non commercial | <https://data.bris.ac.uk/data/dataset/s5hqmjcdj8yo2ibzi9b4ew3sn> | `pygeofeatures.terrain.fabdem` | implemented |
| Worldwide | GEM-15 v1.1 (Google Research) | Bare earth and surface elevation, 15 m | CC BY 4.0, "This dataset is produced by Google" | <https://developers.google.com/earth-engine/datasets/catalog/projects_climate-and-sustainability_assets_gem-15_v1_1> | `pygeofeatures.terrain.gem15` | implemented |
| Worldwide | GEDTM30 v1.2 (OpenGeoHub) | Bare earth elevation, 30 m | CC BY 4.0 | <https://github.com/openlandmap/GEDTM30> | `pygeofeatures.terrain.gedtm30` | implemented |

## Geology

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | GEM Global Active Faults | Fault traces | CC BY-SA 4.0 | <https://github.com/GEMScienceTools/gem-global-active-faults> | `pygeofeatures.geology.faults.worldwide.gem` | implemented |
| Worldwide | Slab2 (USGS) | Subduction interface depth, dip, strike | Public domain | <https://www.sciencebase.gov/catalog/item/5aa1b00ee4b0b1c392e86467> | `pygeofeatures.geology.faults.worldwide.slab2` | implemented |
| Worldwide | USGS global Vs30 | Vs30, 30 arc seconds | Public domain | <https://earthquake.usgs.gov/data/vs30/> | `pygeofeatures.geology.vs30` | implemented |
| Worldwide | Macrostrat | Geological map units | CC BY 4.0 | <https://macrostrat.org> | `pygeofeatures.geology.units` | implemented |

## Transport

| Country | Source | What | Licence | URL | Loader | Status |
|---|---|---|---|---|---|---|
| Worldwide | Overture Maps | Streets, roads, tracks, stations, stops | per source | <https://docs.overturemaps.org/> | `pygeofeatures.transport` | implemented |
| Worldwide | Overture Maps | Points of interest, green areas | per source | <https://docs.overturemaps.org/> | `pygeofeatures.poi` | implemented |
| Worldwide | OpenStreetMap | Streets and paths | ODbL | <https://download.geofabrik.de/> | `pygeofeatures.transport.streets` | implemented |
| Worldwide | OpenStreetMap | Rail, metro and tram tracks | ODbL | <https://download.geofabrik.de/> | `pygeofeatures.transport.railways` | implemented |
| Worldwide | OpenStreetMap, Wikidata | Stations, stops, roads and opening dates | ODbL; CC0 | <https://query.wikidata.org/> | `pygeofeatures.transport` | implemented |
