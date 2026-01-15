import psycopg2
from psycopg2 import sql
import json
import hashlib

# ======================================================
# CONFIGURACIÓN
# ======================================================

DB1_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "postgres",
    "password": "admin",
    "dbname": "db_sanitizada",
}

DB2_CONFIG = {
    "host": "localhost",
    "port": 5432,
    "user": "postgres",
    "password": "admin",
    "dbname": "db_no_sanitizacion",
}

TABLES_TO_COMPARE = [
    ("stakeholder", "ciiu"),
    # agrega más aquí
]

IGNORED_FIELDS = {
    "id",
    "created_at",
    "updated_at",
    "deleted_at",
    "created_by_id",
    "updated_by_id",
    "deleted_by_id",
}

MAX_ROWS_PER_TABLE = 20

# ======================================================
# CONEXIÓN
# ======================================================

def connect_db(cfg):
    return psycopg2.connect(**cfg)

# ======================================================
# NORMALIZACIÓN Y HASH
# ======================================================

def normalize_value(v):
    if v is None:
        return None
    if isinstance(v, str):
        return v.strip()
    return v


def clean_row(row: dict):
    return {
        k: normalize_value(v)
        for k, v in row.items()
        if k not in IGNORED_FIELDS
    }


def row_hash(row: dict):
    payload = json.dumps(row, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

# ======================================================
# LECTURA SEGURA DE TABLAS
# ======================================================

def get_table_rows(conn, schema, table):
    q = sql.SQL("SELECT * FROM {}.{}").format(
        sql.Identifier(schema),
        sql.Identifier(table),
    )

    with conn.cursor() as cur:
        cur.execute(q)
        cols = [d.name for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

# ======================================================
# COMPARACIÓN FUNCIONAL
# ======================================================

def compare_table_data(conn1, conn2, schema, table):
    rows1 = get_table_rows(conn1, schema, table)
    rows2 = get_table_rows(conn2, schema, table)

    idx1 = {}
    idx2 = {}

    for r in rows1:
        clean = clean_row(r)
        h = row_hash(clean)
        idx1.setdefault(h, {"ids": [], "data": clean})
        idx1[h]["ids"].append(r.get("id"))

    for r in rows2:
        clean = clean_row(r)
        h = row_hash(clean)
        idx2.setdefault(h, {"ids": [], "data": clean})
        idx2[h]["ids"].append(r.get("id"))

    high_impact = []
    low_impact = []

    all_hashes = set(idx1) | set(idx2)

    for h in all_hashes:
        in1 = h in idx1
        in2 = h in idx2

        if in1 and in2:
            ids1 = set(idx1[h]["ids"])
            ids2 = set(idx2[h]["ids"])

            if ids1 != ids2:
                low_impact.append({
                    "table": f"{schema}.{table}",
                    "impact": "LOW",
                    "reason": "SAME_DATA_DIFFERENT_ID",
                    "db1_ids": list(ids1),
                    "db2_ids": list(ids2),
                    "data": idx1[h]["data"],
                })

        elif in1:
            high_impact.append({
                "table": f"{schema}.{table}",
                "impact": "HIGH",
                "reason": "ONLY_IN_DB1",
                "ids": idx1[h]["ids"],
                "data": idx1[h]["data"],
            })

        elif in2:
            high_impact.append({
                "table": f"{schema}.{table}",
                "impact": "HIGH",
                "reason": "ONLY_IN_DB2",
                "ids": idx2[h]["ids"],
                "data": idx2[h]["data"],
            })

    return high_impact, low_impact

# ======================================================
# MAIN
# ======================================================

def main():
    db1 = connect_db(DB1_CONFIG)
    db2 = connect_db(DB2_CONFIG)

    report = {
        "impact_high": [],
        "impact_low": [],
    }

    for schema, table in TABLES_TO_COMPARE:
        hi, lo = compare_table_data(db1, db2, schema, table)
        report["impact_high"].extend(hi[:MAX_ROWS_PER_TABLE])
        report["impact_low"].extend(lo[:MAX_ROWS_PER_TABLE])

    with open("db_comparison_report.json", "w") as f:
        json.dump(report, f, indent=2, default=str)

    print("✔ Reporte generado: db_comparison_report.json")
    print(f"🔴 Impacto ALTO : {len(report['impact_high'])}")
    print(f"🟢 Impacto BAJO : {len(report['impact_low'])}")

    db1.close()
    db2.close()


if __name__ == "__main__":
    main()
