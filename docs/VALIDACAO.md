# Validação para produção

Feita em 24/12/2026, antes de ligar: nada foi baixado e nenhuma configuração da produção mudou. **A fase 1 foi ligada em 25/12/2026**; veja o fim da página.

## Veredito

| Uso | Veredito |
|---|---|
| Fase 1: Sonarr/Radarr decidem, IA só simula | **Apto com condições** |
| Fase 2: IA decide o que baixar | **Não apto ainda** |

**Condições da fase 1:** seguir a ordem de [ENTRADA.md](ENTRADA.md), em especial o *Sync Level* no Prowlarr antes de criar as entradas, e aceitar que o Curador vira passagem obrigatória das buscas.

**O que falta para a fase 2:**

1. **Duas semanas de simulação com o uso de verdade**, em submodo Híbrido, olhando as divergências. Os dados reais desta validação cobrem um dia.
2. **Usar o Híbrido, ou decidir sobre 4K.** O texto das preferências diz "1080p ou 4K", mas os seus perfis só aceitam 720p e 1080p. No modo IA puro ela segue o texto e escolheu 4K em 9 de 90 alvos, com até 62 GB por temporada. No Híbrido o perfil barra, e foram zero.
3. **Saber da espera de 30 minutos.** Hoje um release dublado (nota acima de 1000) pula o atraso configurado no Sonarr/Radarr. A nota do Curador vai no máximo a 991, então ele esperaria os 30 minutos.
4. **Aceitar que a justificativa da IA pode estar errada** (veja abaixo). A escolha dela só alcança releases que já passaram nas regras.

## Medido com dados reais

Indexadores consultados uma vez pelo Prowlarr e gravados; tudo o mais rodou sobre a gravação. Foram 31 consultas: 20 ao nekoBT, 8 ao BJ-Share, 3 ao Nyaa. Nenhum erro, nenhum 429, nenhum anime pedido ao BJ. Biblioteca, perfis, histórico e leitura de nomes vieram do seu Sonarr/Radarr, só leitura: 83 séries (2.726 episódios, 1.430 arquivos) e 62 filmes.

### O modo tradicional não altera nada

Cada resposta real passou pelo endpoint do Curador e o que saiu foi comparado item a item com o que entrou (28 consultas e 373 itens na busca automática, em que o Nyaa fica fora; 31 consultas e 537 itens na interativa). Refeito em 25/12, já com as melhorias da IA: mesmos resultados.

| Situação | Itens alterados ou fora de ordem | Omitidos | Tempo máximo por consulta |
|---|---|---|---|
| IA normal, ocupada ou fora do ar | 0 | 6 (anime vindo do BJ, de propósito) | 0,2 s |
| Sonarr falhando ao ler nomes | 0 | 83 (só do BJ: sem saber se é anime, não passa) | 0,04 s |
| Busca interativa, com o Nyaa | 0 | 6 (idem) | 0,2 s |
| Uma obra no Curador e leitura de nomes a 20 s cada | 0 | 32 (idem) | 80 s, abaixo do corte de 100 s do Sonarr |

Nessas medições a IA era falsa, para forçar cada situação. As consultas ao indexador continuam uma para uma, ou menos, por causa do cache.

### Leitura de nomes na biblioteca inteira

1.240 nomes de releases que você já baixou, com a resposta certa conhecida:

- **0 obras erradas e 0 episódios errados.** Leia com cuidado: o gabarito vem do próprio Sonarr/Radarr, e quase todos foram reconhecidos pelo leitor deles. Só 33 títulos testaram a leitura do Curador: 17 certos e 16 perguntas.
- 1.188 certos, 16 virariam pergunta (Devil May Cry sem o ano) e 36 não foram reconhecidos. O Sonarr/Radarr também não os reconhece.
- 3 segundos sem cache, 0,3 com cache.

### Decisões: IA local × regras atuais da produção

O lado "produção" é uma emulação feita com o `/parse`, o perfil e os arquivos reais, porque `GET /release` estava proibido. Ela não conhece fila, bloqueios nem "já importado".

| 90 alvos distintos | Modo IA | Híbrido |
|---|---|---|
| Mesma resposta, com download | 20 | 25 |
| Mesma resposta, nada a baixar | 40 | 40 |
| Curador lê um título que o Sonarr/Radarr não reconhece: 11 episódios do WF com `(S02E11)`, que trocam arquivo sem português por legendado, e, no Híbrido, 1 filme | 11 | 12 |
| Escolhe 4K, que o perfil proíbe | 9 | 0 |
| Mantém o arquivo; a produção trocaria por outra versão sem censura | 5 | 5 |
| Escolhas diferentes, ambas aceitas | 3 | 4 |
| Troca temporada dublada de 720p por 1080p; a produção mantém (Landman) | 0 | 2 |
| Emulação aceita, mas o release já tinha sido baixado | 2 | 2 |

Casos pedidos: etiquetas `{Tags: ...}`, WF com `(S02E11)`, filme com várias versões, item sem português (14 candidatos viraram pergunta), temporada completa e legendado para dublado (Clevatess, igual à produção) foram cobertos. **Nomes brasileiros do BJ foram cobertos com resultado ruim nos dois lados:** "Origem S02" (From) e "Harry Potter e a Câmera Secreta" não são reconhecidos nem pelo Curador nem pelo Sonarr. Não causa erro; só se perde a opção, como hoje.

### Custo da IA

- 58 chamadas para 114 decisões, 2,7 s cada em média, cerca de 860 tokens. O contexto de 65.536 do `bonsai27` sobra muito, e nada no código supõe outro valor.
- RSS cheio do nekoBT (98 itens): 7 chamadas, 12 s, em segundo plano na fase 1.
- Pior consulta: 75 itens de 36 obras, 45 s e 20 chamadas. Na fase 2 isso encosta no prazo de 45 s; o que passar cai na reserva por regras.

### GPU ocupada, de verdade

O ticket ocupou a GPU durante o teste com pedidos de até 52 mil tokens (105 s). Dois efeitos:

- **Pedido perdido:** a fila (`ollama-queue`) respondeu 502, "socket hang up", a quem esperava cerca de 50 s. Um único 502 desligava a IA por 60 s, e numa rodada quase tudo foi decidido pela reserva. Agora o Curador repete uma vez.
- **Espera longa:** na rodada final, 1 de 114 decisões caiu na reserva na primeira tentativa.

A causa do 502 está na fila, não no Curador, e não mexi nela.

## Ensaiado, não real

- **Entrada e reversão:** Prowlarr descartável em *Full Sync*, Sonarr e Radarr de teste (no Radarr, só BJ e Nyaa, porque o nekoBT simulado não tem filmes). O *Full Sync* religa o que foi desligado; em *Add and Remove Only* a ligação resiste; a volta ficou idêntica ao começo.
- **Instalação** pelo `docker-compose.yml` final, em rede do host, apontada para o teste: 43 MB de memória.
- **Comparação e ponta a ponta** com indexadores e downloads simulados, repetidas depois das correções: os 47 casos iguais aos de antes e 12 de 12 na ponta a ponta. A ponta a ponta foi refeita no código final; a comparação, não, porque as duas últimas mudanças só afetam o reenvio e a simulação. Detalhes no [RELATORIO](RELATORIO.md).

## Erros da IA vistos com dados reais

As justificativas falsas foram eliminadas em 25/12: a IA não escreve mais o motivo (veja o fim da página).

| Caso | O que ela disse | Efeito |
|---|---|---|
| Reincarnated as a Sword S02E11 | Que o WF tem "dublagem em português". Tem legenda; o áudio é desconhecido. | Nenhum: a escolha estava certa. |
| Dorohedoro S02E01 | Que o segundo colocado "só tem legendas em inglês". Ele também tem português. | Escolheu a versão sem o áudio em inglês; as duas serviam. |
| Oito séries e um filme | Escolheu 4K. | Segue o texto da preferência, contra o perfil. Decisão sua. |

## Segunda revisão

Codex sem cota até 26/12 às 22:36, então valeu a exceção do `CLAUDE.md`: subagente Opus, só leitura. Vinte achados.

- **Corrigidos com teste (15):** espera pela IA no modo tradicional; BJ consultado ou repassado para anime em casos de borda; simulação atrasada contaminando a comparação; simulação segurando a vaga da IA; capacidades parciais; francês `MULTi` tido como português; IA ligada sem preferência gravada; marca forjada pelo grupo; continuação "II" tida como a primeira; pacotes `S01-03`; pergunta que não reabria; disjuntor e recompilação; link com chave no histórico; memória que não encolhia; pausa do 429 perdida ao reiniciar.
- **Resolvido pela instalação (1):** falha parcial escondida. Cada site tem a sua entrada.
- **Aliviado (1):** leituras do histórico deixaram de carregar os dados completos, com índice.
- **Aceitos (3):** nome do grupo chega à IA fora do campo avisado (ela só ordena quem já passou); filme chamado "Cam" é recusado; `Retry-After` em forma de data vira 5 minutos.

Achados só pelos dados reais, também corrigidos:

- download que nunca chegou impedia para sempre nova tentativa (Clevatess, pego em outubro);
- etiqueta `ptpt` do nekoBT lida como "sem português";
- o Sonarr recusava criar a entrada do Nyaa;
- anime cadastrado como série comum (5 na biblioteca);
- com uma entrada por site, um reenvio do BJ sairia em nome do nekoBT (só na fase 2);
- a simulação media o modo IA, e não o submodo escolhido;
- as instruções antigas mandavam desligar as entradas diretas sem tratar o *Full Sync*, o que duplicaria as buscas no BJ.

Estas correções têm testes, mas não passaram por uma terceira revisão.

## Não verificado

- Sonarr/Radarr de produção consultando o Curador, e um download real passando por ele.
- Comportamento por dias seguidos: memória, crescimento do banco, aprendizado.
- Exatidão da emulação das regras da produção em casos que dependem de fila, bloqueio ou atraso.

## 25/12/2026: funções de IA melhoradas

| Função | Antes | Agora |
|---|---|---|
| Justificativa | Texto livre da IA; duas falsas nos dados reais | A IA só ordena. O código escreve até 3 diferenças entre os fatos do 1º e do 2º, ex.: "WF venceu o arquivo atual: legenda em português sim × não" |
| Nome brasileiro | 0 de 19 nomes reais do BJ reconhecidos | 13 de 19, usando como pista a obra que o Sonarr/Radarr pediu por código. Com a obra errada de propósito: 0 aceitos em 120. O resultado sempre vira pergunta |
| Simulação com a GPU ocupada | A comparação daquele momento se perdia | Tenta de novo após 90 s e após 5 min |
| Fama do grupo | Medida na biblioteca, valia como português confirmado | Vale só como "provável", que vira pergunta. Caso real: um episódio do ToonsHub dado como legendado, quando o nekoBT mostra versão do mesmo grupo sem português |
| Pedido específico | Dependia da frase livre | A IA anota o pedido antes de ordenar. Sem isso ela ignorou "versão do diretor" num dos casos simulados |

Nas 114 decisões reais só Dorohedoro S02E01 mudou, e agora coincide com a escolha da produção. Nos 47 casos simulados: 46 certos e 1 pergunta correta, nenhum errado; ponta a ponta 12 de 12. "Origem" (From) continua sem ser reconhecido: o modelo não conhece esse título. Pedir à IA o critério que pesou também foi testado e descartado, porque ela citava o errado.

## 25/12/2026: fase 1 ligada

Backup de Sonarr, Radarr e Prowlarr feito antes. Submodo Híbrido, IA só simulando, nenhuma obra no perfil do Curador. Conferido em seguida:

- RSS do Sonarr com 130 itens (136 antes; saem os animes vindos do BJ) e do Radarr com 33 (igual); nenhum aviso de saúde.
- Busca interativa de um filme no BJ: 22 resultados, títulos sem marca.
- Falta ver um download real passando por ele; o primeiro virá do uso normal.
- Corrigido logo após ligar: sem o perfil do Curador criado, a IA podia segurar por até 22 s uma busca no BJ com nome brasileiro. Agora ela nunca roda antes da resposta na fase 1.

## 25/12/2026: primeiro dia de simulação analisado

51 decisões, todas simuladas: 40 por regras (nada a baixar), 10 com candidato único e **1 da IA**. **A fase 2 continua não apta.**

- **Certas:** The Apothecary Diaries S03E10 (IA, trocou por versão com áudio em português) e Wild Heart S02E07 a E10 coincidem com o que o Sonarr baixou.
- **Errada e grave:** um Black Clover de 2023 foi dado como "Rascal Does Not Dream of a Knapsack Kid" e receberia esse título. Na fase 2 o Radarr poderia baixar 24 GB do filme errado. Causa: o nome alternativo russo "... (2023)" perdia as letras e virava só "2023". 24 dos 62 filmes tinham nomes assim ("2", "1", "i"). Corrigido com teste: nomes em outro alfabeto não entram mais na comparação.
- **Corrigido em 26/12:** a preferência "todos os animes" não valia para filme de anime no Radarr; o mesmo caso passou sem português e sem perguntar. Agora vale: é anime o filme com a palavra-chave `anime` do TMDb ou animação de idioma original japonês (11 dos 62). Filme sem gênero nem palavra-chave no TMDb não é reconhecido (1 caso: Sekirei).

As duas correções têm teste e passaram por revisão do Codex em 26/12. A revisão achou que a conversa do painel ainda reconhecia filme só pelo ano (corrigido). Foi recusada a sugestão de aproveitar a parte latina de nomes mistos: na biblioteca real ela traria de volta "part1", "3d" e "i". Preferências por filme e lições gravadas antes desta versão não são migradas; não havia nenhuma.

## 26/12/2026: simulação forçada de 10 obras

Busca manual (inclui o Nyaa, que a busca automática não consulta), com intervalos. Nenhuma obra trocada. A IA fez 5 escolhas: 4 boas e 1 discutível (Lioness S01: BluRay de 50,7 GB com 4 seeders no lugar de WEB-DL de 23,9 GB com 39).

Corrigido com teste e revisado pelo Codex:

- **Temporada:** a IA deu "Frieren S01" como especiais. Agora ela não contraria a temporada escrita no nome; "2nd Season S01" e "II S01" continuam valendo como a 2. `T01` também é lido.
- **Perguntas inúteis:** não pergunta mais o que não compensaria trocar. Demon Slayer, que já tem áudio em português, passou de 13 perguntas para 0.
- **Simulação pelo código da obra:** o BJ-Share não achava Jogos Vorazes nem Lioness pelo nome. Agora busca como o Sonarr/Radarr.

**Em aberto:**

- Frieren ainda gera uma pergunta por episódio avulso (16), mesmo com a temporada completa já aceita.
- O perfil tradicional não aceita 4K, então o Híbrido nunca o escolhe, embora a preferência geral o aceite.
