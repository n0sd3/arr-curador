# Arquitetura escolhida e por quê

## Resumo

O Curador é um serviço separado que fica entre o Sonarr/Radarr e os indexadores. O Sonarr busca no Curador; o Curador busca nos indexadores, decide e devolve os mesmos releases com uma marca no nome. Um perfil de qualidade fixo no Sonarr/Radarr lê essa marca.

```
Sonarr/Radarr ──busca/RSS──▶ Curador ──▶ indexadores (Prowlarr, um por um)
      ▲                         │
      └── CURADOR87 / CURADORXX ┘   87 = aceito, nota 87   XX = recusado
      │
      └─▶ cliente de download, import, renomeação, blocklist, fila: tudo como hoje
```

O código do Sonarr e do Radarr não é alterado. Não há fork para manter.

## O que foi analisado

| Projeto | Estado (dez/2026) | Licença | Aproveitamento |
|---|---|---|---|
| AlexMasson/arr-llm-release-picker | Responde 404: removido ou privado. Não deu para analisar o código. | não verificável | nenhum |
| AlexMasson/Sonarr (`feature/llm-prioritization`) | 14 commits sobre o Sonarr 4.x; último push 13/10/2026 | GPL-3.0 | só a ideia de agrupar releases por alvo |
| AlexMasson/Radarr (mesmo ramo) | 14 commits; push 21/12/2026; 8 commits atrás do `develop` | GPL-3.0 | idem |
| Sonarr/Sonarr, Radarr/Radarr | Ativos. Não oferecem ponto de extensão para decidir releases. | GPL-3.0 | usados sem alteração, pela API e pelo protocolo Torznab |

Nenhum código desses projetos foi copiado e nenhum fork foi criado.

### Limitações dos forks de AlexMasson

- A IA só reordena o que o motor original já aprovou. Não resgata título brasileiro que o Sonarr não reconhece e não muda a decisão de trocar um arquivo.
- As preferências ficam em um arquivo de texto por perfil. Não há preferência por obra ou temporada.
- A resposta da IA é um número, sem justificativa guardada. Não há histórico, aprendizado, interface nem simulação.
- Não há defesa contra instruções escondidas no nome do release.
- Cada versão nova do Sonarr/Radarr exige rebase e recompilação.

## Alternativas comparadas

| Alternativa | A favor | Contra | Decisão |
|---|---|---|---|
| Manter forks | Acesso total ao motor | Dois projetos C# para recompilar a cada versão; migração de banco presa ao fork | descartada |
| Serviço que só usa a API (`GET/POST /release`) | Simples | Não atua no RSS. O download forçado ignora fila, blocklist, delay e espaço em disco. Em anime, `GET /release` dispara busca por episódio | descartada |
| Proxy que só remove itens ruins | Simples | Entre os que sobram, quem escolhe é o motor antigo; não decide upgrades | descartada |
| **Gateway Torznab com nota no nome** | Atua em busca automática, interativa, RSS e upgrade; mantém fila, blocklist, delay e import; atualizar o Sonarr é trocar a imagem | Depende de Custom Formats e do formato Torznab continuarem existindo; a marca aparece no nome do release | **escolhida** |

## Como uma decisão é tomada

1. **Identificação.** O próprio Sonarr/Radarr interpreta o título (`/parse`). Se não reconhecer, entram regras para nomes brasileiros ("1ª Temporada Episódio 07", "T02E04", "II S01"). A IA é o último recurso e a resposta é conferida contra a biblioteca. Dúvida vira pergunta, não download.
2. **Fatos por código.** Idioma, legenda, resolução, codec, HDR, tamanho e seeders saem do título, das etiquetas do indexador e da reputação do grupo. Para o arquivo atual vale o que o ffprobe leu.
3. **Restrições obrigatórias por código.** O que você proibiu nunca passa pela IA. Fato desconhecido em limite de tamanho, codec ou resolução máxima vira pergunta.
4. **Guarda de troca.** Não perde português, exige ganho mínimo e trata o que está baixando como arquivo atual.
5. **Juiz.** A IA recebe até 6 finalistas com os fatos prontos e só pode ordenar códigos (`c0`, `c1`, `ATUAL`). Ela não consegue inventar um release nem liberar um barrado.
6. **Nota e marca.** A ordem vira nota de 1 a 99.

A IA não é chamada quando só há um candidato, quando a vantagem é de 30 pontos ou mais, ou quando a mesma comparação já está no cache.

### Por que os fatos não vêm da IA

No primeiro teste, o modelo local de 27B recebeu só os títulos e afirmou "áudio em português" em todos. Por isso ele interpreta preferências e ordena, mas não afirma fatos.

## Modos

| Modo | Quem decide |
|---|---|
| Tradicional | O perfil antigo da obra. Os títulos passam sem marca. Opcionalmente a IA simula em segundo plano. |
| Híbrido | O perfil antigo barra; a IA escolhe entre os que sobram. |
| IA | O Curador decide tudo. |

O modo segue o perfil da obra, então dá para migrar uma série por vez e voltar atrás.

Se a IA cair, a reserva é configurável: nota das regras (padrão), ordem do perfil tradicional ou esperar a IA voltar.

## Segurança

- **Nome de release é dado hostil.** Marca `CURADOR` forjada é removida; texto que parece ordem para a IA vira pergunta; a saída é JSON validado contra um esquema com os códigos permitidos.
- **Conversa só propõe.** Mudança de preferência exige clique. Títulos de terceiros não entram na conversa.
- **Acesso.** Senha em toda a interface, JSON obrigatório em escrita (CSRF), CSP, chave própria no gateway, XML sem entidades.
- **Tracker privado.** HTTP 429 pausa o indexador de 5 minutos a 6 horas e respostas repetidas saem do cache. Um indexador pode ficar fora de anime ou só na busca manual.

## Limites conhecidos

- O Sonarr não diz ao indexador se a busca é automática ou interativa. O Curador deduz pela lista de comandos em execução. Se uma busca automática rodar ao mesmo tempo que você abre a interativa, ela é tratada como automática: indexadores "só manual" somem da tela e o escolhido pode ser baixado pela vigia.
- **Use uma entrada por indexador** no Sonarr/Radarr (`/torznab/sonarr/<nome>`). Assim valem a etiqueta, os botões e as regras de seed de cada site, e um site fora do ar aparece como aviso. `/todos` serve ao ambiente de teste. A IA compara os releases de cada entrada; entre elas vale a nota, que é absoluta.
- O Curador vira passagem obrigatória das buscas: contêiner parado, Sonarr/Radarr não acham nada.
- Nomes brasileiros que não estão entre os títulos alternativos do Sonarr ("Origem" para From) não são reconhecidos, como hoje.
- Português "provável" (MULTi, reputação do grupo) não cumpre uma exigência de idioma: vira pergunta.
- **Baixar não garante importar.** Se a pasta do torrent traz outra numeração (ex.: "The Qwaser of Stigmata II S01", que é a temporada 2), o Curador acerta a temporada e o Sonarr baixa, mas bloqueia o import e pede import manual. Visto no ambiente de teste.
- Enquanto a IA está fora, um título que só ela conseguiria identificar é ignorado naquela busca.
- Proibição de fonte (ex.: "nunca WEBRip") não barra título que omite a fonte.
- Busca de temporada de anime é lenta no próprio Sonarr, que consulta episódio por episódio.
- A marca fica no nome do release no histórico do Sonarr. Ela não vai para o nome do arquivo renomeado.
