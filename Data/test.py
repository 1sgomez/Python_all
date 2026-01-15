import json
import psycopg2
from psycopg2.extras import execute_values

# Database connection parameters (update these!)
DB_HOST = 'localhost'
DB_PORT = 5432
DB_NAME = 'work'  # e.g., 'postgres'
DB_USER = 'postgres'  # e.g., 'postgres'
DB_PASSWORD = 'admin'  # e.g., 'password'

# File path to your JSON
JSON_FILE_PATH = 'desc_gadm41_VEN_1.json'

def ensure_table_exists(cursor):
    """Ensure the table exists (create if not)."""
    create_table_sql = """
    CREATE TABLE IF NOT EXISTS estados_venezuela (
        gid INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        geometry GEOMETRY(MultiPolygon, 4326)
    );
    """
    cursor.execute(create_table_sql)
    print("Table 'estados_venezuela' ensured (created if needed).")

def update_data_from_json(cursor, features):
    """Update existing data from GeoJSON features in the table."""
    updates_executed = 0
    for feature in features:
        gid = feature['properties']['GID_1']
        name = feature['properties']['NAME_1']
        geometry_json = json.dumps(feature['geometry'])  # As JSON string for ST_GeomFromGeoJSON
        
        # Check if row exists first (optional, but prevents errors)
        check_sql = "SELECT COUNT(*) FROM estados_venezuela WHERE gid = %s;"
        cursor.execute(check_sql, (gid,))
        if cursor.fetchone()[0] == 0:
            print(f"Skipping GID {gid} ('{name}') - row does not exist. Run INSERT script first if needed.")
            continue
        
        # SQL UPDATE
        update_sql = """
        UPDATE estados_venezuela
        SET name = %s, geometry = ST_GeomFromGeoJSON(%s)
        WHERE gid = %s;
        """
        result = cursor.execute(update_sql, (name, geometry_json, gid))
        if result.rowcount > 0:
            updates_executed += 1
            print(f"Updated GID {gid} ('{name}').")
        else:
            print(f"No update for GID {gid} - row not found.")
    
    print(f"Completed {updates_executed} updates.")

def generate_update_sql_file(features, output_file='update_geographic_all_fields.sql'):
    """Alternative: Generate UPDATE SQL to a file without executing."""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("-- UPDATE script for estados_venezuela table\n")
        f.write("-- Run this in your PostgreSQL DB to update geometries.\n\n")
        for feature in features:
            gid = feature['properties']['GID_1']
            name = feature['properties']['NAME_1']
            geometry_json = json.dumps(feature['geometry'])
            f.write(f"UPDATE estados_venezuela SET name = '{name}', geometry = ST_GeomFromGeoJSON('{geometry_json}') WHERE gid = {gid};\n")
    print(f"UPDATE SQL written to '{output_file}'.")

def main():
    # Connect to PostgreSQL
    conn = psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )
    cursor = conn.cursor()
    
    try:
        # Read the JSON file
        with open(JSON_FILE_PATH, 'r', encoding='utf-8') as f:
            data
