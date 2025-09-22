#!/bin/sh

set -e

cd /app

python manage.py wait_for_db
python manage.py collectstatic --noinput
python manage.py crontab add
crond
python manage.py migrate

uwsgi \
    --socket :9000 \
    --workers 4 \
    --threads 2 \
    --master \
    --enable-threads \
    --thunder-lock \
    --listen 512 \
    --module principle.wsgi \
    --harakiri 60 \
    --buffer-size 65535 \
    --max-requests 4000 \
    --vacuum \
    --die-on-term \
    --stats :9190 \
    --logto /var/log/uwsgi.log