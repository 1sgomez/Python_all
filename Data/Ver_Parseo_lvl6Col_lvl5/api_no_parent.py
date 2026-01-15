# PGPASSWORD=admin \
# PGDATABASE=work \
# INPUT_JSON_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres.json \
# SIN_PADRES_DUP_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres_dup.json \
# SIN_PADRES_SP_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres_sp.json \
# BATCH_SIZE=500 \
# DEBUG=true \
# python api_no_parent.py





import os
import sys
import json
import unicodedata
from typing import Any, Dict, Iterable, List, Optional, Tuple

import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv

# -----------------------------
# Configuración
# -----------------------------
load_dotenv()

PGHOST = os.getenv("PGHOST") or os.getenv("DB_HOST", "localhost")
PGPORT = int(os.getenv("PGPORT") or os.getenv("DB_PORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE") or os.getenv("DB_NAME", "postgres")
PGUSER = os.getenv("PGUSER") or os.getenv("DB_USER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD") or os.getenv("DB_PASSWORD", "postgres")

DEBUG_FLAG = str(os.getenv("DEBUG", "False")).lower() in ("1", "true", "yes", "on")
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "200"))

# Entradas/Salidas
INPUT_JSON_PATH = os.getenv("INPUT_JSON_PATH", os.path.abspath("sin_padres.json"))
OUT_DUP_PATH = os.getenv("SIN_PADRES_DUP_PATH", os.path.abspath("sin_padres_dup.json"))
OUT_SP_PATH = os.getenv("SIN_PADRES_SP_PATH", os.path.abspath("sin_padres_sp.json"))

# SQL de inserción (mismo esquema que api.py)
INSERT_SQL_TEMPLATE = """
INSERT INTO "system".geographic_location (
    created_at,
    audit_status,
    created_by_id,
    "name",
    geom,
    "hierarchy",
    "period",
    parent_id,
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
    %(parent_id)s,
    %(location_type_id)s
)
"""

# -----------------------------
# Utilidades
# -----------------------------

def read_json_lines(path: str) -> Iterable[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def fetch_existing_hierarchies(cur) -> set:
    cur.execute(
        """
        SELECT hierarchy::text
        FROM "system".geographic_location
        WHERE audit_status <> 'D'
        """
    )
    return {r[0] for r in cur.fetchall()}


def find_parent_id_exact(cur, parent_hierarchy: str) -> Optional[str]:
    cur.execute(
        """
        SELECT id
        FROM "system".geographic_location
        WHERE hierarchy = text2ltree(%s) AND audit_status <> 'D'
        LIMIT 1
        """,
        (parent_hierarchy,),
    )
    row = cur.fetchone()
    return str(row[0]) if row else None


def strip_diacritics(text: str) -> str:
    norm = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn")


def normalize_for_compare(h: str) -> str:
    s = h.replace("-", "_")
    s = strip_diacritics(s)
    while "__" in s:
        s = s.replace("__", "_")
    return s


def generate_parent_variants(parent_h: str) -> List[str]:
    variants = []
    original = parent_h
    replaced = parent_h.replace("-", "_")
    ascii_like = strip_diacritics(replaced)
    variants.extend([original, replaced, ascii_like])
    seen = set()
    out: List[str] = []
    for v in variants:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out


def apply_special_cases(full_hierarchy: str) -> str:
    # Cambiar ...Bogota_Dc/Bogotá_Dc.Bogota_Dc/Bogotá_Dc... por ...Cundinamarca.Bogotá...
    parts = full_hierarchy.split(".")
    if len(parts) >= 3:
        for i in range(1, len(parts) - 1):
            if i + 1 < len(parts):
                a = parts[i]
                b = parts[i + 1]
                a_norm = normalize_for_compare(a)
                b_norm = normalize_for_compare(b)
                if a_norm.lower() == "bogota_dc" and b_norm.lower() == "bogota_dc":
                    parts[i] = "Cundinamarca"
                    parts[i + 1] = "Bogotá"
                    break
    return ".".join(parts)


def parent_of(hierarchy: str) -> Optional[str]:
    if not hierarchy or "." not in hierarchy:
        return None
    return hierarchy.rsplit(".", 1)[0]


def insert_batch(cur, rows: List[Dict[str, Any]]):
    if not rows:
        return
    execute_values(cur, INSERT_SQL_TEMPLATE, rows, template=VALUE_ROW_SQL, page_size=len(rows))


def climb_and_find_parent(cur, hierarchy: str) -> Tuple[Optional[str], Optional[str]]:
    # Devuelve (parent_id_encontrado, parent_path_usado)
    current = parent_of(hierarchy)
    while current:
        # Intentos exactos y variantes
        parent_id: Optional[str] = None
        for candidate in generate_parent_variants(current):
            parent_id = find_parent_id_exact(cur, candidate)
            if parent_id:
                return parent_id, candidate
        # Intento adicional: comparación normalizada por nivel
        normalized_target = normalize_for_compare(current)
        cur.execute(
            """
            SELECT id, hierarchy::text
            FROM "system".geographic_location
            WHERE nlevel(hierarchy) = nlevel(text2ltree(%s)) AND audit_status <> 'D'
            """,
            (current,),
        )
        for pid, htxt in cur.fetchall():
            if normalize_for_compare(htxt) == normalized_target:
                return str(pid), htxt
        # Subir un nivel
        current = parent_of(current)
    return None, None

# -----------------------------
# Proceso principal
# -----------------------------

def main():
    if DEBUG_FLAG:
        print(
            "api_no_parent:",
            {
                "host": PGHOST,
                "port": PGPORT,
                "dbname": PGDATABASE,
                "user": PGUSER,
                "input": INPUT_JSON_PATH,
                "out_dup": OUT_DUP_PATH,
                "out_sp": OUT_SP_PATH,
            },
            flush=True,
        )

    conn = psycopg2.connect(host=PGHOST, port=PGPORT, dbname=PGDATABASE, user=PGUSER, password=PGPASSWORD)
    conn.set_client_encoding("UTF8")
    conn.autocommit = False

    total_read = 0
    processed = 0
    skipped_dup = 0
    skipped_no_parent = 0

    batch: List[Dict[str, Any]] = []

    out_dup = open(OUT_DUP_PATH, "a", encoding="utf-8")
    out_sp = open(OUT_SP_PATH, "a", encoding="utf-8")

    # Contadores para Vereda_n por padre elegido
    vereda_counters: Dict[str, int] = {}

    try:
        with conn.cursor() as cur:
            existing_hierarchies = fetch_existing_hierarchies(cur)
            seen_hierarchies = set()

            for row_like in read_json_lines(INPUT_JSON_PATH):
                total_read += 1

                # Validar campos requeridos
                required = ["created_by_id", "name", "geojson", "hierarchy", "location_type_id", "tolerance"]
                if not all(k in row_like for k in required):
                    if DEBUG_FLAG:
                        print(f"Saltado (faltan campos): {row_like}")
                    continue

                original_hierarchy = str(row_like["hierarchy"]) or ""
                hierarchy = apply_special_cases(original_hierarchy)

                # Si termina en .Sin_Definir, intentamos renombrar a Vereda_n bajo el primer padre existente (ascendiendo si hace falta)
                is_sin_definir = hierarchy.endswith(".Sin_Definir")

                # Buscar padre ascendiendo niveles
                parent_id, parent_path_used = climb_and_find_parent(cur, hierarchy)

                if is_sin_definir and parent_path_used:
                    # Asignar Vereda_n bajo parent_path_used
                    count = vereda_counters.get(parent_path_used, 0) + 1
                    vereda_counters[parent_path_used] = count
                    new_leaf = f"Vereda_{count}"
                    hierarchy = parent_path_used + "." + new_leaf
                    # parent_id ya corresponde al parent_path_used
                # Si no era Sin_Definir, preservamos la jerarquía (ya corregida Bogotá) y usamos parent_id encontrado para ese nivel completo

                # Duplicado después de los cambios
                if hierarchy in existing_hierarchies or hierarchy in seen_hierarchies:
                    skipped_dup += 1
                    try:
                        out_dup.write(json.dumps({
                            "created_by_id": row_like["created_by_id"],
                            "name": row_like["name"],
                            "geojson": row_like["geojson"],
                            "hierarchy": hierarchy,
                            "parent_id": parent_id,
                            "location_type_id": row_like["location_type_id"],
                            "tolerance": row_like["tolerance"],
                        }, ensure_ascii=False) + "\n")
                        out_dup.flush()
                    except Exception:
                        pass
                    if DEBUG_FLAG:
                        print(f"Saltado (duplicado): {hierarchy}")
                    continue

                # Si no hay padre en ningún nivel, queda como sin padre
                if not parent_id:
                    skipped_no_parent += 1
                    try:
                        out_sp.write(json.dumps({
                            "created_by_id": row_like["created_by_id"],
                            "name": row_like["name"],
                            "geojson": row_like["geojson"],
                            "hierarchy": hierarchy,
                            "parent_id": None,
                            "location_type_id": row_like["location_type_id"],
                            "tolerance": row_like["tolerance"],
                        }, ensure_ascii=False) + "\n")
                        out_sp.flush()
                    except Exception:
                        pass
                    if DEBUG_FLAG:
                        print(f"Saltado (sin padre): {hierarchy} | parent original: {parent_of(original_hierarchy)}")
                    continue

                # Insertable
                out_row = {
                    "created_by_id": row_like["created_by_id"],
                    "name": row_like["name"],
                    "geojson": row_like["geojson"],
                    "hierarchy": hierarchy,
                    "parent_id": parent_id,
                    "location_type_id": row_like["location_type_id"],
                    "tolerance": row_like["tolerance"],
                }
                batch.append(out_row)
                seen_hierarchies.add(hierarchy)

                if len(batch) >= BATCH_SIZE:
                    insert_batch(cur, batch)
                    conn.commit()
                    processed += len(batch)
                    batch.clear()
                    print(f"Insertados {processed} registros... (duplicados {skipped_dup}, sin padre {skipped_no_parent})", flush=True)

            if batch:
                insert_batch(cur, batch)
                conn.commit()
                processed += len(batch)
                batch.clear()

        print(
            "Resumen:",
            json.dumps(
                {
                    "total_leidos": total_read,
                    "insertados": processed,
                    "saltados_duplicado": skipped_dup,
                    "saltados_sin_padre": skipped_no_parent,
                    "fuente": os.path.basename(INPUT_JSON_PATH),
                    "salida_duplicados": OUT_DUP_PATH,
                    "salida_sin_padre": OUT_SP_PATH,
                },
                ensure_ascii=False,
            ),
            flush=True,
        )

    except Exception as e:
        conn.rollback()
        print(f"Error: {e}", file=sys.stderr)
        raise
    finally:
        try:
            out_dup.close()
        except Exception:
            pass
        try:
            out_sp.close()
        except Exception:
            pass
        conn.close()


if __name__ == "__main__":
    main()
