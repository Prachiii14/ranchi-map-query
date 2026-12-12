SCHEMA = """
Database: DuckDB with the spatial extension (PostGIS-like functions), OpenStreetMap data for Ranchi, India.
Every table has TWO geometry columns:
  geom   = WGS84 lon/lat (use ONLY for output/map)
  geom_m = projected, units are METRES (use for ALL distance/buffer/within logic)

TABLE places(osm_id, name VARCHAR, amenity VARCHAR, geom, geom_m)   -- points
  amenity values: hospital, clinic, pharmacy, school, college, university, bank, atm,
  restaurant, fuel, police, bus_station, place_of_worship, marketplace
TABLE roads(name VARCHAR, highway VARCHAR, length_m DOUBLE, geom, geom_m)   -- lines
  highway values: motorway, trunk, primary, secondary, tertiary, residential, ...
TABLE admin_areas(name VARCHAR, admin_level VARCHAR, geom, geom_m)   -- polygons
"""

RULES = """
Rules:
- Output ONE DuckDB SELECT query only. No explanation, no markdown fences.
- Always select the column `geom` (lon/lat) for anything that should appear on the map, plus `name` when available.
- When selecting from `places`, also select `amenity` (it colours the map pins).
- Distances in metres: ST_DWithin(a.geom_m, b.geom_m, 500) or ST_Distance(a.geom_m, b.geom_m).
- Never put geom_m in the final SELECT list.
- Use only the tables above. Never modify data.
- User may write Hindi, English or Hinglish. Interpret meaning, answer in SQL.
- Do NOT add a LIMIT unless the user asks for a specific number (e.g. 'nearest 5', 'top 3'). The server already caps results.
"""

EXAMPLES = """
Q: Ranchi mein saare hospitals dikhao
SQL: SELECT name, geom FROM places WHERE amenity='hospital'

Q: schools within 1 km of a hospital
SQL: SELECT DISTINCT s.name, s.geom FROM places s JOIN places h ON h.amenity='hospital' AND ST_DWithin(s.geom_m, h.geom_m, 1000) WHERE s.amenity='school'

Q: hospitals that are more than 500 m away from any primary road
SQL: SELECT h.name, h.geom FROM places h WHERE h.amenity='hospital' AND NOT EXISTS (SELECT 1 FROM roads r WHERE r.highway='primary' AND ST_DWithin(h.geom_m, r.geom_m, 500))

Q: kitne ATM hain?
SQL: SELECT COUNT(*) AS total FROM places WHERE amenity='atm'
"""

def build_context(history=None, loc=None) -> str:
    parts = []
    if history:
        parts.append("Earlier in this conversation:")
        for h in history:
            parts.append(f"Q: {h['question']}\nSQL: {h['sql']}")
        parts.append(
            "If the new question refers to earlier results (e.g. 'inme se', 'unme se', 'those', 'wahi', 'same ones'), "
            "build on the most recent SQL by copying its FROM/WHERE conditions from the BASE tables and adding the new "
            "condition (its output has no geom_m column, so do not select from it). "
            "If the new question is standalone, ignore the earlier ones.")
    if loc:
        parts.append(
            f"User's current location: lon/lat point = ST_Point({loc['lng']}, {loc['lat']}); "
            f"in metres (use with geom_m) = ST_Point({loc['x']}, {loc['y']}). "
            "For 'near me', 'mere paas', 'nearest' use ST_Distance(t.geom_m, ST_Point(x, y)) or "
            "ST_DWithin(t.geom_m, ST_Point(x, y), metres) with the metre point above. "
            "For 'nearest' ORDER BY that distance and LIMIT 1 (or the number asked). "
            "You may also select ROUND(ST_Distance(t.geom_m, ST_Point(x, y))) AS dist_m.")
    return ("\n".join(parts) + "\n") if parts else ""


def build_prompt(question: str, context: str = "", city: str = "Ranchi") -> str:
    schema = SCHEMA.replace("Ranchi", city)
    return f"{schema}\n{RULES}\nExamples:\n{EXAMPLES}\n{context}\nQ: {question}\nSQL:"


def build_fix_prompt(question: str, bad_sql: str, error: str, context: str = "", city: str = "Ranchi") -> str:
    schema = SCHEMA.replace("Ranchi", city)
    return (f"{schema}\n{RULES}\n{context}\n"
            f"The user asked: {question}\n"
            f"You wrote this SQL:\n{bad_sql}\n"
            f"It failed with this error:\n{error}\n"
            f"Write a corrected DuckDB SELECT query. Output the SQL only.\nSQL:")
