import json

def sel(a): return f"SELECT name, geom FROM places WHERE amenity='{a}'"
def cnt(a): return f"SELECT COUNT(*) AS total FROM places WHERE amenity='{a}'"
def near(a, b, m):
    return (f"SELECT x.name, x.geom FROM places x WHERE x.amenity='{a}' AND EXISTS "
            f"(SELECT 1 FROM places y WHERE y.amenity='{b}' AND ST_DWithin(x.geom_m, y.geom_m, {m}))")
def far(a, b, m):
    return (f"SELECT x.name, x.geom FROM places x WHERE x.amenity='{a}' AND NOT EXISTS "
            f"(SELECT 1 FROM places y WHERE y.amenity='{b}' AND ST_DWithin(x.geom_m, y.geom_m, {m}))")
def ncount(sql): return f"SELECT COUNT(*) AS total FROM ({sql}) t"

def turn(q, a_sql): return {"question": q, "sql": a_sql}

Q = [
 # multi-condition
 ("Schools within 500 m of a hospital but more than 300 m from any bank", "en", "multi",
  "SELECT s.name, s.geom FROM places s WHERE s.amenity='school' "
  "AND EXISTS (SELECT 1 FROM places h WHERE h.amenity='hospital' AND ST_DWithin(s.geom_m, h.geom_m, 500)) "
  "AND NOT EXISTS (SELECT 1 FROM places b WHERE b.amenity='bank' AND ST_DWithin(s.geom_m, b.geom_m, 300))"),
 ("Pharmacies within 200 m of both a hospital and a bank", "en", "multi",
  "SELECT p.name, p.geom FROM places p WHERE p.amenity='pharmacy' "
  "AND EXISTS (SELECT 1 FROM places h WHERE h.amenity='hospital' AND ST_DWithin(p.geom_m, h.geom_m, 200)) "
  "AND EXISTS (SELECT 1 FROM places b WHERE b.amenity='bank' AND ST_DWithin(p.geom_m, b.geom_m, 200))"),
 ("Hospitals within 1 km of a college or a university", "en", "multi",
  "SELECT h.name, h.geom FROM places h WHERE h.amenity='hospital' AND EXISTS "
  "(SELECT 1 FROM places c WHERE c.amenity IN ('college','university') AND ST_DWithin(h.geom_m, c.geom_m, 1000))"),
 ("Hospitals within 300 m of a primary or trunk road", "en", "multi",
  "SELECT h.name, h.geom FROM places h WHERE h.amenity='hospital' AND EXISTS "
  "(SELECT 1 FROM roads r WHERE r.highway IN ('primary','trunk') AND ST_DWithin(h.geom_m, r.geom_m, 300))"),
 ("Restaurants that are not within 500 m of any bus station", "en", "multi", far("restaurant", "bus_station", 500)),
 ("Bus stations with no bank within 1 km", "en", "multi", far("bus_station", "bank", 1000)),
 ("Schools more than 2 km from every bus station", "en", "multi", far("school", "bus_station", 2000)),
 ("Police stations jinke 500 m mein koi hospital ho", "hinglish", "multi", near("police", "hospital", 500)),
 # proximity + counting
 ("How many schools are within 1 km of a hospital?", "en", "proximity_count", ncount(near("school", "hospital", 1000))),
 ("Kitne hospitals ke 300 m ke andar koi pharmacy nahi hai?", "hinglish", "proximity_count", ncount(far("hospital", "pharmacy", 300))),
 ("How many hospitals are within 200 m of a primary road?", "en", "proximity_count",
  ncount("SELECT h.name, h.geom FROM places h WHERE h.amenity='hospital' AND EXISTS "
         "(SELECT 1 FROM roads r WHERE r.highway='primary' AND ST_DWithin(h.geom_m, r.geom_m, 200))")),
 ("Bank ke 100 m ke andar kitne ATM hain?", "hinglish", "proximity_count", ncount(near("atm", "bank", 100))),
 # aggregates / superlatives
 ("Which amenity type is the most common, and how many are there?", "en", "aggregate",
  "SELECT amenity, COUNT(*) AS total FROM places GROUP BY amenity ORDER BY total DESC LIMIT 1"),
 ("सबसे ज्यादा कौन सा amenity type है और कितने हैं?", "hi", "aggregate",
  "SELECT amenity, COUNT(*) AS total FROM places GROUP BY amenity ORDER BY total DESC LIMIT 1"),
 ("Which named road has the largest total length in metres?", "en", "aggregate",
  "SELECT name, SUM(length_m) AS total_m FROM roads WHERE name IS NOT NULL GROUP BY name ORDER BY total_m DESC LIMIT 1"),
 ("How many hospitals have no name?", "en", "aggregate",
  "SELECT COUNT(*) AS total FROM places WHERE amenity='hospital' AND name IS NULL"),
 ("How many different road types are there?", "en", "aggregate", "SELECT COUNT(DISTINCT highway) AS total FROM roads"),
 ("Total length in km of all residential roads", "en", "aggregate",
  "SELECT SUM(length_m)/1000 AS km FROM roads WHERE highway='residential'"),
 ("Average length of a primary road segment in metres", "en", "aggregate",
  "SELECT AVG(length_m) AS avg_m FROM roads WHERE highway='primary'"),
 # harder Hindi / Hinglish
 ("वो स्कूल दिखाओ जो किसी अस्पताल से 2 km से ज़्यादा दूर हों", "hi", "hindi_hard", far("school", "hospital", 2000)),
 ("ऐसी बैंक दिखाओ जिनके 100 m के अंदर कोई ATM हो", "hi", "hindi_hard", near("bank", "atm", 100)),
 ("Banks jinke naam mein State hai", "hinglish", "hindi_hard",
  "SELECT name, geom FROM places WHERE amenity='bank' AND name ILIKE '%state%'"),
 ("Pharmacies whose name starts with Apollo", "en", "hindi_hard",
  "SELECT name, geom FROM places WHERE amenity='pharmacy' AND name ILIKE 'apollo%'"),
]

H_HOSP = "SELECT name, amenity, geom FROM places WHERE amenity='hospital'"
H_SCH = "SELECT name, amenity, geom FROM places WHERE amenity='school'"
H_BANK = "SELECT name, amenity, geom FROM places WHERE amenity='bank'"
FOLLOW = [
 ("inme se jo kisi pharmacy ke 200 m ke andar hain", "hinglish", near("hospital", "pharmacy", 200),
  [turn("Show all hospitals", H_HOSP)]),
 ("unme se jo hospital se 1 km se zyada door hain", "hinglish", far("school", "hospital", 1000),
  [turn("Show all schools", H_SCH)]),
 ("only the ones with an ATM within 100 m", "en", near("bank", "atm", 100),
  [turn("Show all banks", H_BANK)]),
 ("aur banks?", "hinglish", cnt("bank"),
  [turn("Kitne ATM hain?", "SELECT COUNT(*) AS total FROM places WHERE amenity='atm'")]),
 ("how many of them are within 500 m of a college?", "en", ncount(near("restaurant", "college", 500)),
  [turn("Show restaurants", "SELECT name, amenity, geom FROM places WHERE amenity='restaurant'")]),
 ("now show hospitals instead", "en", sel("hospital"),
  [turn("Show all clinics", "SELECT name, amenity, geom FROM places WHERE amenity='clinic'")]),
]

with open("eval/questions_hard.jsonl", "w", encoding="utf-8") as f:
    for q, l, t, g in Q:
        f.write(json.dumps({"q": q, "lang": l, "type": t, "gold_sql": g}, ensure_ascii=False) + "\n")
    for q, l, g, h in FOLLOW:
        f.write(json.dumps({"q": q, "lang": l, "type": "followup", "gold_sql": g, "history": h}, ensure_ascii=False) + "\n")
print("wrote", len(Q) + len(FOLLOW), "hard questions to eval/questions_hard.jsonl")