#!/usr/bin/env bash
# Phase 9M: MCP tools for the local models, served to Open WebUI as OpenAPI tool servers by mcpo.
# Each tool server is its own container: non-root, read-only filesystem, no capabilities, small limits,
# published on 127.0.0.1 only. They sit on their own Docker network, and a firewall rule
# (mcp-egress.service) drops anything from that network to private or local addresses, so a tool
# (above all web fetch) can reach public sites but never a device in the home. DNS goes to public
# resolvers so the containers never need the router.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Run with sudo"; exit 1; }
REPO=$(cd "$(dirname "$0")/.." && pwd)
NET=llmlab-tools; SUBNET=172.30.0.0/24
docker build -q -t llmlab-mcp:1 "$REPO/mcp"
docker network inspect $NET >/dev/null 2>&1 || docker network create --subnet $SUBNET $NET
[ -s /etc/llm-lab/mcpo-key ] || { umask 077; head -c 32 /dev/urandom | base64 | tr -d '/+=' > /etc/llm-lab/mcpo-key; }
chgrp llama /etc/llm-lab/mcpo-key; chmod 640 /etc/llm-lab/mcpo-key   # lab test scripts run as group llama
cat > /etc/systemd/system/mcp-egress.service <<UNIT
[Unit]
Description=Block the MCP tool containers from private and local networks
After=docker.service
Requires=docker.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'for d in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16 100.64.0.0/10 169.254.0.0/16 224.0.0.0/4; do iptables -C DOCKER-USER -s $SUBNET -d \$d -j DROP 2>/dev/null || iptables -I DOCKER-USER -s $SUBNET -d \$d -j DROP; done'
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable --now mcp-egress.service; systemctl restart mcp-egress.service
run() {  # name port command...
  local n=$1 p=$2; shift 2
  docker rm -f "$n" >/dev/null 2>&1 || true
  docker run -d --name "$n" --network $NET --restart unless-stopped -p 127.0.0.1:$p:8000 \
    --read-only --tmpfs /tmp --tmpfs /home/tools/.cache --cap-drop ALL --security-opt no-new-privileges \
    --memory 384m --pids-limit 64 --dns 9.9.9.9 --dns 1.1.1.1 -e HOME=/home/tools \
    --env-file <(echo "MCPO_KEY=$(cat /etc/llm-lab/mcpo-key)") "$@"
}
run mcp-time  8101 llmlab-mcp:1 sh -c 'exec mcpo --host 0.0.0.0 --port 8000 --api-key "$MCPO_KEY" -- mcp-server-time --local-timezone America/New_York'
run mcp-fetch 8102 llmlab-mcp:1 sh -c 'exec mcpo --host 0.0.0.0 --port 8000 --api-key "$MCPO_KEY" -- mcp-server-fetch'
install -d -m 750 -o 10001 -g mike /var/lib/llm-lab/office/inbox; install -d -m 755 -o mike -g mike /var/lib/llm-lab/office/status
run mcp-lab   8103 -v /var/lib/llm-lab/office/inbox:/office/inbox -v /var/lib/llm-lab/office/status:/office/status:ro -v /var/lib/llm-lab/brain:/brain:ro -v "$REPO/docs:/notes/docs:ro" -v "$REPO/labs:/notes/labs:ro" llmlab-mcp:1 \
    sh -c 'exec mcpo --host 0.0.0.0 --port 8000 --api-key "$MCPO_KEY" -- python /app/lab_tools.py'
docker ps --filter name=mcp- --format '{{.Names}} {{.Status}} {{.Ports}}'
