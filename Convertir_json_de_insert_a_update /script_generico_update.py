import json
import os
import re

# === CONFIGURACIÓN ===
json_file = "vehicle_combination_new.json"          # Archivo de entrada
output_file = "vehicle_combination_new.sql"  # Archivo de salida
# ======================

# Verificar archivo JSON
if not os.path.exists(json_file):
    print(f"❌ Error: No se encontró '{json_file}' en el directorio actual.")
    exit(1)

with open(json_file, 'r', encoding='utf-8') as f:
    data = json.load(f)

# === Detección automática de esquema, tabla y campos ===
if isinstance(data, dict) and len(data) == 1:
    query_key = list(data.keys())[0]
    data = list(data.values())[0]

    # Extraer esquema.tabla y campos de la cadena tipo:
    # "select id, first_name, second_name from stakeholder.person"
    match = re.search(
        r"select\s+(.*?)\s+from\s+([\w\.]+)", query_key, re.IGNORECASE
    )

    if not match:
        print("❌ No se pudo interpretar el formato de la clave del JSON.")
        exit(1)

    field_str, table_name = match.groups()
    fields = [f.strip() for f in field_str.split(",")]
else:
    print("❌ El JSON no tiene el formato esperado (clave única con SELECT ... FROM ...).")
    exit(1)

if not isinstance(data, list):
    print("❌ Error: El JSON debe contener una lista de objetos (filas).")
    exit(1)

# Detectar campo 'id' (clave primaria)
id_field = next((f for f in fields if f.lower() == "id"), None)
if not id_field:
    print("⚠️ No se encontró campo 'id'; se requiere especificarlo manualmente.")
    exit(1)

# Excluir 'id' de los campos a actualizar
fields_to_update = [f for f in fields if f != id_field]

# === Generación de sentencias UPDATE ===
updates = []
for row in data:
    if id_field not in row:
        continue

    row_id = row[id_field]
    set_clauses = []

    for field in fields_to_update:
        value = row.get(field, None)
        if value is None or value == "NULL":
            set_clauses.append(f'{field} = NULL')
        else:
            escaped_value = str(value).replace("'", "''")
            set_clauses.append(f"{field} = '{escaped_value}'")

    set_clause = "SET " + ", ".join(set_clauses)
    update_sql = f"""UPDATE {table_name}
{set_clause}
WHERE {id_field} = '{row_id}';"""

    updates.append(update_sql)

# === Guardar a archivo ===
with open(output_file, 'w', encoding='utf-8') as f:
    f.write('\n'.join(updates) + '\n')

print(f"✅ Generadas {len(updates)} sentencias UPDATE para {len(fields_to_update)} campo(s).")
print(f"🧱 Tabla: {table_name}")
print(f"🗝️  ID field: {id_field}")
print(f"💾 Guardado en: {output_file} ({os.getcwd()})")

# Mostrar ejemplo
if updates:
    print("\nEjemplo del primer UPDATE generado:\n")
    print(updates[0])
