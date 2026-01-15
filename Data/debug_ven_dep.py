import json

with open('ven_dep.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

found = False
for feature in data:
    props = feature.get('properties', {})
    if props.get('NAME_1') == 'Amazonas':
        print("Found Amazonas")
        geom = feature.get('geometry', {})
        gtype = geom.get('type', 'None')
        print("Geometry type:", gtype)
        coords = geom.get('coordinates', [])
        print("Coordinates structure:", type(coords))
        print("Coordinates length:", len(coords))
        if coords:
            print("First polygon/rings length:", len(coords[0]))
            first_item = coords[0]
            print("Type of first item (ring or poly):", type(first_item))
            if isinstance(first_item, list):
                print("First item length:", len(first_item))
                if len(first_item) > 0:
                    second_item = first_item[0]
                    print("Type of second item (point or coord):", type(second_item))
                    print("Sample second item:", second_item)
                    if isinstance(second_item, list):
                        print("Second item length:", len(second_item))
                        if len(second_item) > 0:
                            third_item = second_item[0]
                            print("Type of third item (x or [x,y]):", type(third_item))
                            print("Sample third item:", third_item)
                    else:
                        print("Second item is", type(second_item).__name__, "value:", second_item)
                        # Assume flat: pairs of x,y
                        print("Assuming flat coordinates. Number of coords:", len(first_item))
                        if len(first_item) % 2 == 0:
                            num_points = len(first_item) // 2
                            print("Number of points:", num_points)
                            print("First point:", first_item[0], first_item[1])
                            print("Second point:", first_item[2], first_item[3] if len(first_item) > 3 else "N/A")
                        else:
                            print("Odd number of coordinates, invalid")
                else:
                    print("First item empty")
            else:
                print("First item not list")
        else:
            print("No coordinates")
        found = True
        break

if not found:
    print("No Amazonas found")

# Also check another state to compare
print("\nChecking another feature for comparison...")
for feature in data:
    props = feature.get('properties', {})
    if props.get('NAME_1') == 'Anzoátegui':  # Assuming this exists
        print("\nFound Anzoátegui for comparison")
        geom = feature.get('geometry', {})
        coords = geom.get('coordinates', [])
        print("Anzoátegui coords length:", len(coords))
        if coords and len(coords) > 0:
            first_item = coords[0]
            print("Anzoátegui first item length:", len(first_item))
            if len(first_item) > 0:
                second_item = first_item[0]
                print("Anzoátegui type of second item:", type(second_item))
                print("Anzoátegui sample second item:", second_item)
        break