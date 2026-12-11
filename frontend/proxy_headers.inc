# Shared proxy settings: pass the original host and client IP to Flask,
# and fail fast instead of hanging if the API is down.
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_connect_timeout 5s;
proxy_read_timeout 30s;
