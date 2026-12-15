#!/bin/bash
set -euo pipefail

LOG_FILE="/var/log/dhyasora-bootstrap.log"
COMPOSE_VERSION="v2.39.4"

exec > >(tee -a "$LOG_FILE") 2>&1

echo "Starting Dhyasora EC2 bootstrap..."

dnf update -y
dnf install -y docker curl

systemctl enable --now docker

echo "Installing Docker Compose ${COMPOSE_VERSION}..."

install -d -m 0755 /usr/local/lib/docker/cli-plugins

curl -fSL \
  "https://github.com/docker/compose/releases/download/${COMPOSE_VERSION}/docker-compose-linux-$(uname -m)" \
  -o /usr/local/lib/docker/cli-plugins/docker-compose

chmod 0755 /usr/local/lib/docker/cli-plugins/docker-compose

echo "Docker version:"
docker --version

echo "Docker Compose version:"
docker compose version

echo "Dhyasora EC2 bootstrap completed successfully."
