# Curador

IA local que escolhe releases para o Sonarr e o Radarr a partir de preferências escritas em português.

- Por que é assim: [docs/ARQUITETURA.md](docs/ARQUITETURA.md)
- IA × motor tradicional: [docs/RELATORIO.md](docs/RELATORIO.md)

## Experimentar no ambiente de teste

O ambiente usa indexadores e cliente de download simulados. Ele não fala com a sua produção nem com trackers.

| Serviço | Endereço |
|---|---|
| Curador | `http://<ip-do-servidor>:18700` |
| Sonarr de teste | `http://<ip-do-servidor>:18989` |
| Radarr de teste | `http://<ip-do-servidor>:17878` |

No Curador, o usuário pode ser qualquer um; a senha é `CURADOR_SENHA`, no arquivo `.env`.

Roteiro de 5 minutos:

1. **Preferências:** veja como o seu texto virou restrições e pesos. Mude algo e clique em **Ver como a IA entende**.
2. **Ajustes → Obras → Testar sem baixar:** escolha uma obra e compare a IA com o motor tradicional.
3. **Sonarr de teste:** abra Landman, temporada 1, episódio 5, e clique na busca automática (lupa). No Radarr, use The Cat in the Hat. Os dois ficam sem monitoramento para o RSS não baixar antes de você; as outras obras se preenchem sozinhas em até 1 hora. "The Qwaser of Stigmata II" fica na fila pedindo import manual: é um limite conhecido, descrito na arquitetura. O "download" é um vídeo sintético com as faixas de áudio que o release diz ter.
4. **Decisões:** abra a decisão e veja candidatos, recusados e motivos. Se discordar, aponte o melhor; vira lição.
5. **Conversa:** escreva, por exemplo, "nesta série aceito 720p". Ele propõe, você aplica.

Voltar ao estado inicial (apaga só os dados de teste):

```bash
./zerar-teste.sh
```

Desligar:

```bash
sudo docker compose -f docker-compose.teste.yml down
```

## Instalar de verdade

Nada aqui foi ligado à produção. Comece no modo tradicional: a IA só simula e o seu Sonarr continua decidindo.

1. Copie `.env.exemplo` para `.env.real` e `config/curador.exemplo.toml` para `config/curador.toml`, e preencha. Confira o ID de cada indexador no Prowlarr: `sem_anime` precisa cair no BJ-Share e `so_manual` no Nyaa.
2. Crie a pasta de dados com o dono certo (o Curador roda como usuário 1000) e suba:

```bash
mkdir -p dados && sudo chown 1000:1000 dados
```

```bash
sudo docker compose up -d --build
```

   Abra `http://<ip>:8700`. Em Ajustes, os dois apps devem aparecer sem erro.

3. Em **Ajustes**, clique em **Criar perfil**. Isso cria 20 Custom Formats e o perfil "Curador (IA)"; os seus não são tocados. Escolha também o perfil tradicional.
4. No Sonarr/Radarr, crie os indexadores **Torznab** do Curador, com a chave `CURADOR_CHAVE_TORZNAB`:
   - nekoBT sozinho: `http://<ip>:8700/torznab/sonarr/nekobt`. Sozinho ele mantém a busca por TVDB, mais precisa que a por nome.
   - os demais juntos: `http://<ip>:8700/torznab/sonarr/bj-share,nyaa`
   - no Radarr, troque `sonarr` por `radarr` e use `/todos`.
5. **Desative os indexadores originais naquele Sonarr/Radarr.** Se ficarem ligados, cada busca vai em dobro ao tracker, o que importa no BJ-Share. O Prowlarr pode recriá-los se a sincronização de apps estiver ativa.
6. Acompanhe **Decisões**, filtro "IA diferente do Sonarr/Radarr", por alguns dias. Depois passe uma série por vez para o Curador, em Ajustes.

Voltar atrás: Ajustes → **Tradicional em todas** devolve o perfil anterior de cada obra. Reative os indexadores originais e apague o indexador "Curador".

## Atualizar o Sonarr/Radarr

Atualize a imagem normalmente. Depois de versão grande, rode os testes abaixo no ambiente isolado.

## Testes

```bash
./testar.sh
```

Automatizados, sem rede. Com o ambiente de teste no ar, há também:

```bash
./rodar.sh scripts.comparar docs/minha-rodada.json
```

```bash
./rodar.sh scripts.ponta
```

O primeiro compara IA e motor tradicional no Sonarr/Radarr de teste. O segundo baixa, importa e troca arquivos simulados. Rode `./zerar-teste.sh sem-rss` antes da comparação e `./zerar-teste.sh` antes da ponta a ponta.
