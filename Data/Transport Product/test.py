import pandas as pd
from sqlalchemy import create_engine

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

# print("\n📊 INFORMACIÓN DEL DATAFRAME:")
# print(df.info())

# print("\n📊 ESTADÍSTICAS BÁSICAS:")
# print(f"Total de registros: {len(df)}")
# print(f"Tipos únicos: {df['TIPO'].unique()}")
# print(f"Clases únicas: {sorted(df['CLASEDIVISION'].unique())}")

# # 4. Ejemplo de análisis básico
# print("\n🔍 ANÁLISIS POR CLASE:")
# clase_counts = df['CLASEDIVISION'].value_counts()
# print(clase_counts.head(10))

# print("\n🔍 ANÁLISIS POR TIPO:")
# tipo_counts = df['TIPO'].value_counts()
# print(tipo_counts)

# # 5. El DataFrame está listo para usar con SQLAlchemy
# print(f"\n✅ DataFrame '{df.name if hasattr(df, 'name') else 'df'}' listo para usar")
# print("💡 Puedes continuar con tu análisis o conexión a base de datos")



# # 4. CONEXIÓN A POSTGRESQL
# print("\n🔌 CONECTANDO A POSTGRESQL...")

# # Configuración de PostgreSQL (configuraciones por defecto)
# DB_CONFIG = {
#     'host': 'localhost',           # Host por defecto
#     'port': 5432,                  # Puerto por defecto
#     'database': 'data',            # Base de datos 'data'
#     'user': 'postgres',            # Usuario por defecto
#     'password': 'postgres'         # Contraseña por defecto (cambiar si es necesario)
# }

# # Crear conexión SQLAlchemy
# try:
#     # String de conexión para SQLAlchemy
#     connection_string = f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['database']}"
    
#     # Crear engine de SQLAlchemy
#     engine = create_engine(connection_string)
    
#     # Probar conexión
#     with engine.connect() as connection:
#         print("✅ Conexión a PostgreSQL exitosa!")
        
#         # Verificar si la tabla ya existe
#         result = connection.execute("SELECT EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'codigos_mercancia')")
#         table_exists = result.scalar()
        
#         if table_exists:
#             print("⚠️  La tabla 'codigos_mercancia' ya existe")
#             # Opción: eliminar tabla existente y recrear
#             # connection.execute("DROP TABLE IF EXISTS codigos_mercancia")
#             # print("🗑️  Tabla anterior eliminada")
        
#         # Crear tabla si no existe
#         if not table_exists:
#             print("📋 Creando tabla 'codigos_mercancia'...")
            
#             # SQL para crear la tabla
#             create_table_sql = """
#             CREATE TABLE codigos_mercancia (
#                 id SERIAL PRIMARY KEY,
#                 fecha_ingreso TIMESTAMP,
#                 tipo VARCHAR(10),
#                 codigo VARCHAR(20),
#                 capitulo TEXT,
#                 partida TEXT,
#                 necesita_subpartida VARCHAR(10),
#                 hidrocarburo VARCHAR(10),
#                 unidad_galones VARCHAR(10),
#                 impo_consumo VARCHAR(10),
#                 mercancia_peligrosa VARCHAR(10),
#                 clase_division VARCHAR(20),
#                 peligro_secundario VARCHAR(20),
#                 grupo_embalaje_envase VARCHAR(10),
#                 nombre_descripcion TEXT,
#                 alerta VARCHAR(10),
#                 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
#             );
#             """
            
#             connection.execute(create_table_sql)
#             print("✅ Tabla 'codigos_mercancia' creada exitosamente")
        
#         # 5. MIGRAR DATOS A POSTGRESQL
#         print("\n📤 MIGRANDO DATOS A POSTGRESQL...")
        
#         # Preparar DataFrame para migración
#         df_migrate = df.copy()
        
#         # Renombrar columnas para que coincidan con la base de datos
#         column_mapping = {
#             'FECHAINGRESO': 'fecha_ingreso',
#             'TIPO': 'tipo',
#             'CODIGO': 'codigo',
#             'CAPITULO': 'capitulo',
#             'PARTIDA': 'partida',
#             'NECESITASUBPARTIDA': 'necesita_subpartida',
#             'HIDROCARBURO': 'hidrocarburo',
#             'UNIDADGALONES': 'unidad_galones',
#             'IMPOCONSUMO': 'impo_consumo',
#             'MERCANCIAPELIGROSA': 'mercancia_peligrosa',
#             'CLASEDIVISION': 'clase_division',
#             'PELIGROSECUNDARIO': 'peligro_secundario',
#             'GRUPOEMBALAJEENVASE': 'grupo_embalaje_envase',
#             'NOMBREYDESCRIPCION': 'nombre_descripcion',
#             'ALERTA': 'alerta'
#         }
        
#         df_migrate = df_migrate.rename(columns=column_mapping)
        
#         # Convertir fecha_ingreso a formato datetime
#         df_migrate['fecha_ingreso'] = pd.to_datetime(df_migrate['fecha_ingreso'], errors='coerce')
        
#         # Migrar datos usando pandas to_sql
#         df_migrate.to_sql(
#             name='codigos_mercancia',
#             con=engine,
#             if_exists='append',  # Agregar a tabla existente
#             index=False,          # No incluir índice
#             method='multi'        # Método más eficiente para grandes volúmenes
#         )
        
#         print(f"✅ {len(df_migrate)} registros migrados exitosamente a PostgreSQL!")
        
#         # Verificar datos migrados
#         result = connection.execute("SELECT COUNT(*) FROM codigos_mercancia")
#         total_records = result.scalar()
#         print(f"📊 Total de registros en la base de datos: {total_records}")
        
#         # Mostrar algunos registros de la base de datos
#         print("\n📋 MUESTRA DE DATOS EN POSTGRESQL:")
#         sample_data = connection.execute("SELECT * FROM codigos_mercancia LIMIT 3")
#         for row in sample_data:
#             print(f"ID: {row[0]}, Código: {row[3]}, Tipo: {row[2]}")
        
#         print("\n🎉 MIGRACIÓN COMPLETADA EXITOSAMENTE!")
#         print("💡 Los datos están ahora disponibles en la tabla 'codigos_mercancia' de PostgreSQL")
        
# except SQLAlchemyError as e:
#     print(f"❌ Error de SQLAlchemy: {e}")
#     print("💡 Verifica que PostgreSQL esté ejecutándose y las credenciales sean correctas")
    
# except Exception as e:
#     print(f"❌ Error inesperado: {e}")
#     print("💡 Verifica la conexión a la base de datos")

# finally:
#     # Cerrar conexión
#     if 'engine' in locals():
#         engine.dispose()
#         print("🔌 Conexión cerrada")





