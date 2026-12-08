"""Franchise identifiers in the 1999–2025 snapshot."""

TEAMS = {
    "ARI": "Cardinals",
    "ATL": "Falcons",
    "BAL": "Ravens",
    "BUF": "Bills",
    "CAR": "Panthers",
    "CHI": "Bears",
    "CIN": "Bengals",
    "CLE": "Browns",
    "DAL": "Cowboys",
    "DEN": "Broncos",
    "DET": "Lions",
    "GB": "Packers",
    "HOU": "Texans",
    "IND": "Colts",
    "JAX": "Jaguars",
    "KC": "Chiefs",
    "LA": "Rams",
    "LAC": "Chargers",
    "LV": "Raiders",
    "MIA": "Dolphins",
    "MIN": "Vikings",
    "NE": "Patriots",
    "NO": "Saints",
    "NYG": "Giants",
    "NYJ": "Jets",
    "PHI": "Eagles",
    "PIT": "Steelers",
    "SEA": "Seahawks",
    "SF": "49ers",
    "TB": "Buccaneers",
    "TEN": "Titans",
    "WAS": "Washington franchise",
}
ALIASES = {"LAR": "LA", "STL": "LA", "OAK": "LV", "SD": "LAC", "JAC": "JAX", "WSH": "WAS"}

HISTORY = {
    "LA": [(1999, 2015, "St. Louis Rams"), (2016, 2025, "Los Angeles Rams")],
    "LV": [(1999, 2019, "Oakland Raiders"), (2020, 2025, "Las Vegas Raiders")],
    "LAC": [(1999, 2016, "San Diego Chargers"), (2017, 2025, "Los Angeles Chargers")],
    "WAS": [
        (1999, 2019, "Washington Redskins"),
        (2020, 2021, "Washington Football Team"),
        (2022, 2025, "Washington Commanders"),
    ],
}


def franchise(code):
    return ALIASES.get(code, code)
