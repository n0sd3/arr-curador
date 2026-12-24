#!/bin/sh
# Testes automatizados: sem rede, sem IA, sem Sonarr/Radarr.
cd "$(dirname "$0")" && exec sudo docker run --rm --network none -v "$PWD/app:/srv/app:ro" -v "$PWD/testes:/srv/testes:ro" -v "$PWD/dados-prod:/srv/dados-prod:ro" curador:testes python -m pytest -q -p no:cacheprovider testes "$@"
