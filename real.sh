#!/bin/sh
# Roda um módulo contra a produção em SOMENTE LEITURA: ./real.sh scripts.foto [args]. Nunca baixa nem altera nada (ver scripts/real.py).
cd "$(dirname "$0")"
k() { sudo grep -oP '(?<=<ApiKey>)[^<]+' "$1"; }
PS=$(k /DATA/AppData/sonarr/config/config.xml) PR=$(k /DATA/AppData/priceless_elina/config/config.xml) PP=$(k /DATA/AppData/prowlarr/config/config.xml)
export PS PR PP
exec sudo --preserve-env=PS,PR,PP,MODO docker run --rm --network host -e PS -e PR -e PP -e MODO -e CURADOR_DADOS=/tmp \
  -v "$PWD/scripts:/srv/scripts:ro" -v "$PWD/app:/srv/app:ro" -v "$PWD/testes:/srv/testes:ro" -v "$PWD/docs:/srv/docs" -v "$PWD/dados-prod:/srv/dados-prod" \
  --user "$(id -u):$(id -g)" curador:dev python -m "$@"
