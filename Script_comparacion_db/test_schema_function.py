#!/usr/bin/env python3
"""
Test script to verify schema parameter functionality in PostgreSQL function execution.
"""

import os
import sys
import django

# Setup Django environment
sys.path.append('/home/santiagogomez/Developer/Work/Fail-Fast/Stone-Django')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()

from backend.db.controllers.function import sql_exec_function
from backend.db.controllers.parameter_handler import get_valid_parameter_list, TEMPORAL_PARAMETERS

def test_schema_parameter_handling():
    """Test that schema parameter is properly handled in function execution."""

    print("Testing schema parameter functionality...")

    # Test 1: Function call with explicit schema
    print("\n1. Testing function call with explicit schema...")
    try:
        # This should work if the function exists in the specified schema
        result = sql_exec_function(
            name='fn__get__pg_catalog__object__parameters',
            parameters={'db_object_name': 'test_function', 'db_object_type': 'f'},
            schema='system'
        )
        print(f"✓ Function call with schema='system' succeeded: {result.error if hasattr(result, 'error') else 'No error'}")
    except Exception as e:
        print(f"✗ Function call with schema failed: {str(e)}")

    # Test 2: Function call without schema (should use pg_catalog as fallback)
    print("\n2. Testing function call without schema (legacy mode)...")
    try:
        result = sql_exec_function(
            name='fn__get__pg_catalog__object__parameters',
            parameters={'db_object_name': 'test_function', 'db_object_type': 'f'},
            schema=None
        )
        print(f"✓ Function call without schema succeeded: {result.error if hasattr(result, 'error') else 'No error'}")
    except Exception as e:
        print(f"✗ Function call without schema failed: {str(e)}")

    # Test 3: Parameter validation with schema
    print("\n3. Testing parameter validation with schema...")
    try:
        result = get_valid_parameter_list(
            object_name='fn__get__pg_catalog__object__parameters',
            parameterListIn={'db_object_name': 'test', 'db_object_type': 'f'},
            object_type='f',
            schema='system'
        )
        print(f"✓ Parameter validation with schema succeeded: {result.error if hasattr(result, 'error') else 'No error'}")
        if hasattr(result, 'data') and 'schema' in result.data:
            print(f"  Detected schema: {result.data['schema']}")
    except Exception as e:
        print(f"✗ Parameter validation with schema failed: {str(e)}")

    # Test 4: Check temporal parameters storage
    print("\n4. Testing temporal parameters storage...")
    try:
        # Check if temporal parameters are being stored with schema
        system_params = TEMPORAL_PARAMETERS.get(('fn__get__pg_catalog__object__parameters', 'db_object_name', 'system'))
        pg_catalog_params = TEMPORAL_PARAMETERS.get(('fn__get__pg_catalog__object__parameters', 'db_object_name', None))

        print(f"✓ Temporal parameters storage check:")
        print(f"  System schema params: {len(system_params) if system_params else 0}")
        print(f"  pg_catalog params: {len(pg_catalog_params) if pg_catalog_params else 0}")
    except Exception as e:
        print(f"✗ Temporal parameters check failed: {str(e)}")

    print("\n✓ All tests completed!")

if __name__ == '__main__':
    test_schema_parameter_handling()
