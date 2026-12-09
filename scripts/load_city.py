"""Build a DuckDB file for another city. Run from the project root:
python scripts/load_city.py "Jamshedpur, Jharkhand, India" jamshedpur"""
import os, sys
import duckdb
import geopandas as gpd
import osmnx as ox
import pandas as pd

if len(sys.argv) != 3:
    sys.exit('usage: python scripts/load_city.py "<place name>" <slug>')
place, slug = sys.argv[1], sys.argv[2]
ox.settings.use_cache = True
ox.settings.requests_timeout = 600
os.makedirs("data", exist_ok=True)
path = os.path.join("data", f"{slug}.duckdb")
if os.path.exists(path):
    os.remove(path)
con = duckdb.connect(path)
con.execute("INSTALL spatial; LOAD spatial;")

AMENITIES = ["hospital", "clinic", "pharmacy", "school", "college", "university", "bank",
             "atm", "restaurant", "fuel", "police", "bus_station", "place_of_worship", "marketplace"]

def save(gdf, table, cols):
    """gdf in EPSG:4326. Stores geom (4326, for the map) and geom_m (EPSG:32645, metres)."""
    df = pd.DataFrame({c: gdf[c].values for c in cols})
    df["wkb"] = gdf.geometry.apply(lambda g: g.wkb).values
    df["wkb_m"] = gdf.to_crs(32645).geometry.apply(lambda g: g.wkb).values
    con.register("tmp", df)
    con.execute(f"""CREATE OR REPLACE TABLE {table} AS
        SELECT {', '.join(cols)}, ST_GeomFromWKB(wkb) AS geom, ST_GeomFromWKB(wkb_m) AS geom_m FROM tmp""")
    con.unregister("tmp")
    print(f"{table}: {len(gdf)} rows")

# area to download: the city boundary, or a 12 km circle if OSM gives only a point
poly = ox.geocode_to_gdf(place).geometry.iloc[0]
if poly.geom_type not in ("Polygon", "MultiPolygon"):
    poly = gpd.GeoSeries([poly.centroid], crs=4326).to_crs(32645).buffer(12000).to_crs(4326).iloc[0]
    print("No boundary polygon found: using a 12 km circle around the centre")

raw = ox.features_from_polygon(poly, tags={"amenity": AMENITIES}).reset_index()
raw = raw.to_crs(32645)
raw["geometry"] = raw.geometry.centroid
raw = raw.to_crs(4326)
places = gpd.GeoDataFrame({
    "osm_id": raw["id"] if "id" in raw else raw["osmid"],
    "name": raw.get("name"),
    "amenity": raw["amenity"],
}, geometry=raw.geometry, crs=4326)
save(places, "places", ["osm_id", "name", "amenity"])

G = ox.graph_from_polygon(poly, network_type="drive")
r = ox.graph_to_gdfs(G, nodes=False).reset_index()
first = lambda v: v[0] if isinstance(v, list) else v
roads = gpd.GeoDataFrame({
    "name": r["name"].apply(first), "highway": r["highway"].apply(first), "length_m": r["length"],
}, geometry=r.geometry, crs=4326)
save(roads, "roads", ["name", "highway", "length_m"])

try:
    adm = ox.features_from_polygon(poly, tags={"boundary": "administrative"}).reset_index()
    adm = adm[adm.geometry.type.isin(["Polygon", "MultiPolygon"])]
    areas = gpd.GeoDataFrame({"name": adm.get("name"), "admin_level": adm.get("admin_level")},
                             geometry=adm.geometry, crs=4326)
    save(areas, "admin_areas", ["name", "admin_level"])
except Exception as e:
    print("admin_areas skipped:", e)
    con.execute("CREATE OR REPLACE TABLE admin_areas (name VARCHAR, admin_level VARCHAR, geom GEOMETRY, geom_m GEOMETRY)")

con.close()
print("Done ->", path, f"({os.path.getsize(path) / 1e6:.1f} MB)")
