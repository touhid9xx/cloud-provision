proxy_http_version 1.1;
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;
proxy_connect_timeout 5s;
# Provisioning execution is a synchronous Terraform run (minutes) behind
# /api/, so the read timeout must clear the 1800s executor budget.
proxy_read_timeout 3600s;
proxy_send_timeout 3600s;
