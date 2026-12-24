#!/bin/sh
# Apaga SOMENTE os dados do ambiente de teste (./teste/dados) e monta tudo de novo.
set -e
cd "$(dirname "$0")"
sudo docker compose -f docker-compose.teste.yml down
sudo rm -rf ./teste/dados
mkdir -p teste/dados/sonarr teste/dados/radarr teste/dados/curador teste/dados/midia/tv teste/dados/midia/filmes teste/dados/midia/downloads teste/dados/midia/modelos
sudo chown -R 1000:1000 teste/dados
sudo docker compose -f docker-compose.teste.yml up -d --build
echo "esperando os serviços..."; sleep 25
./rodar.sh scripts.preparar_teste "$@"
