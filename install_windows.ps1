# Instalação Automatizada SQL Master para Windows

# 1. Verificar Python
if (!(Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python não encontrado no PATH." -ForegroundColor Red
    Write-Host "Por favor, instale o Python 3.11+ e marque a opção 'Add Python to PATH' durante a instalação." -ForegroundColor Yellow
    Write-Host "Você pode baixar em: https://www.python.org/downloads/" -ForegroundColor Cyan
    pause
    exit
}

Write-Host "Iniciando instalação automatizada do SQL Master..." -ForegroundColor Cyan

# 2. Criar ambiente virtual (Opcional, mas recomendado)
if (!(Test-Path ".venv")) {
    Write-Host "Criando ambiente virtual..."
    python -m venv .venv
}

# 3. Ativar e instalar dependências
Write-Host "Instalando dependências..."
& .\.venv\Scripts\pip install --upgrade pip
& .\.venv\Scripts\pip install -r requirements.txt
& .\.venv\Scripts\pip install pyinstaller

# 4. Gerar Executável
Write-Host "Gerando executável (isso pode levar alguns minutos)..."
& .\.venv\Scripts\pyinstaller --noconfirm --onefile --windowed `
    --add-data "templates;templates" `
    --add-data "static;static" `
    --name "SQLMaster" `
    app.py

if ($LASTEXITCODE -eq 0) {
    Write-Host "`nSucesso! O executável foi criado na pasta 'dist/SQLMaster.exe'" -ForegroundColor Green
    Write-Host "Você pode mover este arquivo para qualquer lugar e executá-lo." -ForegroundColor Yellow
} else {
    Write-Host "`nErro ao gerar o executável." -ForegroundColor Red
}

Write-Host "`nInstalação concluída." -ForegroundColor Cyan
pause
