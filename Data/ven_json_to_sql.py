import json
import argparse
import re

def sanitize_ltree_name(name):
    """
    Sanitize name for ltree: replace spaces with _, title case each word, preserve accents.
    E.g., "Valmore Rodríguez" -> "Valmore_Rodríguez"
    """
    if not name:
        return ''
    # Split by spaces, capitalize each word (handles unicode/accents)
    words = name.split()
    sanitized_words = [word.capitalize() for word in words]
    return '_'.join(sanitized_words)

def coords_to_wkt(coordinates, geom_type='MultiPolygon'):
    """
    Convert GeoJSON coordinates to WKT MULTIPOLYGON or POLYGON string.
    Handles both Polygon and MultiPolygon types.
    coordinates: GeoJSON coordinates array.
    geom_type: 'Polygon' or 'MultiPolygon' from geometry type.
    """
    if not coordinates:
        print(f"Debug: No coordinates provided for geom_type {geom_type}")
        return 'MULTIPOLYGON EMPTY'
    
    # Detect mislabeled geometry type: MultiPolygon with single polygon structure
    mislabeled_as_polygon = False
    if geom_type == 'MultiPolygon' and coordinates and len(coordinates) == 1:
        potential_polygon = coordinates[0]
        if isinstance(potential_polygon, list) and len(potential_polygon) > 3:
            # Sample check if it's list of rings, where first ring is list of [x, y]
            is_polygon_structure = True
            if len(potential_polygon) > 0:
                first_ring = potential_polygon[0]
                sample_size = min(5, len(first_ring))
                for pos in first_ring[:sample_size]:
                    if not (isinstance(pos, list) and len(pos) == 2 and
                            isinstance(pos[0], (int, float)) and isinstance(pos[1], (int, float))):
                        is_polygon_structure = False
                        break
            if is_polygon_structure:
                print(f"Debug: Mislabeled MultiPolygon detected as single Polygon structure for {geom_type}")
                geom_type = 'Polygon'
                # Flatten: treat the single polygon as direct coordinates (list of rings)
                coordinates = potential_polygon
                mislabeled_as_polygon = True
    
    # Normalize to list of polygons (each polygon is list of rings)
    if geom_type == 'Polygon':
        # For Polygon: coordinates is directly list of rings -> wrap as single polygon
        polygons = [coordinates]
    elif geom_type == 'MultiPolygon':
        # For MultiPolygon: coordinates is list of (list of rings)
        polygons = coordinates
    else:
        # Fallback to MultiPolygon assumption
        polygons = coordinates
    
    polygons_str = []
    for polygon in polygons:
        if not polygon:
            continue
        rings = []
        for ring in polygon:
            if not ring or not isinstance(ring, list):
                continue
            points = []
            # Handle both nested [[x,y]] and flat [x,y,x,y,...] coordinates
            if len(ring) > 0 and isinstance(ring[0], (int, float)):
                # Flat format: pair up consecutive x,y
                i = 0
                while i + 1 < len(ring):
                    x = ring[i]
                    y = ring[i + 1]
                    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                        points.append(f'{x} {y}')
                    i += 2
                if len(points) < 3:  # Invalid polygon (needs at least 3 points to close)
                    print(f"Debug: Flat ring has insufficient points ({len(points)}) for polygon in {geom_type}")
            else:
                # Nested format: list of [x,y]
                for coord in ring:
                    if isinstance(coord, (list, tuple)) and len(coord) >= 2:
                        x, y = coord[0], coord[1]
                        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                            points.append(f'{x} {y}')
            if points and len(points) >= 3:  # Valid polygon ring
                rings.append(f'({", ".join(points)})')
            else:
                print(f"Debug: No valid points in ring for geom_type {geom_type}. Ring sample: {str(ring[:3]) if ring else 'empty'}, extracted {len(points)} points")
        if rings:
            poly_str = ', '.join(rings)
            polygons_str.append(f'({poly_str})')
    
    if not polygons_str:
        return 'MULTIPOLYGON EMPTY'
    
    if geom_type == 'Polygon' and len(polygons_str) == 1:
        # For single Polygon, return POLYGON WKT without extra wrapping
        single_poly = polygons_str[0]
        # single_poly is '({poly_str})', but poly_str is already ', '.join(rings) with each ring as '({points})'
        # So strip the outer () for the polygon level
        if single_poly.startswith('(') and single_poly.endswith(')'):
            inner = single_poly[1:-1]
            wkt = f'POLYGON ({inner})'
        else:
            wkt = f'POLYGON ({single_poly})'
    else:
        # For MultiPolygon or multiple, use MULTIPOLYGON
        wkt = f'MULTIPOLYGON ({", ".join(polygons_str)})'
    
    return wkt

# Function to escape SQL strings (basic, handles single quotes)
def escape_sql(value):
    if value is None:
        return ''
    return str(value).replace("'", "''")

# =====================================
# CONFIGURACIÓN EXPLÍCITA - EDITA AQUÍ PARA CAMBIOS RÁPIDOS
# =====================================
# Archivos JSON de entrada (cambia las rutas según tus archivos)
DEP_JSON_PATH = 'ven_dep.json'  # Archivo JSON para nivel 1 (e.g., departamentos/estados)
MUN_JSON_PATH = 'ven_mun.json'  # Archivo JSON para nivel 2 (e.g., municipios/ciudades)

# Archivo de salida SQL (cambia para guardar en un archivo específico)
OUTPUT_SQL_FILE = 'venezuela_inserts.sql'  # Archivo donde se guardará el SQL generado (vacío = solo imprimir a consola)

# Incluir creación de tabla (si True, agrega CREATE TABLE al inicio del SQL)
INCLUDE_CREATE_TABLE = False  # Cambia a True si necesitas crear la tabla (pero ya existe en schema 'system')

# Saltar features con geometría vacía (MULTIPOLYGON EMPTY)
SKIP_EMPTY_GEOM = True  # Skip features with empty or invalid geometry to avoid errors

# Nombre completo de la tabla con schema (e.g., 'system.geographic_location')
TABLE_NAME = 'system.geographic_location'  # Tabla con schema (default: system.geographic_location)

# Valores para jerarquía y metadata
COUNTRY = 'Venezuela'  # Nombre del país (usado en hierarchy y metadata)
CONTINENT = 'South_America'  # Continente para hierarchy (e.g., Earth.{CONTINENT}.{COUNTRY})

# Tipos de niveles en metadata
LEVEL1_TYPE = 'Departamento'  # Tipo para nivel 1 (e.g., 'Departamento', 'Estado')
LEVEL2_TYPE = 'Municipio'     # Tipo para nivel 2 (e.g., 'Municipio', 'Ciudad')

# Propiedades en el JSON (de GADM u otros)
LEVEL1_PROP = 'NAME_1'  # Propiedad para nombre de nivel 1 (e.g., 'NAME_1')
LEVEL2_PROP = 'NAME_2'  # Propiedad para nombre de nivel 2 (e.g., 'NAME_2')
PARENT_PROP = 'NAME_1'  # Propiedad para nombre del padre en nivel 2 (e.g., 'NAME_1' para estado)

# IDs fijos (UUIDs - cambia si es necesario)
PARENT_ID_LEVEL1 = '20efd23b-3174-4bdc-875b-cf6304a85440'  # Parent ID para inserts de nivel 1
CREATED_BY_ID = 'f0d24e2f-b8e9-40f6-939b-2dc88999528f'    # Created_by_id para todos los inserts

# Otras opciones (opcional)
SRID = 4326  # SRID para geometría (default: 4326 para WGS84)
AUDIT_STATUS = 'C'  # Audit status (default: 'C')

# Configuración de columnas para CREATE TABLE (solo si INCLUDE_CREATE_TABLE=True; ajusta tipos si es necesario)
ID_TYPE = 'UUID PRIMARY KEY DEFAULT gen_random_uuid()'  # Tipo para id
CREATED_AT_TYPE = 'TIMESTAMP DEFAULT now()'  # Tipo para created_at
AUDIT_STATUS_TYPE = 'CHAR(1) DEFAULT \'C\''  # Tipo para audit_status
NAME_TYPE = 'VARCHAR(255)'  # Tipo para name
GEOM_TYPE = f'GEOMETRY(MultiPolygon, {SRID})'  # Tipo para geom (requiere PostGIS)
HIERARCHY_TYPE = 'VARCHAR(500)'  # Tipo para hierarchy
CREATED_BY_ID_TYPE = 'UUID'  # Tipo para created_by_id
PARENT_ID_TYPE = 'UUID'  # Tipo para parent_id
METADATA_TYPE = 'JSONB'  # Tipo para metadata (JSONB para PostgreSQL)
# =====================================
# FIN DE CONFIGURACIÓN - No edites abajo a menos que sepas lo que haces
# =====================================

def generate_inserts(dep_json, mun_json, country, continent, level1_type, level2_type, level1_prop, level2_prop, parent_prop, parent_id_level1, created_by_id, table_name, srid, audit_status, output_file=None, include_create_table=False, skip_empty_geom=False, id_type=None, created_at_type=None, audit_status_type=None, name_type=None, geom_type=None, hierarchy_type=None, created_by_id_type=None, parent_id_type=None, metadata_type=None):
    """
    Generate SQL INSERT statements for level 1 and level 2.
    """
    
    base_hierarchy = f'Earth.{continent}.{country}'
    sql_statements = []
    skipped_count = 0
    
    # Add CREATE TABLE if requested
    if include_create_table:
        # Extract schema and table for CREATE (assume format 'schema.table')
        schema, table = table_name.split('.') if '.' in table_name else ('public', table_name)
        create_table_sql = f"""-- Enable PostGIS extension if not already (run once per DB)
-- CREATE EXTENSION IF NOT EXISTS postgis;

-- Create table if not exists in schema {schema}
CREATE TABLE IF NOT EXISTS {table_name} (
    id {id_type},
    created_at {created_at_type},
    audit_status {audit_status_type},
    name {name_type},
    geom {geom_type},
    hierarchy {hierarchy_type},
    created_by_id {created_by_id_type},
    parent_id {parent_id_type},
    metadata {metadata_type},
    PRIMARY KEY (id)
);

-- Add indexes for performance (optional)
CREATE INDEX IF NOT EXISTS idx_{table}_geom ON {table_name} USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_{table}_name ON {table_name} (name);
CREATE INDEX IF NOT EXISTS idx_{table}_hierarchy ON {table_name} (hierarchy);"""
        sql_statements.append(create_table_sql)
        print(create_table_sql)
    
    # Load and process level 1
    print(f"\n-- INSERTS FOR LEVEL 1 ({level1_type.upper()}) FROM {dep_json}")
    sql_statements.append(f"\n-- INSERTS FOR LEVEL 1 ({level1_type.upper()}) FROM {dep_json}")
    try:
        with open(dep_json, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                level1_data = data
            else:
                level1_data = data.get('features', [])
                if not level1_data:
                    print(f"Warning: No 'features' found in {dep_json}. Treating root as features.")
                    level1_data = data if isinstance(data, list) else []
    except Exception as e:
        print(f"Error loading {dep_json}: {e}")
        return
    
    for feature in level1_data:
        properties = feature.get('properties', {})
        geometry = feature.get('geometry') or {}
        
        original_name = properties.get(level1_prop, '')
        name = escape_sql(original_name)
        if not name:
            print(f"Skipping feature without {level1_prop}: {properties}")
            continue
        
        sanitized_name = sanitize_ltree_name(original_name)
        
        geom_type = geometry.get('type', 'MultiPolygon')
        coords = geometry.get('coordinates', [])
        
        # Handle potential mislabeled Polygon as Multi or vice versa
        if geom_type == 'Polygon' and coords and isinstance(coords, list) and len(coords) > 0:
            first_item = coords[0]
            if isinstance(first_item, list) and len(first_item) > 0:
                second_item = first_item[0]
                if isinstance(second_item, list) and len(second_item) > 0:
                    third_item = second_item[0]
                    if isinstance(third_item, list) and len(third_item) >= 2:
                        # Extra nesting level: treat as MultiPolygon structure
                        geom_type = 'MultiPolygon'
        
        wkt = coords_to_wkt(coords, geom_type)
        
        if wkt == 'MULTIPOLYGON EMPTY':
            print(f"Debug: Empty WKT for level 1 '{original_name}'. Geom type: {geom_type}, Coords len: {len(coords)}, Sample coords: {str(coords)[:200]}")
        
        if skip_empty_geom and wkt == 'MULTIPOLYGON EMPTY':
            print(f"Skipping level 1 '{original_name}' due to empty geometry")
            skipped_count += 1
            continue
        
        hierarchy = f'{base_hierarchy}.{sanitized_name}'
        metadata = json.dumps({
            "location": {
                "type": level1_type,
                "state": original_name,
                "country": country
            }
        }, ensure_ascii=False)
        
        sql = f"""INSERT INTO {table_name} (id, created_at, audit_status, name, geom, hierarchy, created_by_id, parent_id, metadata)
VALUES (gen_random_uuid(), now(), '{audit_status}', '{name}', ST_GeomFromText('{wkt}', {srid}), '{hierarchy}', '{created_by_id}', '{parent_id_level1}', '{metadata}');"""
        sql_statements.append(sql)
        print(sql)
    
    # Load and process level 2
    print(f"\n-- INSERTS FOR LEVEL 2 ({level2_type.upper()}) FROM {mun_json}")
    sql_statements.append(f"\n-- INSERTS FOR LEVEL 2 ({level2_type.upper()}) FROM {mun_json}")
    try:
        with open(mun_json, 'r', encoding='utf-8') as f:
            data = json.load(f)
            if isinstance(data, list):
                level2_data = data
            else:
                level2_data = data.get('features', [])
                if not level2_data:
                    print(f"Warning: No 'features' found in {mun_json}. Treating root as features.")
                    level2_data = data if isinstance(data, list) else []
    except Exception as e:
        print(f"Error loading {mun_json}: {e}")
        return
    
    for feature in level2_data:
        properties = feature.get('properties', {})
        geometry = feature.get('geometry') or {}
        
        original_name = properties.get(level2_prop, '')
        original_parent_name = properties.get(parent_prop, '')
        name = escape_sql(original_name)
        parent_name = escape_sql(original_parent_name)
        if not name or not parent_name:
            print(f"Skipping feature without {level2_prop} or {parent_prop}: {properties}")
            continue
        
        sanitized_name = sanitize_ltree_name(original_name)
        sanitized_parent_name = sanitize_ltree_name(original_parent_name)
        
        geom_type = geometry.get('type', 'MultiPolygon')
        coords = geometry.get('coordinates', [])
        
        # Handle potential mislabeled Polygon as Multi or vice versa
        if geom_type == 'Polygon' and coords and isinstance(coords, list) and len(coords) > 0:
            first_item = coords[0]
            if isinstance(first_item, list) and len(first_item) > 0:
                second_item = first_item[0]
                if isinstance(second_item, list) and len(second_item) > 0:
                    third_item = second_item[0]
                    if isinstance(third_item, list) and len(third_item) >= 2:
                        # Extra nesting level: treat as MultiPolygon structure
                        geom_type = 'MultiPolygon'
        
        wkt = coords_to_wkt(coords, geom_type)
        
        if wkt == 'MULTIPOLYGON EMPTY':
            print(f"Debug: Empty WKT for level 2 '{original_name}' (parent: {original_parent_name}). Geom type: {geom_type}, Coords len: {len(coords)}, Sample coords: {str(coords)[:200]}")
        
        if skip_empty_geom and wkt == 'MULTIPOLYGON EMPTY':
            print(f"Skipping level 2 '{original_name}' (parent: {original_parent_name}) due to empty geometry")
            skipped_count += 1
            continue
        
        hierarchy = f'{base_hierarchy}.{sanitized_parent_name}.{sanitized_name}'
        metadata = json.dumps({
            "location": {
                "city": original_name,
                "type": level2_type,
                "state": original_parent_name,
                "country": country
            }
        }, ensure_ascii=False)
        
        parent_subquery = f"(SELECT id FROM {table_name} WHERE name = '{parent_name}' LIMIT 1)"
        
        sql = f"""INSERT INTO {table_name} (id, created_at, audit_status, name, geom, hierarchy, created_by_id, parent_id, metadata)
VALUES (gen_random_uuid(), now(), '{audit_status}', '{name}', ST_GeomFromText('{wkt}', {srid}), '{hierarchy}', '{created_by_id}', {parent_subquery}, '{metadata}');"""
        sql_statements.append(sql)
        print(sql)
    
    sql_statements.append(f"\n-- End of SQL inserts for {country}. Run level 1 first, then level 2.")
    if skipped_count > 0:
        sql_statements.append(f"-- Skipped {skipped_count} features with empty geometry.")
        print(f"\n-- Skipped {skipped_count} features with empty geometry.")
    print(f"\n-- End of SQL inserts for {country}. Run level 1 first, then level 2.")
    
    # Save to file if specified
    if output_file:
        try:
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write('\n'.join(sql_statements) + '\n')
            print(f"SQL statements saved to: {output_file}")
        except Exception as e:
            print(f"Error saving to {output_file}: {e}")

if __name__ == "__main__":
    # Valores por defecto de la config (pueden ser sobrescritos por argumentos CLI)
    dep_json = DEP_JSON_PATH
    mun_json = MUN_JSON_PATH
    country = COUNTRY
    continent = CONTINENT
    level1_type = LEVEL1_TYPE
    level2_type = LEVEL2_TYPE
    level1_prop = LEVEL1_PROP
    level2_prop = LEVEL2_PROP
    parent_prop = PARENT_PROP
    parent_id_level1 = PARENT_ID_LEVEL1
    created_by_id = CREATED_BY_ID
    table_name = TABLE_NAME
    srid = SRID
    audit_status = AUDIT_STATUS
    output_file = OUTPUT_SQL_FILE if OUTPUT_SQL_FILE else None
    include_create_table = INCLUDE_CREATE_TABLE
    skip_empty_geom = SKIP_EMPTY_GEOM
    id_type = ID_TYPE
    created_at_type = CREATED_AT_TYPE
    audit_status_type = AUDIT_STATUS_TYPE
    name_type = NAME_TYPE
    geom_type = GEOM_TYPE
    hierarchy_type = HIERARCHY_TYPE
    created_by_id_type = CREATED_BY_ID_TYPE
    parent_id_type = PARENT_ID_TYPE
    metadata_type = METADATA_TYPE
    
    # Argumentos CLI opcionales para sobrescribir config
    parser = argparse.ArgumentParser(description="Generate SQL INSERTs from GeoJSON files. Edita la CONFIGURACIÓN arriba para cambios rápidos.")
    parser.add_argument('--dep_json', help=f'Path to level 1 JSON (default: {DEP_JSON_PATH})')
    parser.add_argument('--mun_json', help=f'Path to level 2 JSON (default: {MUN_JSON_PATH})')
    parser.add_argument('--country', help=f'Country name (default: {COUNTRY})')
    parser.add_argument('--continent', default=CONTINENT, help=f'Continent (default: {CONTINENT})')
    parser.add_argument('--level1_type', help=f'Type for level 1 (default: {LEVEL1_TYPE})')
    parser.add_argument('--level2_type', help=f'Type for level 2 (default: {LEVEL2_TYPE})')
    parser.add_argument('--level1_prop', help=f'Property for level 1 name (default: {LEVEL1_PROP})')
    parser.add_argument('--level2_prop', help=f'Property for level 2 name (default: {LEVEL2_PROP})')
    parser.add_argument('--parent_prop', help=f'Parent property in level 2 (default: {PARENT_PROP})')
    parser.add_argument('--parent_id_level1', help=f'Parent ID for level 1 (default: {PARENT_ID_LEVEL1})')
    parser.add_argument('--created_by_id', help=f'Created by ID (default: {CREATED_BY_ID})')
    parser.add_argument('--table_name', default=TABLE_NAME, help=f'Table name with schema (default: {TABLE_NAME})')
    parser.add_argument('--srid', type=int, default=SRID, help=f'SRID for geom (default: {SRID})')
    parser.add_argument('--audit_status', default=AUDIT_STATUS, help=f'Audit status (default: {AUDIT_STATUS})')
    parser.add_argument('--output_file', help=f'SQL output file (default: {OUTPUT_SQL_FILE or "console only"})')
    parser.add_argument('--include_create_table', type=bool, default=INCLUDE_CREATE_TABLE, help=f'Include CREATE TABLE (default: {INCLUDE_CREATE_TABLE})')
    parser.add_argument('--skip_empty_geom', type=bool, default=SKIP_EMPTY_GEOM, help=f'Skip features with empty geom (default: {SKIP_EMPTY_GEOM})')
    
    args = parser.parse_args()
    
    # Sobrescribir con argumentos si se proporcionan
    if args.dep_json:
        dep_json = args.dep_json
    if args.mun_json:
        mun_json = args.mun_json
    if args.country:
        country = args.country
    if args.level1_type:
        level1_type = args.level1_type
    if args.level2_type:
        level2_type = args.level2_type
    if args.level1_prop:
        level1_prop = args.level1_prop
    if args.level2_prop:
        level2_prop = args.level2_prop
    if args.parent_prop:
        parent_prop = args.parent_prop
    if args.parent_id_level1:
        parent_id_level1 = args.parent_id_level1
    if args.created_by_id:
        created_by_id = args.created_by_id
    if args.table_name:
        table_name = args.table_name
    if args.srid is not None:
        srid = args.srid
    if args.audit_status:
        audit_status = args.audit_status
    if args.output_file:
        output_file = args.output_file
    else:
        output_file = OUTPUT_SQL_FILE if OUTPUT_SQL_FILE else None
    if args.include_create_table is not None:
        include_create_table = args.include_create_table
    if args.skip_empty_geom is not None:
        skip_empty_geom = args.skip_empty_geom
    
    generate_inserts(
        dep_json, mun_json, country, continent, level1_type, level2_type,
        level1_prop, level2_prop, parent_prop, parent_id_level1, created_by_id,
        table_name, srid, audit_status, output_file, include_create_table, skip_empty_geom,
        id_type, created_at_type, audit_status_type, name_type, geom_type,
        hierarchy_type, created_by_id_type, parent_id_type, metadata_type
    )