#!/bin/bash

# Script de Instalação SQL Master para Debian 12 / Linux
# Execução: sudo bash install_linux.sh

echo "------------------------------------------------"
echo "Iniciando Instalação do SQL Master no Linux..."
echo "------------------------------------------------"

# 1. Atualizar repositórios e instalar dependências do sistema
echo "[1/5] Instalando dependências do sistema..."
apt-get update
apt-get install -y python3 python3-pip python3-venv python3-dev build-essential git

# 2. Criar diretório da aplicação se não existir
APP_DIR="/opt/sqlmaster"
if [ ! -d "$APP_DIR" ]; then
    mkdir -p "$APP_DIR"
fi
cp -r . "$APP_DIR"

# Ajustar permissões iniciais para o usuário atual
chown -R $USER:www-data "$APP_DIR"
chmod -R 775 "$APP_DIR"

cd "$APP_DIR"

# 3. Criar ambiente virtual
echo "[2/5] Criando ambiente virtual Python..."
python3 -m venv .venv
source .venv/bin/activate

# 4. Instalar dependências do Python
echo "[3/5] Instalando dependências (Flask, Pandas, etc)..."
pip install --upgrade pip
pip install -r requirements.txt

# 5. Configurar o serviço Systemd para rodar em segundo plano
echo "[4/5] Configurando serviço Systemd..."
cat <<EOF > /etc/systemd/system/sqlmaster.service
[Unit]
Description=Gunicorn instance to serve SQL Master
After=network.target

[Service]
User=$USER
Group=www-data
WorkingDirectory=$APP_DIR
Environment="PATH=$APP_DIR/.venv/bin"
ExecStart=$APP_DIR/.venv/bin/gunicorn --workers 3 --bind 0.0.0.0:5001 app:app

[Install]
WantedBy=multi-user.target
EOF

# 6. Iniciar o serviço
echo "[5/5] Iniciando o serviço SQL Master..."
systemctl daemon-reload
systemctl start sqlmaster
systemctl enable sqlmaster

echo "------------------------------------------------"
echo "Instalação Concluída com Sucesso!"
echo "O sistema está rodando na porta 5001."
echo "Acesse: http://$(hostname -I | awk '{print $1}'):5001"
echo "------------------------------------------------"
