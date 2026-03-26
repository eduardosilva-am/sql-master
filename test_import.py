import os
import sqlite3
import re

DB_FILE = 'test_database.sqlite'
SQL_FILE = 'backup.sql'

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def test_import():
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    
    conn = get_db_connection()
    cursor = conn.cursor()
    
    errors = []
    tables_created = 0
    rows_inserted = 0

    print(f"Lendo {SQL_FILE}...")
    
    with open(SQL_FILE, 'r', encoding='latin1', errors='ignore') as f:
        current_statement = []
        in_function_block = False
        copy_table_name = None
        
        for line_num, line in enumerate(f, 1):
            line_stripped = line.strip()
            
            # Detectar início de bloco COPY
            if line_stripped.upper().startswith('COPY ') and 'FROM STDIN' in line_stripped.upper():
                match = re.search(r'COPY\s+(?:\w+\.)?(\w+)', line_stripped, re.IGNORECASE)
                if match:
                    copy_table_name = match.group(1)
                    # print(f"COPY {copy_table_name}...")
                continue
            
            # Processar dados do COPY
            if copy_table_name:
                if line_stripped == '\\.':
                    copy_table_name = None
                    continue
                
                values = line_stripped.split('\t')
                processed_values = []
                for val in values:
                    if val == '\\N':
                        processed_values.append('NULL')
                    else:
                        val_escaped = val.replace("'", "''")
                        processed_values.append(f"'{val_escaped}'")
                
                statement = f"INSERT INTO {copy_table_name} VALUES ({', '.join(processed_values)});"
                try:
                    cursor.execute(statement)
                    rows_inserted += 1
                except Exception as e:
                    if len(errors) < 10:
                        errors.append(f"Linha {line_num} (COPY {copy_table_name}): {e}")
                continue

            if not line_stripped or line_stripped.startswith('--') or line_stripped.startswith('/*') or line_stripped.startswith('#'):
                continue
            
            if '$$' in line_stripped:
                in_function_block = not in_function_block
                continue
            
            if in_function_block:
                continue

            if any(line_stripped.upper().startswith(cmd) for cmd in ['SET ', 'SELECT PG_CATALOG', 'ALTER ', 'CREATE SCHEMA', 'CREATE FUNCTION', 'CREATE TRIGGER', 'DROP FUNCTION', 'COMMENT ON']):
                continue

            current_statement.append(line)
            
            if line_stripped.endswith(';'):
                statement = "".join(current_statement)
                
                # Limpezas
                statement = re.sub(r'(?i)(CREATE\s+TABLE\s+|INSERT\s+INTO\s+|UPDATE\s+|FROM\s+|JOIN\s+|ALTER\s+TABLE\s+|DROP\s+TABLE\s+|TRUNCATE\s+TABLE\s+)\w+\.(\w+)', r'\1\2', statement)
                statement = re.sub(r'(\s+|"|`)\w+\.(\w+)(\s+|"|`|\()', r'\1\2\3', statement)
                
                # Remover DEFAULT nextval(...)
                statement = re.sub(r'(?i)DEFAULT\s+nextval\(\'.*?\'::regclass\)', '', statement)
                
                # Remover NOT NULL de campos que agora não têm default
                # (Simples demais, mas ajuda no teste)

                statement = re.sub(r'(?i)ENGINE\s*=\s*\w+;?', ';', statement)
                statement = re.sub(r'(?i)AUTO_INCREMENT\s*=\s*\d+', '', statement)
                statement = re.sub(r'(?i)CHARACTER\s+SET\s+\w+', '', statement)
                statement = re.sub(r'(?i)COLLATE\s+\w+', '', statement)
                statement = re.sub(r'(?i)UNIQUE\s+KEY\s+`?\w+`?\s*\((.*?)\)', r'UNIQUE (\1)', statement)
                statement = re.sub(r'(?i)KEY\s+`?\w+`?\s*\(.*?\)', '', statement)
                statement = re.sub(r'(?i)CONSTRAINT\s+`?\w+`?\s*', '', statement)
                
                statement = re.sub(r'(?i)SERIAL\s+PRIMARY\s+KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT', statement)
                statement = re.sub(r'(?i)BIGSERIAL\s+PRIMARY\s+KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT', statement)
                statement = re.sub(r'(?i)TIMESTAMP\s+(?:WITHOUT|WITH)\s+TIME\s+ZONE', 'DATETIME', statement)
                statement = re.sub(r'(?i)NUMERIC\(\d+,\d+\)', 'REAL', statement)
                statement = re.sub(r'(?i)CHARACTER\s+VARYING\(\d+\)', 'TEXT', statement)
                statement = re.sub(r'(?i)CHARACTER\(\d+\)', 'TEXT', statement)
                statement = re.sub(r'(?i)BYTEA', 'BLOB', statement)
                
                statement = statement.replace('`', '"')
                
                if statement.strip():
                    try:
                        cursor.execute(statement)
                        if "CREATE TABLE" in statement.upper():
                            tables_created += 1
                    except Exception as e:
                        if not ("no such table" in str(e).lower()):
                            if len(errors) < 20:
                                errors.append(f"Linha {line_num} (SQL): {e}\nSQL: {statement[:100]}...")
                current_statement = []

    conn.commit()
    
    print("\n--- Resultado do Teste ---")
    print(f"Tabelas criadas: {tables_created}")
    print(f"Linhas inseridas: {rows_inserted}")
    print(f"Total de erros capturados: {len(errors)}")
    if errors:
        print("\nPrimeiros erros:")
        for err in errors:
            print(f"- {err}")
    
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [row[0] for row in cursor.fetchall()]
    print(f"\nTabelas encontradas no banco: {', '.join(tables)}")
    
    conn.close()

if __name__ == "__main__":
    test_import()
