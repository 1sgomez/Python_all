import os
import re

def parse_tuples(values_part):
    """
    Parse VALUES part into complete tuples, handling nested parentheses and quoted strings (e.g., geometry).
    Uses a stack-like approach to find matching top-level ( ... ).
    """
    tuples = []
    i = 0
    length = len(values_part)
    in_quote = False
    quote_char = None
    
    while i < length:
        if values_part[i] == '(' and not in_quote:
            start = i
            paren_count = 1
            i += 1
            while i < length and paren_count > 0:
                char = values_part[i]
                if in_quote:
                    if char == quote_char and (i == 0 or values_part[i-1] != '\\'):
                        in_quote = False
                        quote_char = None
                else:
                    if char == '(':
                        paren_count += 1
                    elif char == ')':
                        paren_count -= 1
                    elif char in ("'", '"'):
                        in_quote = True
                        quote_char = char
                i += 1
            
            if paren_count == 0:
                tuple_str = values_part[start:i].strip()
                tuples.append(tuple_str)
                # Skip comma and whitespace after tuple
                while i < length and values_part[i] in ', \n\t\r':
                    i += 1
            else:
                # Unbalanced parentheses, treat as one large tuple or error
                remaining = values_part[start:].strip()
                if remaining:
                    tuples.append(remaining)
                break
        else:
            i += 1
    
    return tuples

def generate_insert_py_files(input_file, output_dir='system/system/db/data/insert', chunk_size_mb=20, max_tuples_per_chunk=2000):
    """
    Generate multiple .py insert files from a large SQL INSERT file.
    Parses the INSERT header, splits VALUES tuples into chunks based on size (target 20MB), and creates full INSERT statements for each.
    """
    base_name = 'geographic_location'
    
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    with open(input_file, 'r', encoding='utf-8') as f:
        full_sql = f.read().strip()
    
    # Parse specific INSERT header for geographic_location
    header_match = re.search(r'(INSERT\s+INTO\s+system\.geographic_location\s*\([^)]+\))\s*VALUES\s*(.*);', full_sql, re.IGNORECASE | re.DOTALL)
    if not header_match:
        raise ValueError("Could not parse INSERT header for geographic_location from SQL.")
    
    header = header_match.group(1).strip() + ' VALUES '
    values_part = header_match.group(2).strip()
    
    # Extract tuples with improved balanced parsing
    tuples = parse_tuples(values_part)
    
    if not tuples:
        raise ValueError("No VALUES tuples found in SQL")
    
    print(f"Found {len(tuples)} tuples to split into chunks.")
    
    chunk_num = 16
    current_chunk_tuples = []
    current_values_size = 0  # Size of the VALUES part only
    header_size = len(header.encode('utf-8'))
    tail_size = len(');'.encode('utf-8'))
    target_size = chunk_size_mb * 1024 * 1024 - header_size - tail_size  # Available for VALUES
    
    for tuple_str in tuples:
        # Clean tuple
        tuple_clean = tuple_str.strip()
        comma_size = len(', '.encode('utf-8')) if current_chunk_tuples else 0
        tuple_size = len(tuple_clean.encode('utf-8'))
        next_add_size = comma_size + tuple_size
        
        if (current_values_size + next_add_size > target_size or len(current_chunk_tuples) >= max_tuples_per_chunk) and current_chunk_tuples:
            # Generate full INSERT for current chunk
            chunk_values = ', '.join(current_chunk_tuples)
            chunk_sql = f"{header}{chunk_values};"
            
            py_filename = f'{base_name}_{chunk_num}.py'
            py_path = os.path.join(output_dir, py_filename)
            
            statement_count = len(current_chunk_tuples)
            chunk_size_mb_actual = len(chunk_sql.encode('utf-8')) / 1024 / 1024
            
            with open(py_path, 'w', encoding='utf-8') as py_file:
                py_file.write(f'from backend.db.objects.insert.insert import InsertPostgreSQL\n\n')
                py_file.write(f'insert__system__{base_name}_{chunk_num} = InsertPostgreSQL(\n')
                py_file.write(f'    sql="""\n')
                py_file.write(chunk_sql)
                py_file.write(f'\n    """,\n')
                py_file.write('    dependencies=[],\n')
                py_file.write('    do_nothing=False\n')
                py_file.write(')\n')
            
            print(f'Created {py_path} ({chunk_size_mb_actual:.1f} MB, {statement_count} tuples)')
            
            chunk_num += 1
            current_chunk_tuples = [tuple_clean]
            current_values_size = tuple_size
        else:
            current_chunk_tuples.append(tuple_clean)
            current_values_size += next_add_size
    
    # Final chunk
    if current_chunk_tuples:
        chunk_values = ', '.join(current_chunk_tuples)
        chunk_sql = f"{header}{chunk_values};"
        
        py_filename = f'{base_name}_{chunk_num}.py'
        py_path = os.path.join(output_dir, py_filename)
        
        statement_count = len(current_chunk_tuples)
        chunk_size_mb_actual = len(chunk_sql.encode('utf-8')) / 1024 / 1024
        
        with open(py_path, 'w', encoding='utf-8') as py_file:
            py_file.write(f'from backend.db.objects.insert.insert import InsertPostgreSQL\n\n')
            py_file.write(f'insert__system__{base_name}_{chunk_num} = InsertPostgreSQL(\n')
            py_file.write(f'    sql="""\n')
            py_file.write(chunk_sql)
            py_file.write(f'\n    """,\n')
            py_file.write('    dependencies=[],\n')
            py_file.write('    do_nothing=False\n')
            py_file.write(')\n')
        
        print(f'Created {py_path} ({chunk_size_mb_actual:.1f} MB, {statement_count} tuples)')

# Usage
if __name__ == '__main__':
    generate_insert_py_files('geographic_veredas.sql', chunk_size_mb=20, max_tuples_per_chunk=10000)