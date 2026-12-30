# How it works

| Step | Rule |
|---|---|
| Choice of extract | smallest [Geofabrik](references.md) region that covers the area (at most a share of 0.0001 of it outside); a file on disk of a region up to 3 times larger is used by `download_geofabrik` |
| Areas | a closed way is an area when `area=yes` or it has one of `AREA_KEYS`; `area=no` keeps a line |
| Relations | area when the outer ways close (inner ways are holes), else lines or points |
| Size of a request | geodesic area of the bounding box on the WGS 84 ellipsoid |
| Overpass | elements in the box and areas that hold its centre; calls at least 0.5 s apart |

## Lines from several sources

$$\text{add } \ell \iff \frac{\lvert \ell \setminus \bigcup_i B_r(k_i) \rvert}{\lvert \ell \rvert} \ge 0.5$$

$\ell$: a line of a worse source; $k_i$: the lines of better sources; $B_r$: buffer of $r$ = 20 m; $\lvert\cdot\rvert$: length. [All rules](../guide/priority.md).

## Buildings

$$\text{floors} = \max(\operatorname{round}(h / 3),\ 1)$$

$h$: height in metres; 3 m per floor. Floor area $A$: the source's; else footprint × floors (from the source, else from $h$); else the footprint.

### Footprints by priority

A footprint $p$ of source $k$ is added when

$$d(p, q) > b \quad \text{for every } q \in K_{k-1}$$

| Symbol | Meaning |
|---|---|
| $d$ | distance between two polygons in metres, 0 when they touch or overlap |
| $b$ | buffer, 5 m |
| $K_{k-1}$ | footprints kept from the better sources |

Inside one source a footprint is deleted when it shares more than 0.5 % of its area, or of the other area, with a larger one. Between two cadasters the better one stays.

### Height by priority

A source building $q$ gives its values to a footprint $p$ when

$$|p \cap q| \ge 0.5\,|p|$$

$|\cdot|$ is an area. With several, the one with the largest $|p \cap q|$ gives the values. A small piece of a large building gives none.

Height from floors is $h = n F_s$, with

$$F_s = \begin{cases} \dfrac{1}{N_s} \sum_{i=1}^{N_s} \dfrac{h_i}{n_i} & N_s > N_{min} \\ F_0 & N_s \le N_{min} \end{cases}$$

| Symbol | Meaning |
|---|---|
| $h$, $n$ | height in metres and floors above ground |
| $s$ | step: cadaster, then Overture and OpenStreetMap together |
| $N_s$ | footprints with a valid pair $(h_i, n_i)$ in the sources up to $s$ |
| $h_i$, $n_i$ | pair of footprint $i$, both from the best of those sources that has both |
| $N_{min}$ | 50 |
| $F_0$ | 3 m |

A pair is valid when both are positive and $2 \le h_i / n_i \le 6$ m. Other pairs are only left out of $F_s$. GEM-15, GlobalBuildingAtlas and Microsoft have no floors, so floors stay null for them. A height nobody has stays null, also the ones GlobalBuildingAtlas would fill with `fill_heights`. `built_area_m2` is computed again from the new floors or height unless the source gave a floor area.

### Heights from a 15 m surface model

A pixel of 15 m usually holds several buildings and part of a street. Its height above ground is close to the sum of the heights of its buildings, each times the share of the pixel it covers,

$$z_p = \mathrm{DSM}_p - \mathrm{DTM}_p \approx \sum_i a_{pi}\, h_i$$

`unmix.unmix_heights` solves all the buildings together,

$$\min_h \sum_p \Big(z_p - \sum_i a_{pi} h_i\Big)^2 + \lambda^2 \sum_i (h_i - m_i)^2$$

| Symbol | Meaning |
|---|---|
| $a_{pi}$ | share of pixel $p$ covered by building $i$ |
| $m_i$ | mean of the pixels of building $i$, weighted by $a_{pi}$ |
| $\lambda$ | 0.5 |

Heights under 1 m stay null.
