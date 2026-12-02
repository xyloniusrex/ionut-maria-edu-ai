"""Static geographic reference data for the "map" diagram template —
real coordinates, not anything reconstructed from a model's memory, so a
generated map is actually accurate rather than a plausible-looking guess.

`ROMANIA_BORDER` is a simplified polygon (44 vertices, (lon, lat) pairs)
sourced from the public-domain johan/world.geo.json dataset
(countries/ROU.geo.json, itself derived from Natural Earth) — verified by
plotting it and checking known cities land in the right place relative to
the outline before trusting it.

`KNOWN_PLACES` maps a Romanian place name to either a single (lon, lat)
point (cities, mountain ranges, the Danube Delta, the Black Sea) or a
short polyline of (lon, lat) waypoints (rivers) — schematically correct
(right region, right general course) rather than survey-precise, which is
the right bar for a primary-grade geography illustration. Only names in
this dict can ever appear on a generated map: the model picks which named
places are relevant to a slide, but never supplies — or can corrupt —
their actual position.
"""

from typing import Dict, List, Tuple, Union

RomaniaPoint = Tuple[float, float]
RomaniaPath = List[RomaniaPoint]

ROMANIA_BORDER: RomaniaPath = [
    (22.710531, 47.882194), (23.142236, 48.096341), (23.760958, 47.985598),
    (24.402056, 47.981878), (24.866317, 47.737526), (25.207743, 47.891056),
    (25.945941, 47.987149), (26.19745, 48.220881), (26.619337, 48.220726),
    (26.924176, 48.123264), (27.233873, 47.826771), (27.551166, 47.405117),
    (28.12803, 46.810476), (28.160018, 46.371563), (28.054443, 45.944586),
    (28.233554, 45.488283), (28.679779, 45.304031), (29.149725, 45.464925),
    (29.603289, 45.293308), (29.626543, 45.035391), (29.141612, 44.82021),
    (28.837858, 44.913874), (28.558081, 43.707462), (27.970107, 43.812468),
    (27.2424, 44.175986), (26.065159, 43.943494), (25.569272, 43.688445),
    (24.100679, 43.741051), (23.332302, 43.897011), (22.944832, 43.823785),
    (22.65715, 44.234923), (22.474008, 44.409228), (22.705726, 44.578003),
    (22.459022, 44.702517), (22.145088, 44.478422), (21.562023, 44.768947),
    (21.483526, 45.18117), (20.874313, 45.416375), (20.762175, 45.734573),
    (20.220192, 46.127469), (21.021952, 46.316088), (21.626515, 46.994238),
    (22.099768, 47.672439), (22.710531, 47.882194),
]

_CITIES: Dict[str, RomaniaPoint] = {
    "București": (26.10, 44.43),
    "Cluj-Napoca": (23.60, 46.77),
    "Timișoara": (21.23, 45.75),
    "Iași": (27.58, 47.16),
    "Constanța": (28.65, 44.18),
    "Craiova": (23.80, 44.33),
    "Brașov": (25.61, 45.66),
    "Galați": (28.04, 45.45),
    "Ploiești": (26.02, 44.94),
    "Oradea": (21.93, 47.07),
    "Brăila": (27.98, 45.27),
    "Arad": (21.32, 46.18),
    "Pitești": (24.87, 44.86),
    "Sibiu": (24.15, 45.80),
    "Bacău": (26.91, 46.57),
    "Târgu Mureș": (24.55, 46.54),
    "Baia Mare": (23.58, 47.66),
    "Buzău": (26.82, 45.15),
    "Satu Mare": (22.89, 47.79),
    "Suceava": (26.25, 47.65),
    "Deva": (22.92, 45.88),
    "Alba Iulia": (23.57, 46.07),
    "Drobeta-Turnu Severin": (22.66, 44.63),
    "Tulcea": (28.80, 45.18),
    "Reșița": (21.89, 45.30),
}

_MOUNTAINS: Dict[str, RomaniaPoint] = {
    "Carpații Meridionali": (24.0, 45.4),
    "Carpații Orientali": (25.8, 46.8),
    "Munții Apuseni": (22.8, 46.5),
    "Munții Făgăraș": (24.74, 45.60),
    "Munții Bucegi": (25.45, 45.40),
    "Munții Retezat": (22.85, 45.37),
}

_RIVERS: Dict[str, RomaniaPath] = {
    "Dunărea": [
        (21.38, 44.82), (22.41, 44.70), (22.66, 44.63), (22.93, 43.99),
        (25.97, 43.88), (27.33, 44.20), (27.98, 45.27), (28.04, 45.45),
        (28.80, 45.18), (29.66, 45.16),
    ],
    "Oltul": [(25.80, 46.36), (24.3, 45.7), (24.37, 45.1), (24.36, 44.43), (24.87, 43.75)],
    "Mureșul": [(25.0, 46.75), (24.55, 46.54), (23.57, 46.07), (22.9, 45.88), (21.32, 46.18)],
}

_REGIONS: Dict[str, RomaniaPoint] = {
    "Transilvania": (24.0, 46.5),
    "Moldova": (26.8, 47.0),
    "Muntenia": (25.8, 44.6),
    "Oltenia": (23.8, 44.5),
    "Dobrogea": (28.3, 44.3),
    "Banat": (21.5, 45.6),
    "Maramureș": (24.0, 47.7),
    "Crișana": (22.0, 46.8),
}

_OTHER: Dict[str, RomaniaPoint] = {
    "Marea Neagră": (29.3, 44.0),
    "Delta Dunării": (29.3, 45.1),
}

KNOWN_PLACES: Dict[str, Union[RomaniaPoint, RomaniaPath]] = {
    **_CITIES, **_MOUNTAINS, **_RIVERS, **_REGIONS, **_OTHER,
}

# Exposed separately so diagram_subagent can tell the model which names are
# cities/points (draw as a pin) vs. rivers (draw as a line) when prompting.
CITY_NAMES = sorted(_CITIES)
MOUNTAIN_NAMES = sorted(_MOUNTAINS)
RIVER_NAMES = sorted(_RIVERS)
REGION_NAMES = sorted(_REGIONS)
OTHER_NAMES = sorted(_OTHER)


def is_path(name: str) -> bool:
    return name in _RIVERS
