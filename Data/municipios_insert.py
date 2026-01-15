import json
import ijson
import psycopg2
from psycopg2.extras import execute_values
from decimal import Decimal

# Configuración
PGHOST = "localhost"
PGPORT = 5432
PGDATABASE = "work"
PGUSER = "postgres"
PGPASSWORD = "admin"

CREATED_BY_ID = "f0d24e2f-b8e9-40f6-939b-2dc88999528f"
LOCATION_TYPE_ID = "20cc6f2e-c1c1-4852-888a-46f6d37830dc"
HIERARCHY_PREFIX = "Earth.South_America.Colombia"
LTREE_ALLOW_UNICODE = True
GEOM_SIMPLIFY_TOLERANCE = 0.0001
BATCH_SIZE = 50
INPUT_JSON_PATH = "municipios_colombia.json"

def normalize_name(raw):
    """Normaliza nombre a 'Titulo_Case' con '_' entre palabras, preservando tildes/ñ."""
    import re
    if not raw:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    parts = [p for p in re.split(r"[\s\-_]+", s) if p]
    def cap(word):
        return word[:1].upper() + word[1:].lower() if word else ""
    return "_".join(cap(p) for p in parts)

def ltree_label_from_text(text, allow_unicode=None):
    """Genera etiqueta para ltree, preservando Unicode si allow_unicode=True."""
    import re
    import unicodedata
    if allow_unicode is None:
        allow_unicode = LTREE_ALLOW_UNICODE
    raw = (text or "").strip()
    if not raw:
        return ""
    raw = re.sub(r"\s+", "_", raw)
    if allow_unicode:
        filtered = []
        for ch in raw:
            if ch == '_' or ch.isalnum():
                filtered.append(ch)
        return "".join(filtered) or "_"
    normalized = unicodedata.normalize("NFD", raw)
    without = "".join(ch for ch in normalized if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^A-Za-z0-9_]", "", without) or "_"

def build_hierarchy_mun(name_1, name_2):
    dep_lbl = ltree_label_from_text(normalize_name(name_1))
    mun_lbl = ltree_label_from_text(normalize_name(name_2))
    return f"{HIERARCHY_PREFIX}.{dep_lbl}.{mun_lbl}"

def geometry_to_serializable(geom):
    if isinstance(geom, dict):
        return {k: geometry_to_serializable(v) for k, v in geom.items()}
    elif isinstance(geom, list):
        return [geometry_to_serializable(item) for item in geom]
    elif isinstance(geom, Decimal):
        return float(geom)
    else:
        return geom

def fix_geometry(geometry):
    if geometry.get('type') != 'MultiPolygon':
        return geometry
    coords = geometry['coordinates']
    if len(coords) == 1:
        potential_ring = coords[0]
        if len(potential_ring) > 3 and all(isinstance(pt, list) and len(pt) == 2 for pt in potential_ring):
            # This is actually a single ring, wrap it properly for MultiPolygon
            ring = potential_ring[:]
            # Close the ring if not closed
            if ring and ring[0] != ring[-1]:
                ring.append(ring[0])
            # Set as MultiPolygon with one polygon with one ring: [ [ring] ]
            geometry['coordinates'] = [ [ring] ]
    return geometry

INSERT_SQL_TEMPLATE = """
INSERT INTO "system".geographic_location_test (
    created_at,
    audit_status,
    created_by_id,
    "name",
    geom,
    "hierarchy",
    "period",
    location_type_id
) VALUES %s
"""

VALUE_ROW_SQL = """
(
    NOW(),
    'C',
    %(created_by_id)s,
    %(name)s,
    ST_Multi(
        CASE WHEN %(tolerance)s > 0
             THEN ST_SimplifyPreserveTopology(ST_SetSRID(ST_GeomFromGeoJSON(%(geojson)s), 4326), %(tolerance)s)
             ELSE ST_SetSRID(ST_GeomFromGeoJSON(%(geojson)s), 4326)
        END
    ),
    text2ltree(%(hierarchy)s),
    tstzrange(NOW(), 'infinity', '[]'),
    %(location_type_id)s
)
"""

def insert_batch(cur, rows):
    if not rows:
        return
    execute_values(cur, INSERT_SQL_TEMPLATE, rows, template=VALUE_ROW_SQL, page_size=len(rows))

def main():
    conn = psycopg2.connect(
        host=PGHOST,
        port=PGPORT,
        dbname=PGDATABASE,
        user=PGUSER,
        password=PGPASSWORD
    )
    conn.set_client_encoding("UTF8")
    conn.autocommit = False

    processed = 0
    batch = []

    try:
        with conn.cursor() as cur:
            with open(INPUT_JSON_PATH, "rb") as f:
                for feat in ijson.items(f, "item"):
                    properties = feat.get("properties", {})
                    geometry = feat.get("geometry", {})
                    if not geometry:
                        continue

                    name_1 = properties.get("NAME_1", "")
                    name_2 = properties.get("NAME_2", "")
                    if not name_1 or not name_2:
                        continue

                    hierarchy = build_hierarchy_mun(name_1, name_2)
                    name = normalize_name(name_2)
                    serial_geom = geometry_to_serializable(geometry)
                    fixed_geom = fix_geometry(serial_geom)
                    geojson_str = json.dumps(fixed_geom)

                    row = {
                        "created_by_id": CREATED_BY_ID,
                        "name": name,
                        "geojson": geojson_str,
                        "hierarchy": hierarchy,
                        "location_type_id": LOCATION_TYPE_ID,
                        "tolerance": GEOM_SIMPLIFY_TOLERANCE,
                    }
                    batch.append(row)

                    if len(batch) >= BATCH_SIZE:
                        insert_batch(cur, batch)
                        conn.commit()
                        processed += len(batch)
                        batch = []
                        print(f"Processed {processed} records", flush=True)

            if batch:
                insert_batch(cur, batch)
                conn.commit()
                processed += len(batch)

            print(f"Total inserted: {processed}")

    except Exception as e:
        conn.rollback()
        print(f"Error: {e}", file=open("error.log", "w"))
        raise
    finally:
        conn.close()

if __name__ == "__main__":
    main()