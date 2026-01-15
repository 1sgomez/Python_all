import pandas as pd
from sqlalchemy import create_engine
import uuid

# SOLUCIÓN AL PROBLEMA DE DECODIFICACIÓN
# El archivo "Cod1.xls" tiene extensión .xls pero en realidad es un archivo TSV (delimitado por tabulaciones)
# con caracteres especiales que requieren codificación latin1

# 1. Leer archivo TSV con la codificación correcta
df = pd.read_csv("Cod1.xls", 
                 sep='\t',           # Separador de tabulación
                 encoding='latin1',  # Codificación para caracteres especiales (ñ, á, é, etc.)
                 engine='python')    # Motor más robusto para archivos complejos

print("✅ Archivo leído correctamente")
print(f"📊 Dimensiones del DataFrame: {df.shape}")

# 2. Limpiar el DataFrame
# Eliminar columnas completamente vacías
df = df.dropna(axis=1, how='all')
# Eliminar filas completamente vacías
df = df.dropna(how='all')

print(f"🧹 Dimensiones después de limpieza: {df.shape}")
print(f"📋 Columnas: {df.columns.tolist()}")

# 3. Mostrar información básica
print("\n📈 PRIMERAS 5 FILAS:")
print(df.head())

# 4. FUNCIÓN PARA DETERMINAR CARGO_NATURE_ID
def determinar_cargo_nature(descripcion, clase_division, mercancia_peligrosa):
    """
    Determina el cargo_nature_id basado en la descripción del producto y otros campos
    """
    descripcion_lower = str(descripcion).lower()
    clase_lower = str(clase_division).lower() if clase_division else ""
    peligrosa = str(mercancia_peligrosa).lower() if mercancia_peligrosa else ""
    
    # Mapeo de UUIDs para cargo_nature
    CARGO_NATURE_IDS = {
        'carga_normal': '7bf33fe5-b9ab-4970-afae-216a3149f82e',
        'carga_peligrosa': '25882f73-4f58-41fb-bf36-412ed8b2128a',
        'desechos_peligrosos': 'e48f0a19-e60b-4a21-b150-e85272af0a81',
        'carga_refrigerada': 'ab45a029-5ed4-4c74-949e-e604b51f57c5',
        'carga_sobredimensionada': 'ad777b96-7770-4e64-a3a0-fd074f9dd6e6',
        'carga_extrapesada': '3e2b742f-124e-4b56-a88f-c08a930b7084',
        'semovientes': '6ba236c7-ab69-4f50-b8ee-c4d1e0edda16'
    }
    
    # Lógica para determinar el tipo de carga
    
    # 1. Semovientes (animales vivos)
    if any(palabra in descripcion_lower for palabra in ['gallina', 'pollo', 'cerdo', 'vaca', 'caballo', 'oveja', 'cabra', 'animal', 'vivo', 'semoviente']):
        return CARGO_NATURE_IDS['semovientes']
    
    # 2. Carga Peligrosa
    if (peligrosa == 'si' or 
        any(palabra in descripcion_lower for palabra in ['explosivo', 'inflamable', 'corrosivo', 'tóxico', 'radioactivo', 'peligroso']) or
        any(palabra in clase_lower for palabra in ['explosivo', 'inflamable', 'corrosivo', 'tóxico', 'radioactivo'])):
        return CARGO_NATURE_IDS['carga_peligrosa']
    
    # 3. Desechos Peligrosos
    if any(palabra in descripcion_lower for palabra in ['desecho', 'residuo', 'basura', 'contaminante']):
        return CARGO_NATURE_IDS['desechos_peligrosos']
    
    # 4. Carga Refrigerada
    if any(palabra in descripcion_lower for palabra in ['refrigerado', 'congelado', 'fresco', 'perecedero', 'lácteo', 'carne', 'pescado', 'fruta', 'verdura']):
        return CARGO_NATURE_IDS['carga_refrigerada']
    
    # 5. Carga Sobredimensionada
    if any(palabra in descripcion_lower for palabra in ['sobredimensionado', 'grande', 'voluminoso', 'maquinaria', 'equipo', 'máquina']):
        return CARGO_NATURE_IDS['carga_sobredimensionada']
    
    # 6. Carga Extrapesada
    if any(palabra in descripcion_lower for palabra in ['pesado', 'extrapesado', 'metal', 'hierro', 'acero', 'concreto', 'piedra']):
        return CARGO_NATURE_IDS['carga_extrapesada']
    
    # 7. Por defecto: Carga Normal
    return CARGO_NATURE_IDS['carga_normal']

# 5. PREPARAR DATOS PARA LA NUEVA TABLA
print("\n🔧 PREPARANDO DATOS PARA transport_product...")

# Crear DataFrame para la nueva tabla
df_transport = df.copy()

# Aplicar la función para determinar cargo_nature_id
df_transport['cargo_nature_id'] = df_transport.apply(
    lambda row: determinar_cargo_nature(
        row.get('NOMBREYDESCRIPCION', ''),
        row.get('CLASEDIVISION', ''),
        row.get('MERCANCIAPELIGROSA', '')
    ), axis=1
)

# 6. GENERAR INSERTS SQL
print("\n📝 GENERANDO INSERTS SQL...")

inserts_sql = []
for index, row in df_transport.iterrows():
    # Generar UUID único para cada registro
    product_id = str(uuid.uuid4())
    
    # Obtener valores de las columnas
    code = str(row.get('CODIGO', '')).strip()
    name = str(row.get('NOMBREYDESCRIPCION', '')).strip()
    is_hydrocarbon = str(row.get('HIDROCARBURO', '')).lower() == 'si'
    is_dangerous_goods = str(row.get('MERCANCIAPELIGROSA', '')).lower() == 'si'
    cargo_nature_id = row['cargo_nature_id']
    
    # Validar que los campos obligatorios no estén vacíos
    if code and name and code != 'nan' and name != 'nan':
        # Escapar comillas simples en el nombre
        name_escaped = name.replace("'", "''")
        
        insert_sql = f"""INSERT INTO national_transport.transport_product (id, code, name, is_hydrocarbon, is_dangerous_goods, cargo_nature_id) 
VALUES ('{product_id}', '{code}', '{name_escaped}', {str(is_hydrocarbon).lower()}, {str(is_dangerous_goods).lower()}, '{cargo_nature_id}');"""
        
        inserts_sql.append(insert_sql)

# 7. GUARDAR INSERTS EN ARCHIVO
print(f"\n💾 Guardando {len(inserts_sql)} inserts en archivo...")

with open('transport_product_inserts.sql', 'w', encoding='utf-8') as f:
    f.write("-- INSERTS PARA TABLA national_transport.transport_product\n")
    f.write("-- Generado automáticamente desde archivo XLS\n\n")
    
    for insert in inserts_sql:
        f.write(insert + "\n")

print("✅ Archivo 'transport_product_inserts.sql' creado exitosamente!")

# 8. MOSTRAR ESTADÍSTICAS
print("\n📊 ESTADÍSTICAS DE LA TRANSFORMACIÓN:")
print(f"Total de registros procesados: {len(df_transport)}")
print(f"Total de inserts generados: {len(inserts_sql)}")

# Mostrar distribución de cargo_nature
cargo_nature_counts = df_transport['cargo_nature_id'].value_counts()
print("\n🔍 DISTRIBUCIÓN DE CARGO_NATURE:")
for cargo_id, count in cargo_nature_counts.items():
    cargo_name = "Carga Normal" if "7bf33fe5" in cargo_id else \
                 "Carga Peligrosa" if "25882f73" in cargo_id else \
                 "Desechos Peligrosos" if "e48f0a19" in cargo_id else \
                 "Carga Refrigerada" if "ab45a029" in cargo_id else \
                 "Carga Sobredimensionada" if "ad777b96" in cargo_id else \
                 "Carga Extrapesada" if "3e2b742f" in cargo_id else \
                 "Semovientes" if "6ba236c7" in cargo_id else "Desconocido"
    print(f"  {cargo_name}: {count} registros")

# Mostrar algunos ejemplos de inserts
print("\n📋 EJEMPLOS DE INSERTS GENERADOS:")
for i, insert in enumerate(inserts_sql[:3]):
    print(f"Ejemplo {i+1}:")
    print(insert)
    print()

print("🎉 TRANSFORMACIÓN COMPLETADA!")
print("💡 Revisa el archivo 'transport_product_inserts.sql' para los inserts generados")





