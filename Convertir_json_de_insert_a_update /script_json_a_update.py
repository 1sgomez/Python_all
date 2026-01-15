import json
import os

# Load the JSON file (your specific filename)
json_file = 'person.json'
if not os.path.exists(json_file):
    print(f"Error: File '{json_file}' not found in current directory.")
    exit(1)

with open(json_file, 'r', encoding='utf-8') as f:
    data = json.load(f)

# The JSON is likely a dict with the SELECT key, so access the array
locations = data.get("SELECT id,\n         name,\n         hierarchy,\n         parent_id,\n         metadata\n  FROM system.geographic_location", [])

# Generate UPDATE statements for all fields except id
updates = []
for loc in locations:
    loc_id = loc.get('id')
    name = loc.get('name', '')
    hierarchy = loc.get('hierarchy', '')
    parent_id = loc.get('parent_id', 'NULL')
    metadata_str = loc.get('metadata', '{}')  # Ensure it's a string; escape if needed

    if loc_id:
        # Escape single quotes in strings (for SQL safety)
        escaped_name = str(name).replace("'", "''")
        escaped_hierarchy = str(hierarchy).replace("'", "''")
        escaped_parent_id = str(parent_id).replace("'", "''") if parent_id != 'NULL' else 'NULL'
        escaped_metadata = str(metadata_str).replace("'", "''")

        # Build the SET clause
        set_clause = f"""SET "name" = '{escaped_name}',
    hierarchy = '{escaped_hierarchy}',
    parent_id = '{escaped_parent_id}',
    metadata = '{escaped_metadata}'::jsonb"""

        update_sql = f"""UPDATE "system".geographic_location
{set_clause}
WHERE id = '{loc_id}';"""
        updates.append(update_sql)

# Output to a file for migration
output_file = 'update_geographic_all_fields.sql'
with open(output_file, 'w', encoding='utf-8') as f:
    f.write('\n'.join(updates) + '\n')

print(f"Generated {len(updates)} UPDATE statements for all fields (name, hierarchy, parent_id, metadata).")
print(f"Saved to '{output_file}' in the current directory ({os.getcwd()}).")
print("Run the SQL file in your PostgreSQL database for the migration.")
print("Note: If parent_id is NULL, it will be set as NULL in SQL.")

# Optional: Print first UPDATE as example
if updates:
    print("\nExample first UPDATE:")
    print(updates[0])
