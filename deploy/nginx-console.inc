root /usr/share/nginx/html;
client_max_body_size 256k;
client_header_timeout 10s;
client_body_timeout 10s;
send_timeout 15s;
limit_conn clients 12;
limit_conn_status 429;
limit_req_status 429;
add_header X-Content-Type-Options nosniff always;
add_header X-Frame-Options DENY always;
add_header Referrer-Policy no-referrer always;
add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'" always;

location = /api/v1/session/login {
    limit_req zone=login burst=4 nodelay;
    include /etc/nginx/nginx-api.inc;
}
location = /api/v1/runs {
    limit_req zone=api_read burst=30 nodelay;
    limit_req zone=submit burst=8 nodelay;
    include /etc/nginx/nginx-api.inc;
}
location /api/ {
    limit_req zone=api_read burst=30 nodelay;
    include /etc/nginx/nginx-api.inc;
}
location / {
    try_files $uri $uri/ /index.html;
}
