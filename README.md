# LogBot — Guia de Deploy em Produção

## Índice

1. Pré-requisitos
2. Transferir arquivos pro VPS
3. Configurar o ambiente Python
4. Configurar o banco de dados
5. Configurar o .env de produção
6. Gunicorn (servidor WSGI)
7. Systemd (serviços permanentes)
8. Nginx + HTTPS
9. Firewall
10. Comandos do dia a dia
11. Monitoramento e backup

---

## 1. Pré-requisitos

No VPS (Ubuntu/Debian):

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-pip python3-venv \
    mariadb-server nginx certbot python3-certbot-nginx git ufw
```

No Arch (se o VPS for Arch):

```bash
sudo pacman -S python python-pip mariadb nginx certbot certbot-nginx git ufw
sudo mariadb-install-db --user=mysql --basedir=/usr --datadir=/var/lib/mysql
sudo systemctl enable --now mariadb
```

---

## 2. Transferir arquivos pro VPS

**Opção A — SCP (mais simples):**

```bash
# Na sua máquina local
scp -r ~/Downloads/botlogger/ usuario@ip_do_vps:~/botlogger/
```

**Opção B — Git (recomendado, facilita updates):**

```bash
# Local: inicializa e sobe pro GitLab/GitHub
cd ~/Downloads/botlogger
git init
git add .
git commit -m "initial commit"
git remote add origin git@gitlab.com:seuprojeto/botlogger.git
git push -u origin main

# No VPS: clona
git clone git@gitlab.com:seuprojeto/botlogger.git ~/botlogger
```

Com Git, atualizar depois vira só:
```bash
git pull && sudo systemctl restart logbot logbot-web
```

---

## 3. Configurar o ambiente Python

```bash
cd ~/botlogger
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install gunicorn
```

---

## 4. Configurar o banco de dados

```bash
# Iniciar e habilitar MariaDB
sudo systemctl enable --now mariadb

# Entrar como root
sudo mariadb

# Criar banco e usuário
CREATE DATABASE IF NOT EXISTS logbot CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'logbot'@'localhost' IDENTIFIED BY 'SENHA_FORTE_AQUI';
GRANT ALL PRIVILEGES ON logbot.* TO 'logbot'@'localhost';
FLUSH PRIVILEGES;
EXIT;

# Importar schema
sudo mariadb < ~/botlogger/schema.sql
```

**Senha forte — gerar uma:**
```bash
openssl rand -base64 24
```

---

## 5. Configurar o .env de produção

```bash
cp ~/botlogger/.env.example ~/botlogger/.env
chmod 600 ~/botlogger/.env
nano ~/botlogger/.env
```

Preencher com:

```env
# Bot
BOT_TOKEN=token_do_bot_aqui
LOG_CHANNEL_ID=id_do_canal_de_logs
GUILD_ID=id_do_servidor

# Database
DB_HOST=localhost
DB_PORT=3306
DB_USER=logbot
DB_PASSWORD=SENHA_FORTE_AQUI
DB_NAME=logbot

# Web panel
WEB_SECRET_KEY=gerar_com_openssl_rand_base64_32
WEB_PASSWORD=senha_do_painel_aqui
WEB_HOST=127.0.0.1
WEB_PORT=5050
```

> **Atenção:** em produção o `WEB_HOST` deve ser `127.0.0.1` (só localhost).
> O Nginx vai expor externamente. Nunca deixar `0.0.0.0` com porta aberta sem Nginx na frente.

**Gerar chaves seguras:**
```bash
openssl rand -base64 32   # para WEB_SECRET_KEY
openssl rand -base64 16   # para WEB_PASSWORD
```

---

## 6. Gunicorn

Testar antes de criar o serviço:

```bash
cd ~/botlogger
source .venv/bin/activate
gunicorn -w 2 -b 127.0.0.1:5050 app:app
```

Se abrir sem erro, `Ctrl+C` e segue pro systemd.

---

## 7. Systemd — serviços permanentes

### Bot do Discord

```bash
sudo nano /etc/systemd/system/logbot.service
```

```ini
[Unit]
Description=LogBot Discord Bot
After=network.target mariadb.service
Wants=mariadb.service

[Service]
Type=simple
User=SEU_USUARIO
WorkingDirectory=/home/SEU_USUARIO/botlogger
ExecStart=/home/SEU_USUARIO/botlogger/.venv/bin/python main.py
Restart=always
RestartSec=10
EnvironmentFile=/home/SEU_USUARIO/botlogger/.env
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

### Painel Web

```bash
sudo nano /etc/systemd/system/logbot-web.service
```

```ini
[Unit]
Description=LogBot Web Panel
After=network.target mariadb.service
Wants=mariadb.service

[Service]
Type=simple
User=SEU_USUARIO
WorkingDirectory=/home/SEU_USUARIO/botlogger
ExecStart=/home/SEU_USUARIO/botlogger/.venv/bin/gunicorn -w 2 -b 127.0.0.1:5050 app:app
Restart=always
RestartSec=10
EnvironmentFile=/home/SEU_USUARIO/botlogger/.env
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

### Ativar tudo

```bash
sudo systemctl daemon-reload
sudo systemctl enable logbot logbot-web
sudo systemctl start logbot logbot-web

# Verificar status
sudo systemctl status logbot
sudo systemctl status logbot-web
```

---

## 8. Nginx + HTTPS

### Configurar o bloco do site

```bash
sudo nano /etc/nginx/sites-available/logbot
```

```nginx
server {
    listen 80;
    server_name logs.seudominio.com;

    location / {
        proxy_pass         http://127.0.0.1:5050;
        proxy_set_header   Host              $host;
        proxy_set_header   X-Real-IP         $remote_addr;
        proxy_set_header   X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header   X-Forwarded-Proto $scheme;

        # Timeout generoso pra exports CSV grandes
        proxy_read_timeout 60s;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/logbot /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### HTTPS com Certbot (grátis)

```bash
sudo certbot --nginx -d logs.seudominio.com
```

O Certbot edita o bloco do Nginx automaticamente e configura renovação automática.

**Testar renovação:**
```bash
sudo certbot renew --dry-run
```

---

## 9. Firewall

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'   # porta 80 e 443
sudo ufw enable
sudo ufw status
```

> Não abrir a porta 5050 no firewall. O Flask/Gunicorn só deve ser acessível pelo Nginx.

---

## 10. Comandos do dia a dia

```bash
# Ver logs do bot em tempo real
sudo journalctl -u logbot -f

# Ver logs do painel
sudo journalctl -u logbot-web -f

# Reiniciar após update
git pull && sudo systemctl restart logbot logbot-web

# Parar serviços
sudo systemctl stop logbot logbot-web

# Status geral
sudo systemctl status logbot logbot-web
```

---

## 11. Monitoramento e backup

### Backup automático do banco (cron)

```bash
crontab -e
```

Adicionar:
```cron
# Backup todo dia às 3h da manhã, mantém os últimos 7 dias
0 3 * * * /usr/bin/mariadb-dump -u logbot -pSENHA_AQUI logbot | gzip > /home/SEU_USUARIO/backups/logbot_$(date +\%Y\%m\%d).sql.gz
# Apagar backups com mais de 7 dias
0 4 * * * find /home/SEU_USUARIO/backups/ -name "logbot_*.sql.gz" -mtime +7 -delete
```

```bash
mkdir -p ~/backups
```

### Rotação de logs no banco (apagar registros antigos)

```bash
crontab -e
```

Adicionar (apaga logs com mais de 90 dias todo domingo):
```cron
0 2 * * 0 /usr/bin/mariadb -u logbot -pSENHA_AQUI logbot -e "DELETE FROM logs WHERE created_at < DATE_SUB(NOW(), INTERVAL 90 DAY);"
```

### Monitorar com UptimeRobot (gratuito)

1. Cria conta em uptimerobot.com
2. Adiciona monitor tipo HTTP
3. URL: `https://logs.seudominio.com/health`
4. Intervalo: 5 minutos
5. Notificação por email se cair

O endpoint `/health` já tá no `app.py` e retorna `{"status": "ok"}`.

---

## Resumo de segurança

| Item | Status |
|---|---|
| `.env` com `chmod 600` | ✅ |
| Banco só acessível via localhost | ✅ |
| Flask/Gunicorn só em `127.0.0.1` | ✅ |
| Nginx na frente com HTTPS | ✅ |
| Firewall bloqueando porta 5050 direta | ✅ |
| Rate limit no login (5 tentativas) | ✅ |
| Security headers HTTP | ✅ |
| Backup diário com retenção 7 dias | ✅ |
| Rotação de logs (90 dias) | ✅ |
