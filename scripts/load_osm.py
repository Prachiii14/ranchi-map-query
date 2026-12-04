"""Load Ranchi OSM data into a DuckDB file. Run once from project root:
python scripts/load_osm.py"""
import os
import duckdb
import geopandas as gpd
import osmnx as ox
import pandas as pd
from dotenv import load_dotenv

load_dotenv()
PLACE = "Ranchi, Jharkhand, India"
DB_PATH = os.getenv("DB_PATH", "data/ranchi.duckdb")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
con = duckdb.connect(DB_PATH)
con.execute("INSTALL spatial; LOAD spatial;")

AMENITIES = ["hospital", "clinic", "pharmacy", "school", "college", "university", "bank",
             "atm", "restaurant", "fuel", "police", "bus_station", "place_of_worship", "marketplace"]

def save(gdf, table, cols):
    """gdf in EPSG:4326. Stores geom (4326, for the map) and geom_m (EPSG:32645, metres)."""
    df = pd.DataFrame({c: gdf[c].values for c in cols})
    df["wkb"] = gdf.geometry.apply(lambda g: g.wkb).values
    df["wkb_m"] = gdf.to_crs(32645).geometry.apply(lambda g: g.wkb).values
    con.register("tmp", df)
    names = ", ".join(cols)
    con.execute(f"""CREATE OR REPLACE TABLE {table} AS
        SELECT {names}, ST_GeomFromWKB(wkb) AS geom, ST_GeomFromWKB(wkb_m) AS geom_m FROM tmp""")
    con.unregister("tmp")
    print(f"{table}: {len(gdf)} rows")

# --- places (points; polygons -> centroids)
raw = ox.features_from_place(PLACE, tags={"amenity": AMENITIES}).reset_index()
raw = raw.to_crs(32645)
raw["geometry"] = raw.geometry.centroid
raw = raw.to_crs(4326)
places = gpd.GeoDataFrame({
    "osm_id": raw["id"] if "id" in raw else raw["osmid"],
    "name": raw.get("name"),
    "amenity": raw["amenity"],
}, geometry=raw.geometry, crs=4326)
save(places, "places", ["osm_id", "name", "amenity"])

# --- roads
G = ox.graph_from_place(PLACE, network_type="drive")
r = ox.graph_to_gdfs(G, nodes=False).reset_index()
first = lambda v: v[0] if isinstance(v, list) else v
roads = gpd.GeoDataFrame({
    "name": r["name"].apply(first), "highway": r["highway"].apply(first), "length_m": r["length"],
}, geometry=r.geometry, crs=4326)
save(roads, "roads", ["name", "highway", "length_m"])

# --- admin areas
try:
    adm = ox.features_from_place(PLACE, tags={"boundary": "administrative"}).reset_index()
    adm = adm[adm.geometry.type.isin(["Polygon", "MultiPolygon"])]
    areas = gpd.GeoDataFrame({"name": adm.get("name"), "admin_level": adm.get("admin_level")},
                             geometry=adm.geometry, crs=4326)
    save(areas, "admin_areas", ["name", "admin_level"])
except Exception as e:
    print("admin_areas skipped:", e)

con.close()
print("Done ->", DB_PATH)