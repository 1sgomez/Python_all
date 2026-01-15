# PGPASSWORD=admin \
# PGDATABASE=work \
# INPUT_JSON_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres.json \
# SIN_PADRES_DUP_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres_dup.json \
# SIN_PADRES_SP_PATH=/home/santiagogomez/Developer/Work/Bootcamps/Python/sin_padres_sp.json \
# BATCH_SIZE=500 \
# DEBUG=true \
# python api.py


import os
import sys
import json
from typing import Any, Dict, Iterable, List, Tuple, Optional
from urllib.parse import urlencode, urlparse, parse_qs, urlunparse
from urllib.request import urlopen, Request

import ijson
import psycopg2
from psycopg2.extras import execute_values
from dotenv import load_dotenv
import unicodedata


# -----------------------------
# Configuración
# -----------------------------
load_dotenv()

PGHOST = os.getenv("PGHOST") or os.getenv("DB_HOST", "localhost")
PGPORT = int(os.getenv("PGPORT") or os.getenv("DB_PORT", "5432"))
PGDATABASE = os.getenv("PGDATABASE") or os.getenv("DB_NAME", "work")
PGUSER = os.getenv("PGUSER") or os.getenv("DB_USER", "postgres")
PGPASSWORD = os.getenv("PGPASSWORD") or os.getenv("DB_PASSWORD", "admin")

DEBUG_FLAG = str(os.getenv("DEBUG", "False")).lower() in ("1", "true", "yes", "on")
LTREE_ALLOW_UNICODE = str(os.getenv("LTREE_ALLOW_UNICODE", "True")).lower() in ("1", "true", "yes", "on")

RESPONSE_PATH = os.getenv("RESPONSE_PATH", os.path.abspath("response.json"))
GEOM_SIMPLIFY_TOLERANCE = float(os.getenv("GEOM_SIMPLIFY_TOLERANCE", "0.0001"))
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "200"))

# Fuente ArcGIS opcional (para evitar el límite de 2000 del archivo)
ARCGIS_URL = os.getenv("ARCGIS_URL", "").strip()
ARCGIS_PAGE_SIZE = int(os.getenv("ARCGIS_PAGE_SIZE", "2000"))
ARCGIS_TOKEN = os.getenv("ARCGIS_TOKEN", "").strip()

CREATED_BY_ID = os.getenv("CREATED_BY_ID", "f0d24e2f-b8e9-40f6-939b-2dc88999528f")
LOCATION_TYPE_ID = os.getenv("LOCATION_TYPE_ID", "ea1d6dcf-7214-426b-96c5-4ddbfc5f23fa")
HIERARCHY_PREFIX = os.getenv("HIERARCHY_PREFIX", "Earth.South_America.Colombia")



# -----------------------------
# Utilidades
# -----------------------------

def normalize_name(raw: Optional[str]) -> str:
    """Normaliza nombre a 'Titulo_Case' con '_' entre palabras, preservando tildes/ñ."""
    import re
    if not raw:
        return ""
    s = str(raw).strip()
    if not s:
        return ""
    parts = [p for p in re.split(r"[\s\-_]+", s) if p]
    def cap(word: str) -> str:
        return word[:1].upper() + word[1:].lower() if word else ""
    return "_".join(cap(p) for p in parts)


def ltree_label_from_text(text: str, allow_unicode: Optional[bool] = None) -> str:
    """Genera etiqueta para ltree.
    - allow_unicode=True: mantiene letras/dígitos Unicode y '_'
    - allow_unicode=False: translitera a ASCII sin diacríticos
    """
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


def ensure_ring_closed(ring: List[List[float]]) -> List[List[float]]:
    if not ring:
        return ring
    first = ring[0]
    last = ring[-1]
    if len(first) == 2 and len(last) == 2 and (first[0] != last[0] or first[1] != last[1]):
        return ring + [first]
    return ring


def esri_rings_to_multipolygon_geojson(rings: List[List[List[float]]]) -> Dict[str, Any]:
    safe_rings: List[List[List[float]]] = []
    for ring in rings or []:
        closed = ensure_ring_closed(ring)
        valid: List[List[float]] = []
        for pt in closed:
            if isinstance(pt, (list, tuple)) and len(pt) == 2:
                try:
                    x = float(pt[0])
                    y = float(pt[1])
                    valid.append([x, y])
                except (TypeError, ValueError):
                    continue
        if len(valid) >= 4:
            safe_rings.append(valid)
    if not safe_rings:
        raise ValueError("Geometría inválida: no hay rings válidos")
    return {"type": "MultiPolygon", "coordinates": [safe_rings]}


def build_hierarchy(nom_dep: str, nomb_mpio: str, nombre_ver: str, allow_unicode: Optional[bool] = None) -> str:
    dep_lbl = ltree_label_from_text(normalize_name(nom_dep), allow_unicode)
    mpio_lbl = ltree_label_from_text(normalize_name(nomb_mpio), allow_unicode)
    ver_lbl = ltree_label_from_text(normalize_name(nombre_ver), allow_unicode)
    return f"{HIERARCHY_PREFIX}.{dep_lbl}.{mpio_lbl}.{ver_lbl}"


def build_parent_hierarchy(nom_dep: str, nomb_mpio: str, allow_unicode: Optional[bool] = None) -> str:
    dep_lbl = ltree_label_from_text(normalize_name(nom_dep), allow_unicode)
    mpio_lbl = ltree_label_from_text(normalize_name(nomb_mpio), allow_unicode)
    return f"{HIERARCHY_PREFIX}.{dep_lbl}.{mpio_lbl}"


def build_display_hierarchy(nom_dep: str, nomb_mpio: str, nombre_ver: str) -> str:
    dep = normalize_name(nom_dep)
    mpio = normalize_name(nomb_mpio)
    ver = normalize_name(nombre_ver)
    return f"{HIERARCHY_PREFIX}.{dep}.{mpio}.{ver}"


def build_display_parent_hierarchy(nom_dep: str, nomb_mpio: str) -> str:
    dep = normalize_name(nom_dep)
    mpio = normalize_name(nomb_mpio)
    return f"{HIERARCHY_PREFIX}.{dep}.{mpio}"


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


def climb_and_find_parent(cur, hierarchy: str) -> Tuple[Optional[str], Optional[str]]:
    # Devuelve (parent_id_encontrado, parent_path_usado)
    current = parent_of(hierarchy)
    while current:
        # Intentos exactos y variantes
        parent_id: Optional[str] = None
        used_candidate: Optional[str] = None
        for candidate in generate_parent_variants(current):
            temp_id = find_parent_id(cur, candidate)
            if temp_id:
                parent_id = temp_id
                used_candidate = candidate
                break
        if parent_id:
            return parent_id, used_candidate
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
        # Partial match at current level
        upper = parent_of(current)
        if upper and len(current.split('.')) > 1:
            # Find upper_id
            upper_id: Optional[str] = None
            upper_used: Optional[str] = None
            for upper_candidate in generate_parent_variants(upper):
                temp_upper_id = find_parent_id(cur, upper_candidate)
                if temp_upper_id:
                    upper_id = temp_upper_id
                    upper_used = upper_candidate
                    break
            if upper_id:
                intended_last = current.split('.')[-1]
                norm_intended = normalize_for_compare(intended_last).lower()
                if len(norm_intended) > 0:
                    # Fetch all children under upper
                    cur.execute(
                        """
                        SELECT id, hierarchy::text
                        FROM "system".geographic_location
                        WHERE parent_id = %s AND audit_status <> 'D'
                        """,
                        (upper_id,),
                    )
                    best_match_id = None
                    best_match_hier = None
                    max_prefix_len = 0
                    for child_id, child_hier in cur.fetchall():
                        child_last = child_hier.split('.')[-1].lower()
                        norm_child = normalize_for_compare(child_last).lower()
                        # Compute common prefix length
                        prefix_len = 0
                        for i in range(min(len(norm_intended), len(norm_child))):
                            if norm_intended[i] == norm_child[i]:
                                prefix_len += 1
                            else:
                                break
                        if prefix_len > max_prefix_len:
                            max_prefix_len = prefix_len
                            best_match_id = str(child_id)
                            best_match_hier = child_hier
                    if best_match_id and max_prefix_len > 0:
                        return best_match_id, best_match_hier
        # Subir un nivel
        current = upper
    return None, None


def hierarchy_exists(cur, hierarchy: str) -> bool:
    cur.execute(
        """
        SELECT 1
        FROM "system".geographic_location
        WHERE hierarchy = text2ltree(%s) AND audit_status <> 'D'
        LIMIT 1
        """,
        (hierarchy,)
    )
    return cur.fetchone() is not None


# -----------------------------
# Carga por streaming
# -----------------------------

def iter_features_file(json_path: str) -> Iterable[Tuple[Dict[str, Any], Dict[str, Any]]]:
    with open(json_path, "rb") as f:
        for feat in ijson.items(f, "features.item"):
            attributes = feat.get("attributes") or {}
            geometry = feat.get("geometry") or {}
            yield attributes, geometry


def iter_features_arcgis(url: str, page_size: int = 2000) -> Iterable[Tuple[Dict[str, Any], Dict[str, Any]]]:
    """Itera todas las features desde un servicio ArcGIS paginando por resultOffset."""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    # parámetros forzados
    query["f"] = ["json"]
    query["outSR"] = ["4326"]
    query["returnGeometry"] = ["true"]
    if ARCGIS_TOKEN:
        query["token"] = [ARCGIS_TOKEN]
    offset = int(query.get("resultOffset", [0])[0])
    limit = page_size if page_size > 0 else int(query.get("resultRecordCount", [2000])[0])

    while True:
        query["resultOffset"] = [str(offset)]
        query["resultRecordCount"] = [str(limit)]
        new_qs = urlencode({k: v[-1] for k, v in query.items()})
        page_url = urlunparse(parsed._replace(query=new_qs))

        if DEBUG_FLAG:
            print(f"ArcGIS GET: offset={offset} limit={limit}")
        req = Request(page_url, headers={"User-Agent": "python-urllib/arcgis-pager"})
        with urlopen(req) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        feats = data.get("features") or []
        for feat in feats:
            attributes = feat.get("attributes") or {}
            geometry = feat.get("geometry") or {}
            yield attributes, geometry
        if len(feats) < limit:
            break
        offset += limit


# -----------------------------
# Inserción en DB (batch)
# -----------------------------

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


def insert_batch(cur, rows: List[Dict[str, Any]]):
    if not rows:
        return
    execute_values(cur, INSERT_SQL_TEMPLATE, rows, template=VALUE_ROW_SQL, page_size=len(rows))


def fetch_existing_hierarchies(cur) -> set:
    cur.execute(
        """
        SELECT hierarchy::text
        FROM "system".geographic_location
        WHERE audit_status <> 'D'
        """
    )
    return {r[0] for r in cur.fetchall()}


def find_parent_id(cur, parent_hierarchy: str) -> Optional[str]:
    cur.execute(
        """
        SELECT id
        FROM "system".geographic_location
        WHERE hierarchy = text2ltree(%s) AND audit_status <> 'D'
        """,
        (parent_hierarchy,)
    )
    row = cur.fetchone()
    return str(row[0]) if row else None


def main():
    if DEBUG_FLAG:
        print(
            "Conectando a Postgres con:",
            {
                "host": PGHOST,
                "port": PGPORT,
                "dbname": PGDATABASE,
                "user": PGUSER,
                "password_set": bool(PGPASSWORD),
                "ltree_allow_unicode": LTREE_ALLOW_UNICODE,
                "arcgis_url": bool(ARCGIS_URL),
            },
            flush=True,
        )

    conn = psycopg2.connect(host=PGHOST, port=PGPORT, dbname=PGDATABASE, user=PGUSER, password=PGPASSWORD)
    conn.set_client_encoding("UTF8")
    conn.autocommit = False

    processed = 0
    total_read = 0
    batch: List[Dict[str, Any]] = []
    vereda_counters: Dict[str, int] = {}
    match_counters = {
        "exact_partial": 0,
        "climbed": 0,
        "higher_or_none": 0
    }

    try:
        with conn.cursor() as cur:
            existing_hierarchies = fetch_existing_hierarchies(cur)
            seen_hierarchies = set()

            # Selección de fuente
            if ARCGIS_URL:
                source_iter = iter_features_arcgis(ARCGIS_URL, ARCGIS_PAGE_SIZE)
            else:
                source_iter = iter_features_file(RESPONSE_PATH)

            for attributes, geometry in source_iter:
                total_read += 1
                nom_dep = attributes.get("NOM_DEP", "")
                nomb_mpio = attributes.get("NOMB_MPIO", "")
                nombre_ver = attributes.get("NOMBRE_VER", "")

                original_name = normalize_name(nombre_ver)
                hierarchy_unicode = build_hierarchy(nom_dep, nomb_mpio, nombre_ver, allow_unicode=True)
                hierarchy_ascii = build_hierarchy(nom_dep, nomb_mpio, nombre_ver, allow_unicode=False)

                # Deducción de jerarquía objetivo según existencia previa
                chosen_hierarchy = hierarchy_unicode if LTREE_ALLOW_UNICODE else hierarchy_ascii
                if chosen_hierarchy not in existing_hierarchies and hierarchy_ascii in existing_hierarchies:
                    chosen_hierarchy = hierarchy_ascii

                hierarchy = apply_special_cases(chosen_hierarchy)
                intended_parent = parent_of(hierarchy)
                is_sin_definir = hierarchy.endswith(".Sin_Definir")

                # Preparar geojson desde geometry
                rings = geometry.get("rings") or []
                try:
                    geojson_obj = esri_rings_to_multipolygon_geojson(rings)
                    geojson_str = json.dumps(geojson_obj, separators=(",", ":"))
                except Exception:
                    if DEBUG_FLAG:
                        print(f"Saltado (geometría inválida): {chosen_hierarchy}")
                    continue

                # Buscar parent_id con climbing
                parent_id, parent_path_used = climb_and_find_parent(cur, hierarchy)
                if parent_path_used is None:
                    parent_path_used = intended_parent
                counter_key = parent_path_used or "no_parent"

                # Count match types
                intended_level = len(intended_parent.split('.')) if intended_parent else 0
                used_level = len(parent_path_used.split('.')) if parent_path_used else 0
                if parent_id and used_level == intended_level:
                    match_counters["exact_partial"] += 1
                elif parent_id and used_level == intended_level - 1:
                    match_counters["climbed"] += 1
                else:
                    match_counters["higher_or_none"] += 1

                name_value = original_name
                leaf = hierarchy.split(".")[-1]

                if is_sin_definir:
                    count = vereda_counters.get(counter_key, 0) + 1
                    vereda_counters[counter_key] = count
                    leaf = f"Vereda_{count}"
                    hierarchy = f"{parent_path_used}.{leaf}" if parent_path_used else f"{HIERARCHY_PREFIX}.{leaf}"
                    name_value = leaf
                else:
                    leaf = hierarchy.split(".")[-1]

                # Resolver duplicados en hierarchy
                n = 1
                while hierarchy_exists(cur, hierarchy) or hierarchy in seen_hierarchies:
                    new_leaf = f"{leaf}_{n}"
                    hierarchy = f"{parent_path_used}.{new_leaf}" if parent_path_used else f"{HIERARCHY_PREFIX}.{new_leaf}"
                    if is_sin_definir or n > 1:
                        name_value = new_leaf
                    n += 1

                row = {
                    "created_by_id": CREATED_BY_ID,
                    "name": name_value,
                    "geojson": geojson_str,
                    "hierarchy": hierarchy,
                    "parent_id": parent_id,
                    "location_type_id": LOCATION_TYPE_ID,
                    "tolerance": GEOM_SIMPLIFY_TOLERANCE,
                }
                batch.append(row)
                seen_hierarchies.add(hierarchy)

                if len(batch) >= BATCH_SIZE:
                    insert_batch(cur, batch)
                    conn.commit()
                    processed += len(batch)
                    batch.clear()
                    print(f"Insertados {processed} registros...", flush=True)

            if batch:
                insert_batch(cur, batch)
                conn.commit()
                processed += len(batch)
                batch.clear()

        # Resumen final
        print(
            "Resumen:",
            json.dumps(
                {
                    "total_leidos": total_read,
                    "insertados": processed,
                    "fuente": "arcgis" if ARCGIS_URL else "archivo",
                    "match_counters": match_counters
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
        conn.close()


if __name__ == "__main__":
    main()
