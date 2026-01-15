import os
import json
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv
from hashlib import md5

load_dotenv()

MAX_ROWS_PER_TABLE = 20
EXCLUDED_SCHEMAS = {'pg_catalog', 'information_schema'}

IGNORED_FIELDS = {
    "created_at",
    "updated_at",
    "deleted_at",
    "created_by_id",
    "updated_by_id",
    "deleted_by_id"
}

# -------------------- CONNECTION --------------------

def connect(prefix):
    return psycopg2.connect(
        host=os.getenv(f"{prefix}_HOST"),
        port=os.getenv(f"{prefix}_PORT"),
        dbname=os.getenv(f"{prefix}_NAME"),
        user=os.getenv(f"{prefix}_USER"),
        password=os.getenv(f"{prefix}_PASSWORD")
    )

# -------------------- HELPERS --------------------

def fetch_all(conn, query, params=None):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute(query, params or ())
        return cur.fetchall()

def hash_text(text):
    return md5(text.encode()).hexdigest()

def clean_row_data(row: dict) -> dict:
    """
    Elimina campos de auditoría si existen en la fila.
    """
    return {
        k: v
        for k, v in row.items()
        if k not in IGNORED_FIELDS
    }

# -------------------- EXTENSIONS --------------------

EXTENSIONS_SQL = """
SELECT extname, extversion
FROM pg_extension;
"""

def get_extensions(conn):
    rows = fetch_all(conn, EXTENSIONS_SQL)
    return {r['extname']: r['extversion'] for r in rows}

# -------------------- FUNCTIONS & PROCEDURES --------------------

FUNCTIONS_SQL = """
SELECT
    n.nspname AS schema,
    p.proname AS name,
    pg_get_functiondef(p.oid) AS definition
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
LEFT JOIN pg_depend d
    ON d.objid = p.oid
   AND d.deptype = 'e'
WHERE
    n.nspname NOT IN %s
    AND p.prokind IN ('f', 'p')   -- funciones y procedimientos
    AND d.objid IS NULL;          -- excluye funciones de extensiones
"""

def get_functions(conn):
    rows = fetch_all(conn, FUNCTIONS_SQL, (tuple(EXCLUDED_SCHEMAS),))
    return {
        (r['schema'], r['name']): hash_text(r['definition'])
        for r in rows
    }

# -------------------- INDEXES --------------------

INDEXES_SQL = """
SELECT
    ns.nspname AS schema,
    tbl.relname AS table,
    idx.relname AS index,
    pg_get_indexdef(idx.oid) AS definition
FROM pg_class idx
JOIN pg_index i ON i.indexrelid = idx.oid
JOIN pg_class tbl ON tbl.oid = i.indrelid
JOIN pg_namespace ns ON ns.oid = tbl.relnamespace
WHERE idx.relkind = 'i'
AND ns.nspname NOT IN %s;
"""

def get_indexes(conn):
    rows = fetch_all(conn, INDEXES_SQL, (tuple(EXCLUDED_SCHEMAS),))
    return {
        (r['schema'], r['table'], r['index']): hash_text(r['definition'])
        for r in rows
    }

# -------------------- TABLE DATA --------------------

PK_SQL = """
SELECT a.attname
FROM pg_index i
JOIN pg_attribute a ON a.attrelid = i.indrelid
AND a.attnum = ANY(i.indkey)
WHERE i.indrelid = %s::regclass
AND i.indisprimary;
"""

def get_primary_key(conn, table):
    rows = fetch_all(conn, PK_SQL, (table,))
    return [r['attname'] for r in rows]

def get_table_hashes(conn, schema, table, pk_cols):
    schema_q = f'"{schema}"'
    table_q = f'"{table}"'
    fq = f"{schema_q}.{table_q}"

    if pk_cols:
        pk_expr = " || '|' || ".join([f't."{c}"::text' for c in pk_cols])
        sql = f"""
        SELECT
            {pk_expr} AS pk,
            md5(row_to_json(t)::text) AS hash,
            row_to_json(t) AS data
        FROM {fq} t;
        """
    else:
        sql = f"""
        SELECT
            md5(row_to_json(t)::text) AS pk,
            md5(row_to_json(t)::text) AS hash,
            row_to_json(t)::jsonb AS data
        FROM {fq} t;
        """

    rows = fetch_all(conn, sql)

    result = {}
    for r in rows:
        cleaned = clean_row_data(r['data'])

        result[str(r['pk'])] = {
            "hash": md5(str(cleaned).encode()).hexdigest(),
            "data": cleaned
        }

    return result



# -------------------- TABLE LIST --------------------

TABLES_SQL = """
SELECT table_schema, table_name
FROM information_schema.tables
WHERE table_type='BASE TABLE'
AND table_schema NOT IN %s;
"""

def get_tables(conn):
    return fetch_all(conn, TABLES_SQL, (tuple(EXCLUDED_SCHEMAS),))

# -------------------- COMPARISON ENGINE --------------------

def compare_dict(d1, d2, type_name):
    result = []
    keys = set(d1) | set(d2)

    for k in keys:
        if k not in d1:
            result.append({"type": type_name, "status": "MISSING_IN_DB1", "key": k})
        elif k not in d2:
            result.append({"type": type_name, "status": "MISSING_IN_DB2", "key": k})
        elif d1[k] != d2[k]:
            result.append({"type": type_name, "status": "DIFFERENT", "key": k})

    return result

# -------------------- MAIN --------------------

def main():
    db1 = connect("DB1")
    db2 = connect("DB2")

    report = []

    # Extensions
    report += compare_dict(
        get_extensions(db1),
        get_extensions(db2),
        "extension"
    )

    # Functions / Procedures
    report += compare_dict(
        get_functions(db1),
        get_functions(db2),
        "function"
    )

    # Indexes
    report += compare_dict(
        get_indexes(db1),
        get_indexes(db2),
        "index"
    )

    # Tables & Data
    tables = get_tables(db1)
    for t in tables:
        schema, table = t['table_schema'], t['table_name']
        fq = f"{schema}.{table}"

        pk = get_primary_key(db1, fq)
        d1 = get_table_hashes(db1, schema, table, pk)
        d2 = get_table_hashes(db2, schema, table, pk)

        only_1 = list(d1.keys() - d2.keys())[:MAX_ROWS_PER_TABLE]
        only_2 = list(d2.keys() - d1.keys())[:MAX_ROWS_PER_TABLE]
        diff = [
            k for k in d1.keys() & d2.keys()
            if d1[k]['hash'] != d2[k]['hash']
        ][:MAX_ROWS_PER_TABLE]

        if only_1 or only_2 or diff:
            report.append({
                "type": "table_data",
                "table": fq,
                "only_in_db1": [d1[k]['data'] for k in only_1],
                "only_in_db2": [d2[k]['data'] for k in only_2],
                "different_rows": [
                    {
                        "pk": k,
                        "db1": d1[k]['data'],
                        "db2": d2[k]['data']
                    } for k in diff
                ]
            })

    with open("report_diff.json", "w") as f:
        json.dump(report, f, indent=2, default=str)

    print("✅ Reporte generado: report_diff.json")

if __name__ == "__main__":
    main()
