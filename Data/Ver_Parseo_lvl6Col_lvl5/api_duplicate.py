# PGPASSWORD=admin \
# PGDATABASE=work \
# INPUT_JSON_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/duplicada.json \
# BATCH_SIZE=500 \
# DEBUG=true \
# python api_duplicate.py


import os
import json
from typing import Any, Dict, Iterable, List

import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

# -----------------------------
# Configuración
# -----------------------------
load_dotenv()

PGHOST = os.getenv("PGHOST", "localhost")
PGPORT = int(os.getenv("PGPORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE", "work")
PGUSER = os.getenv("PGUSER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD", "postgres")

BATCH_SIZE = int(os.getenv("BATCH_SIZE", "200"))
DEBUG_FLAG = str(os.getenv("DEBUG", "False")).lower() in ("1", "true", "yes", "on")

INPUT_JSON_PATH = os.getenv("INPUT_JSON_PATH", os.path.abspath("sin_padres_dp.json"))

# -----------------------------
# SQL
# -----------------------------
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

# -----------------------------
# Funciones
# -----------------------------
def read_json_lines(path: str) -> Iterable[Dict[str, Any]]:
    """Lee un JSON lines (cada línea un objeto JSON)."""
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def insert_batch(cur, rows: List[Dict[str, Any]]):
    if not rows:
        return
    execute_values(cur, INSERT_SQL_TEMPLATE, rows, template=VALUE_ROW_SQL, page_size=len(rows))


# -----------------------------
# Main
# -----------------------------
def main():
    if DEBUG_FLAG:
        print(
            f"Conectando a {PGUSER}@{PGHOST}:{PGPORT}/{PGDATABASE}...",
            flush=True,
        )

    conn = psycopg2.connect(
        host=PGHOST, port=PGPORT, dbname=PGDATABASE, user=PGUSER, password=PGPASSWORD
    )
    conn.set_client_encoding("UTF8")
    conn.autocommit = False

    total_read = 0
    processed = 0
    batch: List[Dict[str, Any]] = []

    try:
        with conn.cursor() as cur:
            for row_like in read_json_lines(INPUT_JSON_PATH):
                total_read += 1

                # Construir fila insertable
                out_row = {
                    "created_by_id": row_like["created_by_id"],
                    "name": row_like["name"],
                    "geojson": row_like["geojson"],
                    "hierarchy": row_like["hierarchy"],
                    "location_type_id": row_like["location_type_id"],
                    "tolerance": row_like["tolerance"],
                }
                batch.append(out_row)

                if len(batch) >= BATCH_SIZE:
                    insert_batch(cur, batch)
                    conn.commit()
                    processed += len(batch)
                    batch.clear()
                    print(f"Insertados {processed} registros...", flush=True)

            # Último batch
            if batch:
                insert_batch(cur, batch)
                conn.commit()
                processed += len(batch)
                batch.clear()

        print(f"✅ Resumen: leídos {total_read}, insertados {processed}")

    except Exception as e:
        conn.rollback()
        print(f"❌ Error: {e}")
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
