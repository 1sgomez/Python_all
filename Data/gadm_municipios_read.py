import json

with open('municipios_colombia.json', 'r') as f:
    data = json.load(f)
    print(data[0])

