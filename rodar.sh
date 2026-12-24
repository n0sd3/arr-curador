#!/bin/sh
# Roda um módulo Python dentro da rede de teste: ./rodar.sh scripts.comparar [args]
cd "$(dirname "$0")" && exec sudo docker run --rm --network curador-teste_default --env-file .env \
  -v "$PWD/scripts:/srv/scripts" -v "$PWD/app:/srv/app:ro" -v "$PWD/testes:/srv/testes" -v "$PWD/docs:/srv/docs" -v "$PWD/sim:/srv/sim" -v "$PWD/dados-prod:/srv/dados-prod:ro" \
  --user "$(id -u):$(id -g)" curador:dev python -m "$@"
