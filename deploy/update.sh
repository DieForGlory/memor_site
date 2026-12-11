#!/bin/sh
# Обновление сайта с GitHub (main): код, зависимости, миграции, сборка, перезапуск.
# Запуск на сервере от root: sh /srv/memor/site/deploy/update.sh
set -eu
cd /srv/memor/site
sudo -u memor git pull --ff-only
sudo -u memor sh -c 'cd backend && .venv/bin/pip install -q -r requirements.txt && .venv/bin/python -m alembic upgrade head'
sudo -u memor sh -c 'cd frontend && npm ci --no-audit --no-fund --loglevel=error && npm run build'
systemctl restart memor-backend memor-frontend
sleep 3
systemctl is-active memor-backend memor-frontend
