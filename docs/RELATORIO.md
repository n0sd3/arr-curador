# IA × motor tradicional

## Resultado

Os dois lados rodaram no Sonarr e no Radarr de teste de verdade, com os mesmos releases. O tradicional usou a cópia dos seus Custom Formats e do seu perfil 6.

| Grupo | Casos | Tradicional: certo / aceitável / nada / errado | Curador com IA | Curador sem a IA no fim (só regras) |
|---|---|---|---|---|
| Rodada 1, antes de qualquer ajuste | 26 | 20 / 4 / 2 / 0 | 23 / 1 / 1 / **1** | 25 / 0 / 1 / 0 |
| Segundo lote (escrito antes das correções, que miraram parte deles; primeira vez que rodou) | 15 | 8 / 1 / 2 / **4** | **15** / 0 / 0 / 0 | 9 / 1 / 0 / **5** |
| Mesmos 26, depois das correções | 26 | 20 / 4 / 2 / 0 | 25 / 1 / 0 / 0 | 26 / 0 / 0 / 0 |
| Casos difíceis usados para desenhar o motor | 6 | 0 / 0 / 5 / 1 | 5, e 1 virou pergunta | 5, e 1 virou pergunta |

- **certo**: o que a preferência pede. **aceitável**: defensável, não ideal. **nada**: havia opção boa e nada foi escolhido. **errado**: escolheu contra a preferência.
- **A estimativa limpa é a primeira linha:** motor sem ajuste em casos novos. O segundo lote é otimista; veja os vieses.

## O que isso quer dizer

- **Onde o Curador ganha com folga:** nomes que o Sonarr não reconhece (nomes brasileiros, "II S01", "T02E04", título sem ano), instrução escondida no nome e pedidos em texto.
- **Onde a IA em si faz diferença:** pedidos que nenhum peso expressa. "Quero a versão estendida", "evite o grupo RK", "prefiro a versão do diretor" e uma lição sua somam 4 dos 15 casos do segundo lote; tradicional e regras erraram os 4. No motor antigo, cada um exigiria um Custom Format novo.
- **Onde a IA não ajuda:** no pedido comum (dublado, HEVC, 1080p), as regras derivadas do seu texto acertam igual ou melhor. Nos 26 casos, a IA final ficou abaixo do gabarito em 1 e nunca acima.
- **Onde o tradicional já era bom:** 20 de 26. O seu perfil atual é bem ajustado.

## Erros da IA

| Caso | O que ela fez |
|---|---|
| `dual-em-ingles` (rodadas 2 e 3) | Disse que um DUAL japonês + inglês "inclui português", contra o fato informado de que não inclui. Escolheu o segundo melhor. Corrigido na rodada 4: a ficha passou a dizer se o DUAL tem português. |
| `hevc-mesmo-idioma` (rodada 1) | Chamou de baixa qualidade um HEVC de 1,3 GB por hora, contra a referência que estava no pedido. Corrigido: o código passou a dar essa conta pronta. |
| `dublado-morto` (rodada 1) | Pôs em primeiro um release com 0 seeders. Corrigido: o código recusa antes. |
| `sem-censura` (rodada 1) | Escolha certa, justificativa em parte falsa. |
| Conversa: "Prefira HEVC em tudo" | Ao reescrever a preferência geral, apagou sem avisar "não sacrifique qualidade excessivamente". Agora a tela mostra as frases que mudam ou saem antes de você aplicar. |
| Conversa: histórico | Repetiu uma resposta errada anterior em vez de olhar a biblioteca. Corrigido: as obras citadas vão junto da mensagem. |
| Primeiro teste, sem fatos prontos | Afirmou "áudio em português" em todos os títulos. Por isso os fatos vêm do código. |

**Consequência prática:** a justificativa escrita pela IA pode conter um fato errado. Na tela de decisão, confie nas colunas de áudio, legenda e tamanho, que vêm do código. O erro tem alcance limitado: ela só ordena quem já passou nas restrições.

Um caso é discutível: em `hevc-dual` a IA preferiu o H.264 porque o HEVC estava comprimido demais. O episódio tem 145 minutos e o arquivo 0,66 GB, então ela seguiu a medida; o meu gabarito pedia HEVC. Mantive "aceitável" para não mudar o gabarito depois do resultado.

Um erro da rodada 1 (`nome-brasileiro`) foi do meu código de numeração, não da IA, e foi corrigido.

## Custo

- 23 dos 47 casos usaram uma chamada de IA; os outros 24, nenhuma.
- Cada chamada somou de 1 a 6 segundos à busca, no modelo local que já estava em uso. Nenhum modelo foi trocado.
- Repetir a mesma comparação usa o cache.

## Ponta a ponta no ambiente de teste

Doze verificações, todas passaram na última execução (`scripts/ponta.py`):

- busca automática baixa e importa o legendado; repetir a busca não baixa de novo;
- o RSS troca pelo dublado quando ele aparece; depois disso, nenhum download novo;
- anime só em inglês não baixa, vira pergunta, e aprovado é baixado e importado;
- escolha manual diferente da IA vira lição;
- HTTP 429 no torrent não perde o release: a vigia reenvia e o Radarr importa (78 s no teste, com a vigia a cada 1 min; o normal é 20 min);
- modo híbrido registra a decisão; modo tradicional recebe títulos sem marca, baixa sozinho e a IA só simula.

A primeira execução achou dois defeitos, já corrigidos: o torrent falso era inválido para o Radarr, e uma recusa temporária do Radarr encerrava a vigia.

Na conferência final do ambiente apareceu mais um defeito, também corrigido: a primeira busca de uma obra recém-adicionada podia não baixar nada, porque o Curador ainda guardava "não é da biblioteca" para aquele título.

Outro só apareceu ao repetir o teste: se a simulação da IA terminasse depois do download, a comparação se perdia. Também corrigido, com teste automatizado.

**Limite confirmado:** o pacote "The Qwaser of Stigmata II S01" é baixado para a temporada certa, mas o Sonarr bloqueia o import por causa do nome da pasta. Na comparação ele conta como "certo", porque ali só se mede a escolha.

Na interface, testei no navegador (tela de celular): as seis abas, a conversa com proposta aplicada, a simulação e a correção de uma decisão, sem erros no console.

## Revisão de código

O Codex estava sem cota até 26/12, então a revisão foi feita por um subagente somente leitura, como prevê o `CLAUDE.md`. Ele apontou 20 itens. O mais grave foi reproduzido: um cabeçalho `Host` forjado abria a interface sem senha. Depois da correção, a mesma requisição recebe 401. Os demais foram conferidos no código e tratados; o que sobrou está em "Limites conhecidos" da [arquitetura](ARQUITETURA.md). A comparação foi repetida depois delas (rodada 3) e os 47 resultados não mudaram. Na rodada 4 medi de novo só os 23 casos que usam a IA, após a mudança na ficha; os outros 24 vêm da rodada 3. As correções passaram depois por uma segunda revisão, em [VALIDACAO.md](VALIDACAO.md).

## Vieses desta medição

- Eu escrevi os cenários, o gabarito e os pesos. Outra pessoa poderia julgar alguns casos de outro jeito.
- O segundo lote não é cego. Escrevi os casos antes das correções, e parte das correções mirou o que eles testam: numeração `T02E04`, ordem escondida em português (`injecao-pt`), release sem seeders (`troca-morta`), tamanho em palavras (`av1-magro`) e prioridade a pedidos específicos (os quatro de texto e lição).
- Quatro dos 15 testam pedidos em texto, terreno favorável à IA.
- Usei o perfil 6 para tudo; na produção, algumas séries usam o 7.
- A reputação inicial dos grupos veio do seu histórico.
- A coluna "só regras" é a nota calculada pelo Curador, não uma terceira busca.
- As buscas são simuladas: vídeos sintéticos e releases montados sobre nomes do seu histórico.

## Depois disto

A validação com indexadores reais, a segunda revisão e o veredito estão em [VALIDACAO.md](VALIDACAO.md). Na rodada 5, com as correções dela, os 47 resultados não mudaram e a ponta a ponta passou de novo (12 de 12).

## Não verificado

- Qualidade do aprendizado ao longo de semanas.
- Outros modelos, Ollama direto ou API paga. O protocolo é o mesmo, mas só o modelo local atual foi medido.
- Atualização do Sonarr/Radarr para uma versão futura.
