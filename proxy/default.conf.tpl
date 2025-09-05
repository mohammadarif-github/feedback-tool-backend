server {
    listen ${LISTEN_PORT};

    location /static {
        alias /vol/web/static/;
        try_files $uri =404;
    }
    location / {
        uwsgi_pass              ${APP_HOST}:${APP_PORT};
        include                 /etc/nginx/uwsgi_params;
        client_max_body_size    10M;
        proxy_connect_timeout   120s;
        proxy_read_timeout      120s;
        proxy_send_timeout      120s;
    }

}