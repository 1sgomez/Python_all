#Se ha migrado dato level 4 y 5 col, ecu, ven y lvl 6 col solo rural

import geopandas as gpd
import requests
import zipfile
import os
from pathlib import Path

# Download GADM shapefile for Colombia if not exists
url = "https://geodata.ucdavis.edu/gadm/gadm4.1/shp/gadm41_VEN_shp.zip"
shp_path = Path("gadm41_VEN_shp.zip")

if not shp_path.exists():
    print("Downloading GADM shapefile...")
    response = requests.get(url)
    response.raise_for_status()
    with open(shp_path, 'wb') as f:
        f.write(response.content)
    
    # Extract zip
    with zipfile.ZipFile(shp_path, 'r') as zip_ref:
        zip_ref.extractall(".")
    print("Downloaded and extracted.")
else:
    print("Shapefile already exists.")

# Read the level 1 shapefile (dep)
gdf1 = gpd.read_file("gadm41_VEN_1.shp")

# Read the level 2 shapefile (mun)
gdf2 = gpd.read_file("gadm41_VEN_2.shp")

# Ensure CRS is WGS84
if gdf1.crs != "EPSG:4326":
    gdf1 = gdf1.to_crs("EPSG:4326")

if gdf2.crs != "EPSG:4326":
    gdf2 = gdf2.to_crs("EPSG:4326")    

# Convert to list of dicts: each with properties and geometry (coordinates)
data1 = []
for _, row in gdf1.iterrows():
    feature = {
        "properties": row.drop("geometry").to_dict(),
        "geometry": {
            "type": "MultiPolygon",
            "coordinates": row.geometry.__geo_interface__["coordinates"]
        }
    }
    data1.append(feature)

data2 = []
for _, row in gdf2.iterrows():
    feature = {
        "properties": row.drop("geometry").to_dict(),
        "geometry": {
            "type": "MultiPolygon",
            "coordinates": row.geometry.__geo_interface__["coordinates"]
        }
    }
    data2.append(feature)    

# Save to JSON
import json
with open("ven_dep.json", "w", encoding="utf-8") as f:
    json.dump(data1, f, ensure_ascii=False, indent=2)

print(f"Extracted {len(data1)} ven_dep.json")

import json
with open("ven_mun.json", "w", encoding="utf-8") as f:
    json.dump(data2, f, ensure_ascii=False, indent=2)

print(f"Extracted {len(data2)} ven_mun.json")