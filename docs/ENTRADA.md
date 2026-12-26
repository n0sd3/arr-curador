# Entrar em produção e voltar atrás

Duas fases. Na **fase 1** o seu Sonarr/Radarr decide tudo como hoje, e a IA só registra o que teria feito. Na **fase 2** a IA decide, uma obra por vez.

O que foi ensaiado e o que não foi está em [VALIDACAO.md](VALIDACAO.md).

## Como as suas regras de hoje são preservadas

| Regra | Quem garante na fase 1 |
|---|---|
| BJ-Share só em série com a etiqueta `bj-share` | A etiqueta vai na entrada do Curador, e o Sonarr nem consulta. O Curador ainda recusa anime por conta própria, inclusive anime cadastrado como série comum. |
| Nyaa só em busca manual | A entrada fica com RSS e busca automática desligados. O Curador também não consulta o Nyaa fora da busca interativa. |
| "B - Legenda PT" com `PT-BR`/`PTBR`, notas e perfis | Os títulos passam sem mudança, então os Custom Formats dão a mesma nota. |
| O fullSync não desfaz a ligação | O nível de sincronização de cada app passa a *Add and Remove Only*. Em *Full Sync* o Prowlarr **religa** as entradas diretas, e cada busca iria duas vezes ao BJ. |

No Radarr não há etiqueta: o BJ continua respondendo às buscas de filme de anime e, na fase 1, o Radarr pode baixar dele. Nas decisões do Curador, filme de anime segue a preferência dos animes: BJ é recusado e release sem português vira pergunta.

## Fase 1: ligar com a IA só simulando

Reserve 20 minutos sem downloads importantes em andamento.

1. **Backup.** No Sonarr, no Radarr e no Prowlarr: System → Backup → Backup Now.
2. **Configuração.** Copie os dois modelos e preencha `.env.real` com senha, chave do gateway e as três chaves de API. Os endereços e os IDs dos indexadores já estão certos para este servidor (nekoBT 1, BJ-Share 5, Nyaa 7).

   ```bash
   cd /DATA/AppData/arr-curador && cp -n .env.exemplo .env.real && cp -n config/curador.exemplo.toml config/curador.toml && chmod 600 .env.real
   ```

3. **Subir.**

   ```bash
   cd /DATA/AppData/arr-curador && mkdir -p dados && sudo chown 1000:1000 dados && sudo docker compose up -d --build
   ```

   Abra `http://<ip-do-servidor>:8700`. Em Ajustes, Sonarr e Radarr devem aparecer sem erro.
4. **Preferências e submodo.** Escreva a preferência geral e a de anime; sem elas a simulação não vale nada. Em Ajustes, escolha o submodo **Híbrido**, para a simulação medir o que você ligaria depois. Não clique em "Criar perfil" nem passe obra para o Curador nesta fase.
5. **Prowlarr → Settings → Apps.** Em Sonarr e em Radarr, troque *Sync Level* de *Full Sync* para *Add and Remove Only*. Faça isto antes do passo 6.
6. **Sonarr → Settings → Indexers.** Para cada linha: desligue os três botões da entrada antiga (RSS, automática, interativa) e **depois** crie a nova, tipo *Torznab*. Não apague a antiga. Chave: a `CURADOR_CHAVE_TORZNAB`. O botão Test faz uma consulta real por site.

   | Entrada nova | URL | RSS | Automática | Interativa | Prioridade | Etiqueta | Categorias / anime |
   |---|---|---|---|---|---|---|---|
   | Curador nekoBT | `http://localhost:8700/torznab/sonarr/nekobt` | sim | sim | sim | 1 | nenhuma | 5000 / 5070 |
   | Curador BJ-Share | `http://localhost:8700/torznab/sonarr/bj-share` | sim | sim | sim | 2 | `bj-share` | 5000, 5050 / 5070 |
   | Curador Nyaa | `http://localhost:8700/torznab/sonarr/nyaa` | não | não | sim | 25 | nenhuma | 5000 / 5070 |

   Marque *Anime Standard Format Search* nas três e deixe *Minimum Seeders* em 1, como hoje.
7. **Radarr.** O mesmo, trocando `sonarr` por `radarr` na URL. Sem etiqueta. Categorias: 2000 e 2020 no nekoBT e no Nyaa, 2000 no BJ-Share.
8. **O Seerr continua igual.** Ele põe a etiqueta na série, e a entrada nova obedece à mesma etiqueta.
9. **Conferir.** No Sonarr, System → Tasks → RSS Sync. Em Settings → Indexers não pode haver aviso, e no Curador, em Decisões, surgem itens "simulados" se houver release de obras suas. Abra uma busca interativa: os títulos têm de vir sem a palavra `CURADOR`.

Indexador novo no Prowlarr continuará sendo criado direto no Sonarr/Radarr. Se quiser que passe pelo Curador, repita o passo 6.

**O risco que a fase 1 acrescenta:** o Curador vira passagem obrigatória. Se o contêiner parar, o Sonarr/Radarr não acham nada até ele voltar ou você desfazer. IA lenta ou fora do ar não atrapalha.

## Desfazer a fase 1

1. No Sonarr e no Radarr, apague as três entradas "Curador".
2. No Prowlarr, volte *Sync Level* para *Full Sync* nos dois apps e clique em **Sync App Indexers**. Isso religa as entradas antigas com os valores de antes. As prioridades 1, 2 e 25 vêm do Prowlarr e a etiqueta do BJ é mantida.
3. Confira na lista de indexadores: nekoBT e BJ com os três botões ligados, Nyaa só com o interativo, BJ com a etiqueta `bj-share`.
4. Desligue o Curador:

   ```bash
   cd /DATA/AppData/arr-curador && sudo docker compose down
   ```

Nada mais muda no Sonarr/Radarr na fase 1: nem perfis, nem Custom Formats, nem obras.

## Fase 2: deixar a IA decidir

Só depois de cumprir as condições da [validação](VALIDACAO.md).

1. Em Ajustes, clique em **Criar perfil** no app, escolha o perfil tradicional e confirme o submodo **Híbrido**. No híbrido o seu perfil continua barrando o que barra hoje.
2. Passe **uma** série para o Curador. Acompanhe por alguns downloads e só então passe outras.
3. Obra nova pedida no Seerr continua no perfil antigo, ou seja, no modo tradicional.

Voltar uma obra: Ajustes → Obras → Tradicional. Voltar todas: **Tradicional em todas**. O perfil anterior de cada uma está guardado. Faça isso **antes** de desligar o Curador; senão a obra fica num perfil que nenhum release satisfaz.
