import os
import sys
import sqlite3
import re
import pandas as pd
from flask import Flask, render_template, request, jsonify, send_file
from flask_cors import CORS
import tempfile

# Adjust path for PyInstaller
if getattr(sys, 'frozen', False):
    template_folder = os.path.join(sys._MEIPASS, 'templates')
    static_folder = os.path.join(sys._MEIPASS, 'static')
    app = Flask(__name__, template_folder=template_folder, static_folder=static_folder)
else:
    app = Flask(__name__)

CORS(app)

# Use a persistent local SQLite database file
if getattr(sys, 'frozen', False):
    # If running as an executable, use the folder where the exe is
    BASE_DIR = os.path.dirname(sys.executable)
else:
    # If running as a script, use the script's folder
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_FILE = os.path.join(BASE_DIR, 'database.sqlite')

def get_db_connection():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_sql():
    if 'file' not in request.files:
        return jsonify({'error': 'Nenhum arquivo enviado'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'Arquivo sem nome'}), 400

    if not file.filename.endswith('.sql'):
        return jsonify({'error': 'Apenas arquivos .sql são permitidos'}), 400

    try:
        # Save file temporarily to handle large files efficiently
        temp_sql_path = os.path.join(tempfile.gettempdir(), 'uploaded_backup.sql')
        file.save(temp_sql_path)
        
        # Primeiro, detectar tabelas no arquivo sem importar (usando Regex mais robusta)
        # Suporta: CREATE TABLE "tabela", CREATE TABLE tabela, CREATE TABLE schema.tabela
        detected_tables = []
        with open(temp_sql_path, 'r', encoding='latin1', errors='ignore') as f:
            for line in f:
                line_upper = line.upper()
                # Detectar CREATE TABLE
                if 'CREATE TABLE' in line_upper:
                    # Regex para pegar o nome da tabela, ignorando schema e tratando aspas
                    match = re.search(r'CREATE\s+TABLE\s+(?:"?\w+"?\.)?"?(\w+)"?', line, re.IGNORECASE)
                    if match:
                        table_name = match.group(1)
                        if table_name not in detected_tables:
                            detected_tables.append(table_name)
                # Detectar COPY
                elif line_upper.startswith('COPY ') and 'FROM STDIN' in line_upper:
                    match = re.search(r'COPY\s+(?:"?\w+"?\.)?"?(\w+)"?', line, re.IGNORECASE)
                    if match:
                        table_name = match.group(1)
                        if table_name not in detected_tables:
                            detected_tables.append(table_name)
        
        print(f"Total de tabelas detectadas no arquivo: {len(detected_tables)}")
        for t in detected_tables:
            print(f" - {t}")

        # Reset database
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)
        
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Otimização para arquivos gigantes: processamento em stream e buffer
        with open(temp_sql_path, 'r', encoding='latin1', errors='ignore', buffering=1024*1024) as f:
            current_statement = []
            in_function_block = False
            copy_table_name = None
            copy_columns = None
            rows_in_copy = 0
            for line in f:
                line_stripped = line.strip()
                
                # Detectar início de bloco COPY (ex: COPY soft.tabela (col1, col2) FROM stdin;)
                if line_stripped.upper().startswith('COPY ') and 'FROM STDIN' in line_stripped.upper():
                    # Extrair nome da tabela e colunas
                    match = re.search(r'COPY\s+(?:\w+\.)?(\w+)\s*(?:\((.*?)\))?\s*FROM\s+stdin', line_stripped, re.IGNORECASE)
                    if match:
                        copy_table_name = match.group(1)
                        copy_columns = match.group(2)
                        rows_in_copy = 0
                        print(f"Iniciando processamento COPY para tabela: {copy_table_name}...")
                    continue
                
                # Processar dados do COPY
                if copy_table_name:
                    if line_stripped == '\\.': # Fim do bloco COPY
                        conn.commit()
                        print(f"Fim do COPY para {copy_table_name}. {rows_in_copy} linhas inseridas.")
                        copy_table_name = None
                        copy_columns = None
                        continue
                    
                    # Converter linha de dados (tab-separated) para INSERT
                    values = line_stripped.split('\t')
                    # Tratar NULLs do Postgres (\N), booleanos (t/f) e escapar aspas
                    processed_values = []
                    for val in values:
                        if val == '\\N':
                            processed_values.append('NULL')
                        elif val == 't':
                            processed_values.append('1')
                        elif val == 'f':
                            processed_values.append('0')
                        else:
                            # Escapar aspas simples para o SQLite
                            val_escaped = val.replace("'", "''")
                            processed_values.append(f"'{val_escaped}'")
                    
                    cols_part = f"({copy_columns})" if copy_columns else ""
                    statement = f"INSERT INTO {copy_table_name} {cols_part} VALUES ({', '.join(processed_values)});"
                    try:
                        cursor.execute(statement)
                        rows_in_copy += 1
                        # Commit every 500 rows to avoid huge transactions and memory issues
                        if rows_in_copy % 500 == 0:
                            conn.commit()
                    except Exception as e:
                        if "no such table" in str(e).lower():
                            print(f"Erro COPY: Tabela '{copy_table_name}' não existe.")
                            copy_table_name = None # Stop processing this COPY
                        elif "has no column named" in str(e).lower():
                            # Provavelmente erro de schema ou colunas não mapeadas
                            pass
                        else:
                            # Log apenas os primeiros erros de cada tabela
                            print(f"Erro INSERT em {copy_table_name}: {e}")
                    continue

                # Ignorar comentários e linhas vazias
                if not line_stripped or line_stripped.startswith('--') or line_stripped.startswith('/*') or line_stripped.startswith('#'):
                    continue
                
                # Detectar início e fim de blocos de função PostgreSQL (PL/pgSQL)
                if '$$' in line_stripped:
                    if not in_function_block:
                        in_function_block = True
                    else:
                        in_function_block = False
                    continue
                
                if in_function_block:
                    continue

                # Ignorar comandos específicos do Postgres que não funcionam no SQLite
                if any(line_stripped.upper().startswith(cmd) for cmd in ['SET ', 'SELECT PG_CATALOG', 'ALTER ', 'CREATE SCHEMA', 'CREATE FUNCTION', 'CREATE TRIGGER', 'DROP FUNCTION', 'COMMENT ON', 'CREATE SEQUENCE']):
                    continue

                current_statement.append(line)
                
                # Executa quando encontra o fim de um comando SQL (ponto e vírgula no fim da linha)
                if line_stripped.endswith(';'):
                    statement = "".join(current_statement)
                    
                    # 1. Remover schemas (ex: soft.tabela -> tabela)
                    statement = re.sub(r'(?i)(CREATE\s+TABLE\s+|INSERT\s+INTO\s+|UPDATE\s+|FROM\s+|JOIN\s+|ALTER\s+TABLE\s+|DROP\s+TABLE\s+|TRUNCATE\s+TABLE\s+)\w+\.(\w+)', r'\1\2', statement)
                    # Caso genérico para schemas em nomes de tabelas/objetos
                    statement = re.sub(r'(\s+|"|`)\w+\.(\w+)(\s+|"|`|\()', r'\1\2\3', statement)

                    # 2. Substituições de sintaxe MySQL/Postgres para SQLite
                    statement = re.sub(r'(?i)DEFAULT\s+nextval\(\'.*?\'::regclass\)', '', statement)
                    # Remover NOT NULL de colunas que tiveram o DEFAULT removido para evitar erros de insert
                    if "INTEGER" in statement.upper() or "SERIAL" in statement.upper():
                        statement = re.sub(r'(?i)NOT\s+NULL', '', statement)
                    
                    statement = re.sub(r'(?i)ENGINE\s*=\s*\w+;?', ';', statement)
                    statement = re.sub(r'(?i)AUTO_INCREMENT\s*=\s*\d+', '', statement)
                    statement = re.sub(r'(?i)CHARACTER\s+SET\s+\w+', '', statement)
                    statement = re.sub(r'(?i)COLLATE\s+\w+', '', statement)
                    statement = re.sub(r'(?i)UNIQUE\s+KEY\s+`?\w+`?\s*\((.*?)\)', r'UNIQUE (\1)', statement)
                    statement = re.sub(r'(?i)KEY\s+`?\w+`?\s*\(.*?\)', '', statement)
                    statement = re.sub(r'(?i)CONSTRAINT\s+`?\w+`?\s*', '', statement)
                    
                    # 3. Tipos de dados específicos do Postgres
                    statement = re.sub(r'(?i)SERIAL\s+PRIMARY\s+KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT', statement)
                    statement = re.sub(r'(?i)BIGSERIAL\s+PRIMARY\s+KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT', statement)
                    statement = re.sub(r'(?i)TIMESTAMP\s+(?:WITHOUT|WITH)\s+TIME\s+ZONE', 'DATETIME', statement)
                    statement = re.sub(r'(?i)NUMERIC\(\d+,\d+\)', 'REAL', statement)
                    statement = re.sub(r'(?i)CHARACTER\s+VARYING\(\d+\)', 'TEXT', statement)
                    statement = re.sub(r'(?i)CHARACTER\(\d+\)', 'TEXT', statement)
                    statement = re.sub(r'(?i)BOOLEAN', 'INTEGER', statement)
                    statement = re.sub(r'(?i)BYTEA', 'BLOB', statement)
                    
                    # Remover aspas de backtick (`)
                    statement = statement.replace('`', '"')
                    
                    if statement.strip():
                        try:
                            cursor.execute(statement)
                            if "CREATE TABLE" in statement.upper():
                                # Commit after each table to ensure it's saved
                                conn.commit()
                                print(f"Tabela criada com sucesso: {statement[:50].split('(')[0].strip()}")
                        except Exception as e:
                            # Log error se não for erro de tabela inexistente no DROP
                            if not ("no such table" in str(e).lower()):
                                print(f"Erro em statement SQL: {e}\nSQL: {statement[:200]}...")
                    current_statement = []
            
            # Executa o que restou no buffer
            if current_statement:
                statement = "".join(current_statement)
                if statement.strip():
                    try:
                        cursor.execute(statement)
                    except Exception as e:
                        print(f"Erro no buffer final: {e}")
        
        conn.commit()
        conn.close()
        
        # Limpeza do arquivo temporário
        if os.path.exists(temp_sql_path):
            os.remove(temp_sql_path)
            
        return jsonify({
            'message': 'Backup de grande porte restaurado com sucesso!',
            'tables_detected': detected_tables
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/query', methods=['POST'])
def run_query():
    data = request.get_json()
    query = data.get('query')
    
    if not query:
        return jsonify({'error': 'Query vazia'}), 400

    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(query)
        
        if query.strip().lower().startswith(('select', 'pragma', 'show', 'explain')):
            rows = cursor.fetchall()
            columns = [description[0] for description in cursor.description] if cursor.description else []
            result = [dict(row) for row in rows]
            conn.close()
            return jsonify({'columns': columns, 'data': result})
        else:
            conn.commit()
            changes = conn.total_changes
            conn.close()
            return jsonify({'message': f'Executado com sucesso. {changes} linhas afetadas.'})
            
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/tables', methods=['GET'])
def get_tables():
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
        tables = [row['name'] for row in cursor.fetchall()]
        conn.close()
        return jsonify({'tables': tables})
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/export', methods=['GET'])
def export_sql():
    try:
        conn = get_db_connection()
        # Use sqlite3 dump logic
        output = ""
        for line in conn.iterdump():
            output += line + "\n"
        conn.close()
        
        # Save to a temporary file
        export_path = os.path.join(tempfile.gettempdir(), 'exported_backup.sql')
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write(output)
            
        return send_file(export_path, as_attachment=True, download_name='backup_modificado.sql')
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/export/excel', methods=['POST'])
def export_excel():
    data = request.get_json()
    query = data.get('query')
    table_name = data.get('table_name', 'resultado')
    
    if not query:
        return jsonify({'error': 'Nenhuma consulta fornecida'}), 400
        
    try:
        conn = get_db_connection()
        # Ler os dados diretamente para um DataFrame do pandas
        df = pd.read_sql_query(query, conn)
        conn.close()
        
        if df.empty:
            return jsonify({'error': 'Nenhum dado para exportar'}), 404
            
        # Nome do arquivo temporário
        export_path = os.path.join(tempfile.gettempdir(), f'export_{table_name}.xlsx')
        
        # Salvar para Excel usando openpyxl (engine padrão para .xlsx)
        df.to_excel(export_path, index=False, engine='openpyxl')
        
        return send_file(export_path, as_attachment=True, download_name=f'{table_name}.xlsx')
    except Exception as e:
        return jsonify({'error': str(e)}), 500

if __name__ == '__main__':
    # host='0.0.0.0' permite acesso externo pela rede
    # port=5001 é a porta padrão que será aberta
    print("\n" + "="*50)
    print("SQL Master Iniciado com Sucesso!")
    print(f"Acesse localmente em: http://localhost:5001")
    print(f"Acesse na rede local usando o IP do servidor na porta 5001")
    print("="*50 + "\n")
    
    # Desabilita debug se for executável (frozen) para evitar problemas de rede
    debug_mode = not getattr(sys, 'frozen', False)
    app.run(debug=debug_mode, host='0.0.0.0', port=5001)
