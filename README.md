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

A fase 1 (IA só simula) está ligada desde 25/12/2026. Antes de mexer, leia a [validação](docs/VALIDACAO.md) e siga [Entrar em produção e voltar atrás](docs/ENTRADA.md): primeiro a IA só simula, depois decide uma obra por vez.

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

Os testes com dados reais usam a sua produção só para leitura e gravam as respostas em `dados-prod/v2` (não versionado): `./real.sh scripts.gravar` (consulta os indexadores uma vez), `scripts.avaliar`, `scripts.fidelidade` e `scripts.escala`.
