let editor;
let monaco;

// Initialize Monaco Editor
require.config({ paths: { 'vs': 'https://cdn.jsdelivr.net/npm/monaco-editor@0.43.0/min/vs' }});
require(['vs/editor/editor.main'], function() {
    monaco = window.monaco;
    editor = monaco.editor.create(document.getElementById('editor-container'), {
        value: 'SELECT * FROM sqlite_master;',
        language: 'sql',
        theme: 'vs-dark',
        automaticLayout: true,
        fontSize: 14,
        minimap: { enabled: false },
        padding: { top: 20, bottom: 20 },
        scrollBeyondLastLine: false,
        lineNumbers: 'on',
        renderLineHighlight: 'all',
        scrollbar: {
            vertical: 'visible',
            horizontal: 'visible',
            useShadows: false,
            verticalHasArrows: false,
            horizontalHasArrows: false,
            verticalScrollbarSize: 10,
            horizontalScrollbarSize: 10
        }
    });

    // Handle Ctrl+Enter to execute query
    editor.addCommand(monaco.KeyMod.Ctrl | monaco.KeyCode.Enter, function() {
        executeQuery();
    });
});

// Initialize Lucide Icons
lucide.createIcons();

// Elements
const statusMessage = document.getElementById('status-message');
const tablesList = document.getElementById('tables-list');
const exportExcelBtn = document.getElementById('export-excel');
const resultsContainer = document.getElementById('results-container');
const resultCount = document.getElementById('result-count');
const loadingOverlay = document.getElementById('loading-overlay');

// Show/Hide Loading
function toggleLoading(show) {
    loadingOverlay.classList.toggle('hidden', !show);
}

// Update Status
function updateStatus(message, isError = false) {
    statusMessage.innerText = message;
    statusMessage.className = `text-sm ${isError ? 'text-red-400' : 'text-slate-400'}`;
    setTimeout(() => {
        statusMessage.innerText = 'Pronto';
        statusMessage.className = 'text-sm text-slate-400';
    }, 5000);
}

// Handle File Upload
async function handleFileUpload(event) {
    const file = event.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    toggleLoading(true);
    try {
        const response = await axios.post('/upload', formData);
        updateStatus(response.data.message);
        
        // Se houver tabelas detectadas no retorno, podemos mostrar um log ou apenas recarregar
        if (response.data.tables_detected && response.data.tables_detected.length > 0) {
            console.log('Tabelas detectadas no arquivo:', response.data.tables_detected);
            // Podemos usar isso para uma confirmação ou log visual no futuro
        }

        loadTables();
        clearResults();
    } catch (error) {
        console.error('Erro no upload:', error);
        let errorMessage = 'Erro ao processar o backup';
        if (error.response) {
            errorMessage = error.response.data?.error || `Erro do servidor (${error.response.status})`;
        } else if (error.request) {
            errorMessage = 'Sem resposta do servidor. Verifique se o app está rodando.';
        } else {
            errorMessage = error.message;
        }
        updateStatus(errorMessage, true);
        alert(errorMessage); // Adicionar alerta para garantir visibilidade
    } finally {
        toggleLoading(false);
        event.target.value = ''; // Reset input
    }
}

// Load Tables
async function loadTables() {
    try {
        const response = await axios.get('/tables');
        const tables = response.data.tables;
        
        if (tables.length === 0) {
            tablesList.innerHTML = '<li class="text-sm text-slate-500 italic p-2">Nenhuma tabela carregada</li>';
            return;
        }

        tablesList.innerHTML = tables.map(table => `
            <li>
                <button onclick="selectTable('${table}')" class="w-full text-left text-sm p-2 rounded hover:bg-slate-700 transition-colors flex items-center gap-2 group">
                    <i data-lucide="table-2" class="w-3 h-3 text-slate-500 group-hover:text-blue-400"></i>
                    ${table}
                </button>
            </li>
        `).join('');
        
        lucide.createIcons();
    } catch (error) {
        console.error('Erro ao carregar tabelas:', error);
    }
}

// Select Table
function selectTable(tableName) {
    const query = `SELECT * FROM ${tableName} LIMIT 100;`;
    editor.setValue(query);
    executeQuery();
}

// Execute Query
async function executeQuery() {
    const query = editor.getValue();
    if (!query.trim()) return;

    toggleLoading(true);
    try {
        const response = await axios.post('/query', { query });
        renderResults(response.data);
        exportExcelBtn.style.display = 'flex';
        updateStatus('Query executada com sucesso');
        loadTables(); // Reload tables just in case a table was created/dropped
    } catch (error) {
        console.error('Erro na query:', error);
        renderError(error.response?.data?.error || 'Erro ao executar a query');
        updateStatus('Falha na execução', true);
    } finally {
        toggleLoading(false);
    }
}

// Render Results
function renderResults(result) {
    if (result.message) {
        resultsContainer.innerHTML = `
            <div class="p-8 text-emerald-400 font-mono text-sm">
                <i data-lucide="check-circle" class="w-5 h-5 inline-block mr-2 align-text-bottom"></i>
                ${result.message}
            </div>
        `;
        resultCount.innerText = '0 registros';
        lucide.createIcons();
        return;
    }

    const { columns, data } = result;
    if (columns.length === 0) {
        resultsContainer.innerHTML = `
            <div class="h-full flex flex-col items-center justify-center text-slate-500 p-8 text-center">
                <i data-lucide="alert-circle" class="w-12 h-12 mb-4 opacity-20"></i>
                <p>Nenhum dado retornado para esta consulta.</p>
            </div>
        `;
        resultCount.innerText = '0 registros';
        lucide.createIcons();
        return;
    }

    resultCount.innerText = `${data.length} registros`;

    const tableHtml = `
        <table class="results-table">
            <thead>
                <tr>
                    ${columns.map(col => `<th>${col}</th>`).join('')}
                </tr>
            </thead>
            <tbody>
                ${data.map(row => `
                    <tr>
                        ${columns.map(col => `<td>${row[col] === null ? '<span class="text-slate-600 italic">null</span>' : row[col]}</td>`).join('')}
                    </tr>
                `).join('')}
            </tbody>
        </table>
    `;
    resultsContainer.innerHTML = tableHtml;
}

// Render Error
function renderError(errorMsg) {
    resultsContainer.innerHTML = `
        <div class="p-8 text-red-400 font-mono text-sm whitespace-pre-wrap">
            <i data-lucide="x-circle" class="w-5 h-5 inline-block mr-2 align-text-bottom"></i>
            ${errorMsg}
        </div>
    `;
    resultCount.innerText = '0 registros';
    lucide.createIcons();
}

// Clear Results
function clearResults() {
    resultsContainer.innerHTML = `
        <div class="h-full flex flex-col items-center justify-center text-slate-500 p-8 text-center">
            <i data-lucide="terminal" class="w-12 h-12 mb-4 opacity-20"></i>
            <p class="max-w-md">Importe um arquivo .sql ou execute uma query para visualizar os dados aqui.</p>
        </div>
    `;
    resultCount.innerText = '0 registros';
    exportExcelBtn.style.display = 'none';
    lucide.createIcons();
}

async function exportToExcel() {
    const query = editor.getValue();
    if (!query) return;

    try {
        toggleLoading(true);
        updateStatus('Preparando exportação Excel...');

        const response = await axios.post('/export/excel', { 
            query,
            table_name: 'resultado_sql' 
        }, { responseType: 'blob' });

        const url = window.URL.createObjectURL(new Blob([response.data]));
        const link = document.createElement('a');
        link.href = url;
        link.setAttribute('download', 'resultado_sql.xlsx');
        document.body.appendChild(link);
        link.click();
        link.remove();

        updateStatus('Exportação concluída com sucesso');
    } catch (error) {
        console.error('Erro ao exportar:', error);
        updateStatus('Erro ao exportar para Excel', true);
    } finally {
        toggleLoading(false);
    }
}

// Event Listeners
exportExcelBtn.addEventListener('click', exportToExcel);

// Clear Editor
function clearEditor() {
    editor.setValue('');
    clearResults();
}

// Export Database
async function exportDatabase() {
    try {
        window.location.href = '/export';
        updateStatus('Backup exportado com sucesso');
    } catch (error) {
        console.error('Erro ao exportar:', error);
        updateStatus('Erro ao exportar backup', true);
    }
}

// Initial Load
loadTables();
