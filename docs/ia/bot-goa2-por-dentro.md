# Bot do GoA2 por dentro

> Documento vivo do trabalho de IA no fork ludoroo (branch `ludoroo-ai`): decisões, números e histórico. Fica no git; a página no claude.ai é só uma cópia opcional. Regra: toda decisão, número ou mudança importante entra aqui, com uma linha nova em "O que mudou".

O fork do ludoroo tem três bots que já jogam e um pipeline de treino que, até 29/11, nunca tinha rodado até o fim. Aqui está como cada peça pensa, o que ele já testou e o que mudamos na nossa máquina para o bot aprender.

## O que mudou

- **v62 · 04/12** — Geração g7 começou às 11h27, a pedido seu: partidas sem gabarito, para a previsão de quem ganha. É o mesmo bot da g6 (lê as cartas, 8 simulações por lance, 3v3, 3v3 e 2v2, LONG, 18 heróis), sem as 16 simulações por opção que eram 96% do tempo. Código `442c2ff`, com as otimizações da v59. Mac: 10 processos, seeds 700000+. PC: 15 processos, presos a 13 núcleos das 8h30 às 19h30 (`runs/scripts/day_cap.sh g7`), seeds 70000+. Partidas do Mac copiadas para `runs/gen1/g7/train` a cada 10 min. Ressalva já medida (v30): triplicar as partidas não melhorou a previsão de quem ganha. A diferença agora é o bot melhor, que lê as cartas, então o resultado das partidas reflete jogo melhor.
- **v61 · 04/12** — Geração g6 parada às 11h25, a pedido seu, com 293 partidas completas (PC 145, Mac 148), todas no PC em `runs/gen1/g6/train`. As partidas em andamento foram descartadas. A cópia automática do Mac e o limite de núcleos do dia foram desligados junto. As máquinas ficam livres até decidirmos o próximo passo.
- **v60 · 04/12** — Primeiro treino na g6 (`policy-exp-i`: `policy-exp-e` ajustada nas 255 partidas de treino da g6, mesma receita, 1.500 passos, ~14 passadas). Medido nas 29 partidas separadas da g6 (3.754 decisões com gabarito de 16 simulações). A rede antiga acerta a favorita do gabarito em 42,3%, a nova em 38,4% (acaso 33,8%). Nas próprias partidas de treino (14 delas, 2.077 decisões): antiga 41,2%, nova 40,4%. O erro das jogadas no treino ficou no nível do chute (1,112), e o acerto de quem ganha caiu de 72,2% para 68,0% nas separadas. A rede não aprendeu as jogadas nem com o gabarito melhor, e ainda piorou, porque ajustar a parte comum da rede em só 255 partidas estragou um pouco o que ela sabia. A rede antiga acerta o gabarito novo tanto quanto o antigo (42%), então o gabarito mais firme não ficou mais fácil de aprender. Pela tabela combinada antes do teste, isso cai em "igual": o gabarito não era o problema. Suspeito agora do que a rede enxerga de cada opção, ou do que ela tenta prever. O gabarito de 16 simulações custa 96% do tempo da g6 (v57).
- **v59 · 04/12** — Gabarito 14% mais rápido, sem mudar nada no resultado. Régua: as mesmas 2 decisões reais do gabarito (5 opções, 4 simulações por opção), código antigo e novo alternados, 2 rodadas cada: 55,7 s → 48,0 s, valores idênticos. As mudanças: (1) a busca de unidade convertia o id de texto a cada comparação; (2) a escolha de casa testa primeiro o alcance, só nas casas que cabem nele, e o alcance confere a distância antes da conexão; (3) sem efeito de barreira em jogo (Static Barrier, Spinning Blade), o obstáculo é só a casa; (4) as casas do tabuleiro, que não mudam, deixam de ser copiadas nos ensaios do motor e nas cópias da busca; (5) a regra de bolso calcula as posições inimigas uma vez por mão de cartas e por pergunta de ação, em vez de por carta ou opção; (6) as peças e ligações da "foto" da rede são montadas sem a validação completa quando não há o que validar além de números válidos, que continuam conferidos. Partidas da conferência idênticas e 5.614 testes passam. Ficou abaixo da minha estimativa de 1,5–2×: o tempo está espalhado, sem um gargalo único, e cada ajuste rende 2–5%. O que sobra de maior: copiar a partida nos ensaios do motor (~12%), montar a "foto" da rede (~15%) e a regra de bolso lendo o texto das cartas (~10%).
- **v58 · 04/12** — Onde o gabarito gasta o tempo. Medi 3 decisões reais do gabarito numa partida 3v3 da g6 (5, 5 e 7 opções, 16 simulações por opção, ~4–6 min cada com o medidor ligado). Quase tudo está nas 2 rodadas simuladas depois de cada opção, e não na rede. Partes, aproximadas (elas se sobrepõem): (1) o menu do motor conferindo se cada ação tem o que fazer, copiando a partida inteira a cada conferência, ~23%; (2) a escolha de casa ou alvo testando todas as casas do tabuleiro contra todos os filtros, ~25%; (3) a regra de bolso lendo cartas e posições para decidir as jogadas das simulações, ~35%; (4) a rede no fim de cada simulação, ~16%, quase todo em montar a "foto" (a conta da rede em si é ~1,5%). Sortear as cartas escondidas e chegar à decisão custa ~0,3%. Por isso juntar as avaliações da rede em lote, usar a placa de vídeo ou dividir o gabarito em mais processos não ajudaria. Os ganhos estão no motor e na regra de bolso, que são as mesmas peças das simulações do bot ao vivo. Otimizações que não mudam nenhum resultado dão gabaritos idênticos e podem entrar até no meio da g6, desde que conferidas.
- **v57 · 03/12** — Por que a g6 rende ~14 partidas por hora (as duas máquinas juntas) contra ~38 da g5p. No PC, a rodada 3v3 leva 13,1 min na g6 e 5,0 na g5p, e a 2v2, 6,4 e 2,1. Medido com a mesma partida 3v3 LONG (seed 990001), 2 rodadas, 1 processo, com a máquina cheia. Sem gabarito: 1,0 min. Gabarito de 4 simulações por opção: 6,8 min. Gabarito de 16: 24,6 min. O gabarito é 96% do tempo da g6, e a partida em si ficou rápida (0,5 min por rodada 3v3). A conta: em 1 de cada 4 decisões, até 8 opções × 16 simulações de 2 rodadas, contra 8 simulações numa decisão normal. Consequência: baixar a fração do gabarito dá mais partidas por hora (bom para a nota de quem ganha), mas o mesmo número de decisões com gabarito por hora. Para acelerar o ensino das jogadas, o caminho é deixar cada decisão com gabarito mais barata, por exemplo parando de simular as opções que já estão claramente atrás. Decidido com você (22h50): a g6 segue igual até o primeiro treino (~300 partidas). Se o gabarito melhor ensinar as jogadas, aí vale otimizá-lo antes de escalar.
- **v56 · 03/12** — Resultado da rede 2× mais larga (`policy-exp-h`: mesmas partidas e receita, do zero, 12.000 passos, ~4h15 na placa). A favorita dela bate com a do gabarito em 43,5% nas 14 partidas de treino e 43,5% nas 5 separadas. A rede atual dava 42,7% e 42,7% (acaso 34,3% e 34,6%). A diferença de 0,8 ponto cabe no ruído (±1,1). O erro das jogadas no treino ficou em 1,113 e o acerto de quem ganha em 66,4%, igual à `policy-exp-e`. O tamanho não é o limite: com o dobro da largura, ela aprende o mesmo, nem mais no treino, nem mais nas separadas. Junto com a v54 (treinar mais não ajuda) e a v48 (com 14 partidas ela decora), o que sobra é o gabarito antigo. A aposta fica na g6: o primeiro treino nela será com ~300 partidas, na rede de tamanho atual.
- **v55 · 03/12** — Confronto da leitura de cartas terminado. O bot que lê as cartas venceu 35 das 60 partidas 3v3 contra o que não lê (58%, faixa de 95%: 46–70%). Não dá para cravar que ficou melhor, mas dá para descartar que ficou pior, e era isso que precisava para gerar partidas com ele. O PC entrou na g6 às 17h47 com 15 processos. Em paralelo, na placa: teste da rede 2× mais larga (`policy-exp-h`, `runs/scripts/big_net_check.sh`). Mesmas partidas, divisão e receita da `policy-exp-e`/`g`, 12.000 passos do zero, porque um formato diferente não pode partir de uma rede-mãe. Com 3 camadas não coube nos 16 GB. Com 2 camadas também não, porque o passo junta os 8 pedaços numa leva só (v51). Novo `--merge-chunks N` no treino: passa no máximo N pedaços por vez e soma os gradientes, o que dá o mesmo passo, porque a perda é uma soma por pedaço. Com 3: pico de 12,4 GB, 1,2 s por passo, ~4 h.
- **v54 · 03/12** — Resultado do treino longo (`policy-exp-g`, mais 12.000 passos a partir da `policy-exp-e`, ~5 h na placa). A favorita da rede bate com a do gabarito em 42,5% nas 14 partidas de treino e 40,8% nas 5 separadas. A rede de partida dava 42,7% e 42,7% nas mesmas partidas. O erro das jogadas no treino quase não mexeu (1,109 → 1,096), e nas separadas piorou um pouco (1,120 → 1,125). Treinar mais nas partidas antigas não ajuda: nem decora o treino, nem melhora nas separadas. Com 14 partidas a rede decorava (v48), então o que falta nas 629 não é tempo de treino. O suspeito que sobra é o gabarito antigo, de 4 simulações por opção: a melhor jogada só se repetia 59% das vezes, e a diferença real entre opções era menor que o ruído (v38/v39). A g6 já gera com 16 simulações e sorteios pareados. O próximo teste é treinar nela. Se continuar travado, testar uma rede maior.
- **v53 · 03/12** — Geração g6 começou às 16h30 no Mac (código `76455d5`; 1.000 partidas, 10 processos, seeds 600000+). São as primeiras partidas com o bot que lê as cartas e o motor mais rápido. O gabarito tem 16 simulações por opção, com os mesmos sorteios para todas e β 10 (medido na v39: a melhor jogada se repete 64%, contra 59% com 4), em 25% das decisões. Professor: `all-g3-aux`, o mesmo da g5p, para mudar uma coisa de cada vez. O PC entra sozinho com 15 processos quando o confronto das cartas e o treino longo acabarem (`runs/scripts/night_g6.sh`, seeds 6000+). As partidas do Mac vêm para `runs/gen1/g6/train` a cada 10 min. O gabarito de 16 simulações custa ~4× o de 4, mesmo com o motor 1,9× mais rápido, então saem bem menos partidas por hora que na g5p. Em troca, cada linha de gabarito vale mais. Disco do Mac: 23 GB livres; liberado para 42 GB apagando lá as cópias das gerações antigas (todas conferidas uma a uma no PC) e o Python 3.11 aposentado.
- **v52 · 03/12** — `pytest-xdist` instalado: a bateria completa cai de 32 min para ~4,5 min com `-n 14 --dist worksteal`; o piso é o teste mais lento, ~2,5 min. Item 4 da v50, parte da regra de bolso: ela recalculava as posições inimigas (com a checagem de imunidade) para cada casa de uma mesma escolha. Agora calcula uma vez por pergunta pendente: de 0,153 para 0,051 s por simulação. A simulação 3v3 fica em 0,56 s com a nota de bolso e 0,81 s com a rede (eram 1,09 e 1,52 de manhã: 1,9×). Partidas da conferência idênticas; 5.614 testes passam. A outra parte (montar a "foto" para a rede, ~0,1 s por avaliação, ~3.700 ligações validadas uma a uma) mexe no formato que também gera os dados de treino e ficou para depois.
- **v51 · 03/12** — Itens 1 a 3 da v50 feitos. (1) A checagem de progresso só serializa o estado quando uma chave barata (fase, rodada, posições, tamanho das mãos) se repete: de 3.603 serializações em 24 simulações para 309; um laço de verdade é pego um ciclo depois. (2) Copiar uma carta não copia mais os dois dicionários que nunca mudam depois de criada: a cópia do estado cai de 2,7 para 1,4 ms. Com os dois, a simulação 3v3 vai de 1,09 para 0,64 s (1,7×) com a nota de bolso e de 1,52 para 1,03 s (1,5×) com a rede. As mesmas 5 partidas, com as mesmas seeds, saem idênticas com a cópia antiga e a nova (`runs/scripts/engine_parity.py`). (3) No treino, os 8 pacotes de cada passo viram 2 passadas na placa (jogadas e avaliação), cada linha com o mesmo peso de antes: o passo cai de 1,73 para 0,96 s (1,8×), e o gradiente sai igual até o arredondamento (`runs/scripts/merge_grad_check.py`, diferença 1e-6). Preparar o passo seguinte durante o cálculo deu só 2%, e ficou de fora. Bateria completa: 5.614 testes passam.
- **v50 · 03/12** — Onde vai o tempo hoje, medido sem o profiler (3v3 da 10ª partida, R3, 24 simulações, 1 núcleo com o PC ocupado). Cada simulação custa 1,09 s com a nota de bolso no fim e 1,52 s com a rede (o dobro do medido em 28/11, por causa da leitura das cartas e dos ensaios do motor). Sem a checagem de progresso ela cai para 0,86 s (−21%). Sem os ensaios do motor ("essa ação tem alvo?"), para 0,81 s (−26%; só como teto, porque os ensaios são necessários). Sem os dois, 0,48 s. A checagem de progresso serializa o estado inteiro em JSON umas 150 vezes por simulação (~1,5 ms cada) só para pegar laços infinitos. Os ensaios copiam o estado inteiro umas 80 vezes por simulação (~2,7 ms cada, quase tudo nas cartas dos heróis). A rede no fim soma +0,43 s. No treino, a placa de vídeo fica ~85% parada: cada passo roda 8 lotes pequenos, um de cada vez, com milhares de operações miúdas. Propostas, por ordem: (1) checagem de progresso barata, só vira cara quando algo se repete, −20%; (2) cópia do estado mais leve nos ensaios, −15% a −20%; (3) treino com os 8 lotes juntos, 2× a 4× mais rápido; (4) cache das posições inimigas na heurística e codificação da rede mais leve, −5% a −10% cada. Toda mudança no motor se confere como em 28/11: a mesma partida, com a mesma seed, tem que sair idêntica.
- **v49 · 03/12** — Trava dos bots ao vivo apertada de 2 para 3 desvios (`PROD_EVIDENCE_Z`), a seu pedido. A sorte sozinha passava em ~2% a 5% das comparações sem diferença real e virou ~0,1%. Custo: a busca só contraria a regra de bolso quando ganha com folga grande. Vale para o servidor e o confronto; o gerador de partidas e o gabarito continuam sem trava. O confronto da leitura das cartas, que já estava rodando, segue com a trava antiga nos dois lados.
- **v48 · 03/12** — Teste das 14 partidas (`policy-exp-f`, ~120 passadas cada): a rede decora. A favorita dela bate com a do gabarito em 69,6% nas partidas de treino (acaso 34,3%), e o erro das jogadas cai de 1,12 para 0,85. Nas partidas separadas fica no acaso (35,7%, acaso 34,6%): o que ela decora de 14 partidas não serve para outras. Então a rede enxerga o bastante para diferenciar as opções. Nas 629 partidas o problema é outro: em 4.000 passos (~14 passadas) ela nem começou a decorar (42,7% no treino e nas separadas). Teste seguinte, rodando (`policy-exp-g`, `runs/scripts/long_fit_check.sh`): mais 12.000 passos a partir da `policy-exp-e`. Se treino e separadas subirem juntos, falta treinar mais. Se só o treino subir, faltam partidas ou o gabarito é ruído demais (a melhor jogada dele só se repete 64% das vezes).
- **v47 · 03/12** — Os três turnos parados da 10ª partida (Smoke Bomb do Min, Prepare Spells do Gydion, Claim Dominance do Wuk) refeitos com a busca do servidor, 8 vezes cada (`why_hold_par.py`). Nas 24 repetições o bot usou a carta. Em todas, a nota de usar e a de segurar empataram (diferença média +0,03 a favor de segurar, dentro do ruído). A causa é a trava de 2 desvios, não a busca: a busca não enxerga valor nessas habilidades dentro de 2 rodadas, e a trava deixa passar por sorte uns 2% a 5% das comparações sem diferença real (mais quando há várias alternativas, como o Wuk com 3). Duas repetições chegaram a 1,8 e 1,95 desvios. Com ~100 decisões por bot, dá os 3 a 5 turnos parados por partida que se viu. A média das sub-escolhas (onde pôr o token) não explica: a Smoke Bomb empatou com segurar. A trava só vale nos bots ao vivo e no confronto; o gerador de partidas e o gabarito não a usam, então isso não contamina o treino.
- **v46 · 03/12** — Teste "a rede consegue decorar o gabarito?" (`policy-exp-e`): as mesmas 629 partidas com gabarito, treinando quase só jogadas (75% dos lotes, ~14 passadas, gabarito afiado ^4, 4.000 passos). A favorita da rede bate com a do gabarito em 42,7% nas partidas de treino e 42,7% nas separadas (acaso 34,3% e 34,6%; a `policy-exp-d` dava 43,5%). O erro das jogadas no treino quase não caiu (1,123 → 1,109). A rede nem decora o que já viu, e treino igual a separadas quer dizer que não é falta de partidas. Ou ela não consegue distinguir as opções (o que enxerga, ou como é montada), ou o gabarito é ruído demais para decorar. Próximo teste, rodando (`policy-exp-f`): só 14 partidas, repetidas ~120 vezes. Se nem assim ela decorar, o problema é a rede ou o que ela vê.
- **v45 · 03/12** — Décima partida (`e0c5bcd33d9f`, você de Ursafar, mesmos heróis da `ab482f6d7775`), a primeira com os bots lendo as cartas nas simulações. Vermelho ganhou na R6T1 por vidas: azul 8 → 0, vermelho 8 → 2. Sua impressão: "uma diferença absurda na qualidade das jogadas", e os bots ainda sem estratégia. O Min foi o melhor bot, com 4 abates (Ursafar 2×, Gydion 2×). Nenhuma ação fantasma apareceu. O erro novo que se repete: 5 turnos parados com ação útil disponível. Três vezes "segurar" no lugar de habilidades de efeito sutil (Smoke Bomb do Min na R2T2, Prepare Spells do Gydion na R3T3, Claim Dominance do Wuk na R4T3), e duas vezes "andar" para a mesma casa (Tigerclaw na R4T2, com ataque disponível; Wuk na R4T4). Nos cinco, a regra de bolso preferia agir, e a busca contrariou com folga (trava de 2 desvios). Hipótese a testar: a busca avalia a habilidade pela média das escolhas que ela pede (onde pôr o token, qual alvo), e as escolhas ruins testadas puxam a média para baixo, enquanto "segurar" não pede escolha nenhuma.
- **v44 · 03/12** — Nomes, para não confundir. **Bot de referência** (antes chamado aqui de "bot de hoje"): a busca ISMCTS com a regra de bolso escolhendo o que olhar e jogando dentro das simulações, e nota de material no fim; é a régua dos confrontos. **Bot híbrido**: o mesmo, com a rede dando a nota no fim de cada simulação; é o que joga no servidor desde 02/12. **A rede**: o programa treinado com as partidas, que olha o tabuleiro e dá duas respostas: a chance de vitória (acerta quem ganha em ~70%) e quais jogadas parecem boas (ainda fraca: 43,5% contra 34,6% do chute). Medido também: nas três últimas partidas contra você, os bots jogaram a carta da regra de bolso em 83% das escolhas (211 de 253).
- **v43 · 03/12** — Correção na raiz, passo 2: dentro das simulações, a nota rápida agora lê o texto da carta passo a passo na posição de verdade, do mesmo jeito que o menu do jogo confere se uma ação tem o que fazer, mas sem copiar a partida (`c6ecb50`). Cada modo de "escolha um" é lido separado (Tree Slam, Throwing Axe, Reload!). A carta de escola de magia do Gydion só conta se houver feitiço preparado com algo a fazer, e um feitiço de ataque com alvo vale como ataque. A cópia da Reload! é lida como a carta copiada. Um ataque depois de "você pode andar" (Combat Reflexes, Mad Dash) só vale se houver inimigo atacável ao alcance do movimento. A escolha de alvo agora sabe que é um ataque, e por isso respeita a imunidade. Corrigido também no motor: com o livro de magias vazio (primeira rodada do Gydion), o jogo oferecia a habilidade de magia, que não fazia nada; agora não oferece, e respostas gravadas continuam valendo. Auditoria nas mesmas 10 partidas (1.622 escolhas): cartas jogadas com erro caíram de 120 para 7. Três delas são o Combat Reflexes de propósito: o jogo oferece o ataque, mas o único inimigo perto é imune, e o bot não conta como ataque. O preço é a nota rápida ficar ~1,4× mais lenta (0,6 → 0,8 ms por carta). O Mac recebeu as regras novas. O confronto "lê as cartas × não lê" recomeçou com este código. Não mexi no valor das habilidades (toda habilidade vale 6): é estilo de jogo, que fica para a busca e a rede aprenderem, não para regra de bolso.
- **v42 · 03/12** — Correção na raiz, passo 1. A geração de partidas foi parada, aqui e no Mac: não adianta gerar partidas com um bot que não lê as cartas. Na decisão de verdade, a nota agora pergunta ao próprio menu do jogo o que cada carta pode fazer, ensaiando numa cópia da partida (cerca de 15 ms por carta, `de92ef8`); a busca usa essa nota só na raiz. Dentro das simulações, onde isso seria caro demais, uma conferência barata pergunta à primeira escolha da carta se há algo a escolher, sem copiar a partida (`c9e10f1`). Auditoria refeita nas mesmas 10 partidas: 0 erro nas decisões de verdade (antes, 12,5% das cartas jogadas). Nas simulações, as habilidades fantasmas caíram de 8,8% para 3,9% das cartas, e as cartas jogadas com erro de 12,5% para 7,4%. O que sobra são cartas de "escolha um" (Tree Slam, Throwing Axe), feitiços do Gydion e ataques que exigem andar antes (Combat Reflexes). Confronto em andamento: o bot que lê as cartas contra o mesmo bot sem isso (`gen1_arena --mode cards`, 3v3, 10 s por lance, 30 pares).
- **v41 · 03/12** — Auditoria das cartas, sugerida por você: em cada escolha de carta das 10 partidas gravadas mais recentes (1.578 escolhas, 5.466 cartas na mão), comparei o que a nota rápida acha que cada carta pode fazer com o que o motor deixaria fazer naquela posição. Em 11,5% das cartas a nota erra: 8,7% são habilidades que ela acha possíveis e o motor não deixa (Suppress, feitiços do Gydion, Swoop In, Siren's Call, Gifts of Nature, Toss Away), 2,1% ataques que existem e ela não vê (Combat Reflexes, Throwing Axe, Mad Dash) e 0,7% ataques fantasmas (Tree Slam). Em 198 das 1.578 escolhas (12,5%), a carta jogada tinha esse erro. Além disso, a nota não sabe o que a habilidade faz: toda habilidade vale 6. Essa nota decide a carta quando a busca não tem certeza e também joga por todos os heróis dentro das simulações. Os erros vistos nas partidas (Tree Slam, Reload!, Snipe, Blink Strike) são todos esse mesmo problema. Copiar o jogo para perguntar ao motor custa 4,8 ms, contra 0,47 ms da nota por carta.
- **v40 · 03/12** — Partida com o Ursafar (`ab482f6d7775`), R4T1: o Tigerclaw jogou a Blink Strike sem alvo válido e "andou" para a mesma casa. A carta exige uma casa livre atrás do inimigo, e atrás do Wuk havia terreno. A nota rápida só conferia as regras de mira do próprio ataque e não as do primeiro passo da carta, que é onde a Blink Strike escolhe o alvo. Por isso dava 19 a ela, contra 17 da Combat Reflexes, que tinha alvo. Agora confere também essa escolha: a Blink Strike vai a 5 e o bot ficaria com a Combat Reflexes.
- **v39 · 03/12** — Professor com 16 simulações por opção, em vez de 4, com os mesmos sorteios para todas as opções. A melhor jogada se repete em 64% das vezes, contra 59% (acaso 35%). O ruído por opção cai de 0,095 para 0,051, abaixo da diferença real entre opções (0,063). O melhor β passa de 5 para 10, e o gabarito fica 3,5 vezes mais informativo que o chute. Custa 5,5 vezes mais (192 s contra 35 s por decisão). Nas próprias partidas de treino, a rede da noite acerta 42,2% (nas separadas, 43,5%; a rede-mãe, 40,6%). Ela não acerta nem o que viu, então o gargalo é como a rede aprende com esse gabarito, não só o gabarito. O teste de "decorar" (`policy-exp-e`) ficou para depois: o driver da NVIDIA foi atualizado pelo sistema às 00:29, e a placa só volta depois de reiniciar o PC.
- **v38 · 02/12** — Retreino das jogadas com 629 partidas com gabarito, 3 vezes mais que de manhã (`policy-exp-d`, mesma receita, 3.000 passos). A rede acerta a jogada favorita do gabarito em 43,5% das 2.069 decisões separadas, contra 42,8% e 43,6% das redes da manhã (acaso 34,6%). A diferença cabe no ruído (±1,1 ponto), e o erro nas jogadas separadas não mudou (1,1188 contra 1,1189). Triplicar as partidas não ajudou, então o limite não é a quantidade. O suspeito principal é o gabarito ruidoso: com 4 simulações por opção, o ruído de cada nota (0,095) é maior que a diferença real entre as opções (0,078).
- **v37 · 02/12** — Regra confirmada por você: quem avança até um inimigo para agir sobre ele só pode parar ao lado de um inimigo que essa ação alcance, e isso depende da imunidade. Vale para os avanços do Brogan (Mad Dash, Bullrush, Furious Charge: ataques), o empurrão depois do ataque do Garrus (Blunt Force, Send Flying) e os avanços do Cutter que fazem descartar (Brace for Impact, Ramming Speed, Crashland: habilidades). Lacaio pesado protegido e herói imune a toda ação inimiga nunca servem de destino. Herói imune só a ataques (Tigerclaw depois da Blend Into Shadows) não serve para Brogan e Garrus, mas serve para o Cutter. Vale para partidas criadas a partir de agora (versão de regras 12, `0d262f7` e seguinte); as antigas mantêm a regra anterior, para replay e rewind. É o contrário do que a auditoria do projeto original decidiu (§1.4, "presença conta unidade imune"); você já conversou com o Pedro.
- **v36 · 02/12** — Nona partida (`463973bfcabd`): o vermelho ganhou no R4T1 por push até a base azul, com 8 vidas contra 7. No R3 a briga foi na praia azul, mas os três heróis azuis ficaram no meio, e no fim do round sobrou só o lacaio pesado azul. Duas correções (`8340c08`, `5baaca5`): a Reload! deixou de oferecer ataque quando a carta copiada não tem alvo, e a nota rápida dos bots passou a conferir a mira de cada carta (o Snipe só acerta a exatamente 4 casas e em linha reta) e a dar à Reload! a nota do ataque que ela repete. Sem custo de velocidade.
- **v35 · 02/12** — Oitava partida (`a2ba34c5f9d7`), a primeira contra bots com a rede no fim de cada simulação (servidor com `GOA2_HYBRID_VALUE_MODEL`). Dos 12 pontos que você levantou, 2 eram erro de regra e foram corrigidos: bots que se aproximavam de lacaio pesado imune, e a viagem rápida oferecida pelo menu de magias sem destino seguro. O rewind que travava na decisão 338 também foi consertado. Os pontos de estratégia (dividir para conquistar, economia da carta vermelha, noção de perigo) ficam para o aprendizado.
- **v34 · 02/12** — Primeiros treinos de jogadas com o gabarito novo (~200 partidas da g5p). A rede passou a acertar a jogada favorita do gabarito em 43,6% das decisões separadas: o acaso dá 34,6% e a rede antes do treino dava 39,2%. É um começo, cerca de um terço do caminho até o teto de ~59%, e o limite agora é a quantidade de partidas. A rede com 6.164 partidas (g0 a g4) não superou a de 2.103: 69,8% contra 70,3%.
- **v33 · 02/12** — A nota com pesos tirados das partidas empatou com o bot de hoje: 30 de 60. Ela volta à wave depois de levar push (1,1 casa contra 1,95), mas não ganha mais; fica tudo como está. Gabarito de jogadas pronto: em 1 de cada 4 decisões com 2 a 8 opções, a busca cara dá nota a cada opção, e o gabarito sai dessas notas. Medido testando cada posição duas vezes: com sorteios separados por opção, a melhor jogada se repete em 43% das vezes (acaso 34%). Com as opções testadas nos mesmos sorteios, se repete em 59% (acaso 35%). A geração g5p, com o gabarito pareado, roda aqui (13 núcleos) e no Mac (10).
- **v32 · 01/12** — Caso curioso da quinta partida: na R3T2 o Tigerclaw envenenou o próprio aliado Gydion. A carta diz "um herói no alcance", e só os dois aliados estavam ao alcance. Decisão do Jonathan: não interferir, porque a jogada é legal e tem usos. A página ganhou gráficos de evolução: partidas, acerto da rede e confrontos.
- **v31 · 01/12** — Tarefas extras testadas: a rede treinada também para prever o que muda até a próxima rodada (vidas, moedas, lacaios e zona da wave) acerta quem ganha em 70,3% das mesmas 140 partidas, contra 68,8% sem elas, e o erro da probabilidade cai de 0,550 para 0,540. O ganho é pequeno, mas veio de graça: a cabeça extra só existe no treino. Decidido: as tarefas extras ficam ligadas por padrão.
- **v30 · 01/12** — Na sétima partida, os bots esqueceram a wave: no round 4 ela estava a um push da base vermelha e os seis heróis brigavam no meio, a 3–8 casas dela. A causa: a nota do bot de hoje conta vidas, ouro e lacaios, mas não onde a wave está. Medido nas partidas de treino: uma zona de wave vale ~1,8 vida, um lacaio ~0,4. Com esses pesos, a nota acerta 70,2% em vez de 65,6%. Teste desta noite: nota nova contra o bot de hoje, 60 partidas. Isso revê a decisão de 30/11 de não pôr a lane na nota, com uma diferença: o peso agora sai das partidas, não é escolhido por nós. A troca só acontece se o teste ganhar e o Jonathan concordar. Corrigidos mais 4 turnos perdidos no "escolha um" (Tree Slam do Wuk): quando nenhuma opção tem alvo, o ataque nem é oferecido. O vermelho ganhou a partida na R7, por eliminação.
- **v29 · 01/12** — Corrigido um erro claro: nas cartas de "escolha um" (65 escolhas, 25 heróis), o bot pegava sempre a última opção, mesmo quando ela não fazia nada. O motor agora não oferece a opção sem alvo, e a regra de bolso não prefere nenhuma. A geração das duas máquinas e o servidor já rodam a versão corrigida (`2e5a2da`). Tarefas extras (estilo KataGo) prontas, em teste.
- **v28 · 01/12** — Decidido: gerar com 8 simulações por lance em vez de 32. A g4 sai 2,7× mais rápida, com partidas praticamente iguais e mais curtas (~10 rodadas em vez de 13). Plano a seguir, tirado do KataGo e do Gumbel AlphaZero: tarefas extras para a rede e meta de jogadas a partir das notas das jogadas.
- **v27 · 01/12** — Rede com 2.103 partidas (g0 a g3): acerta 68,8% nas mesmas 140, e o erro da probabilidade caiu de 0,599 para 0,550. Mais partidas melhoram a nota de quem ganha; as jogadas seguem paradas.
- **v26 · 01/12** — Achada a causa de a rede não aprender jogadas: na busca usada para gerar as partidas, a conta de material dá a mesma nota para todas as jogadas, então as visitas saem quase iguais. Mais simulações não resolvem: com 32, 64 ou 128 a jogada favorita fica sempre com ~50% das visitas, e explorar menos também não muda. Com 32 simulações, a geração joga o mesmo que a regra de bolso em 86% dos lances.
- **v25 · 01/12** — Confronto híbrido: a rede de 982 partidas, avaliando o fim de cada simulação de 2 rodadas, empatou com o bot de hoje (31 de 60, 52%). É o primeiro resultado da rede que não perde: antes, o melhor era 27%. Ainda não é vitória, que pede 38 de 60.
- **v24 · 30/11** — Toda partida de confronto agora vira replay, que dá para assistir lance a lance no visualizador do jogo (`/replay/<id>`). A página de acompanhamento tem um link "ver" em cada partida. O confronto da noite recomeçou às 20h11 já gravando.
- **v23 · 30/11** — Curva de aprendizado: com metade das partidas a rede acerta 63,5%, com todas 67,6%, mas o erro da probabilidade não melhorou e as jogadas ficaram iguais. Mais partidas ajudam pouco na avaliação e nada nas jogadas; o próximo ganho deve vir de mais simulações por lance.
- **v22 · 30/11** — Rede com 982 partidas (g0+g1+g2): acerta quem ganha em 67,6% de 140 partidas fora do treino. A rede com metade das partidas teve que recomeçar, porque estava sendo medida em outras partidas; agora todo treino grava a lista das que usou. Noite automática: confronto híbrido 3v3 com 10 s por lance contra o bot de hoje.
- **v21 · 30/11** — Corrigido: o Mac já roda no Python 3.14 (~54 partidas por hora, contra ~49 no 3.11); a página dava a entender que ainda era 3.11.
- **v20 · 30/11** — Decidido: um modelo só para todos os heróis; herói que ficar fraco ganha mais partidas de treino, não modelo próprio. Nova geração g3 com 18 heróis: os 11 de antes mais os de 1 e 2 estrelas (Arien, Dodger, Sabina, Bain, Rowenna, Ursafar, Whisper). A Cordelia ficou de fora por ser heroína de playtest, que o formato de treino não cobre.
- **v19 · 30/11** — Página de acompanhamento na rede de casa (porta 8030 deste PC): partidas por geração e por hora, o que está rodando, carga, redes treinadas, confrontos e alertas quando algo para.
- **v18 · 30/11** — A branch passa a ser publicada no nosso fork (`jonathangoncalves/goa2-backend`, branch `ludoroo-ai`), e o `main` do fork foi igualado ao upstream. De dia, 13 dos 16 núcleos ficam para o bot. Curva de aprendizado (metade × todas as 982 partidas, conferida em 140) rodando na GPU.
- **v17 · 30/11** — A documentação passa a viver no git (`docs/ia/`); a página no claude.ai fica opcional. Quinta partida (Wasp): o vermelho ganhou por push com 3 vidas contra 6, e os bots dos dois times iam sempre no herói. Decisão: herói e lacaio valem o mesmo na escolha de alvo, e o push fica para a rede aprender. Caso da Misa (R5T3): a conta estava certa e o lance era apertado, então nada de regra nova. Arena híbrida pronta. Ritmo real no Python 3.14: ~98 partidas por hora nas duas máquinas.
- **v16 · 30/11** — Primeira volta do aprendizado: 522 partidas (g0 e g1), a rede acerta quem ganha em ~64%, mas perdeu do bot de hoje (1 de 60 guiando tudo; 8 de 30 só avaliando). O Mac entrou na geração de partidas. Python 3.14: ~1,5× mais rápido, mesma partida, já migrado. O cabo de rede estava a 10 Mbit/s.
- **v15 · 29/11** — Terceira e quarta partidas: corrigidos o "repetir?" da Cleave sem alvo, a Wasp parada na base e o Swift que não renascia; a viagem rápida virou dica fraca do bot ao vivo. Fim dos ajustes à mão. A rede pequena perdeu feio avaliando logo após a jogada (11 de 60). O treino Gen1 agora grava tensores compactos e treina na GPU; a primeira geração (g0) está rodando. Bateria de testes: de 42 para 3,7 minutos.
- **v14 · 29/11** — Noite de trabalho sozinho: o motor deixou de oferecer ataque ou magia sem alvo; o treino do ludoroo se mostrou lento demais para uma noite; um experimento com uma rede de avaliação pequena, treinada em 15 mil partidas, prevê melhor quem ganha, mas empatou 51 a 49 contra o bot de hoje. Novo confronto rodando.
- **v13 · 29/11** — Interação 2, parte 2, pela segunda partida: os bots iam para a base inimiga e ficavam dançando lá; agora a posição conta distância até a zona de batalha. O bot ao vivo ganhou dicas fracas (avançar longe da luta, guardar carta de ataque) e as prateadas de abertura de Gydion, Snorri, Ignatia e Silverarrow; o treino fica sem elas. Gabarito com 9 casos: 85% no bot ao vivo.
- **v12 · 28/11** — Interação 2, parte 1: no empate do mesmo time, decidem os empatados. A heurística perdeu as regras de estilo (dourada pela iniciativa, andar acima de qualquer habilidade) e ficou com as de erro (ataque sem alvo, defesa com a menor carta que segura). A busca só contraria a heurística com evidência. Novo gabarito de jogadas de especialista: de 17% para 44%.
- **v11 · 28/11** — GPU no roteiro, assim que o ganho dela for considerável: treino na placa quando os dados estiverem em tensores (testando uma rede maior), depois a rede dentro da busca avaliando tabuleiros em lote.
- **v10 · 28/11** — Interação 1 feita: motor 2,2× mais rápido num núcleo (mesma partida, lance por lance) e cada decisão pensada em vários processos ao mesmo tempo. Com 5 s por decisão, o 3v3 foi de 3 para 76 simulações e o 2v2 de 6 para 75. Servidor de teste reiniciado com 14 núcleos.
- **v9 · 28/11** — Roteiro combinado: bot jogável em 3 interações (busca mais rápida e em vários núcleos, depois ajustes com o seu feedback), aprendizado em seguida. Estado compacto do motor adiado.
- **v8 · 28/11** — Piloto parado antes da preparação. Diagnóstico: cada decisão grava uma foto do tabuleiro de ~740 KB em texto, que depois é relida umas 6 vezes num núcleo só. Plano: gravar tensores compactos já no processo que jogou.
- **v7 · 28/11** — Upstream trazido para a branch. Travamento das minas da Min corrigido. Partidas que falham são puladas em vez de derrubar a rodada. Piloto de 16 partidas LONG rodando durante a noite. Novo gargalo: preparar os dados para o treino.
- **v6 · 28/11** — Gerador de partidas em paralelo pronto (passo 2). O primeiro teste achou um travamento da busca com as minas da Min. Custo do 2v2 e do 3v3 com 32 simulações.
- **v5 · 28/11** — Treino em 2v2 e 3v3 com heróis sorteados de um pool tirado do Guardzin, nada de 1v1 ou confronto fixo. Custo de uma rodada medido em cada formato.
- **v4 · 28/11** — Bot ao vivo passa a pensar 5 s por decisão (antes 2 s; máximo agora 15 s). Passo 4 do plano atualizado com o que sobrou no profiler. Este histórico.
- **v3 · 28/11** — Resultado do profiler e duas otimizações no motor (2,1–2,2× mais rápido, mesma partida). Quantas simulações o bot faz de verdade. RAM por partida.
- **v2 · 28/11** — Decisões: treinar e medir sempre em LONG; sinal de aprendizado em duas etapas.
- **v1 · 28/11** — Primeira versão: como os bots pensam, ciclo de treino, gerações do ludoroo, plano para acelerar.

## Roteiro

Primeiro um bot que pareça pensar, depois um bot que aprende. Antes da interação 1, no 3v3, cada simulação custava mais de 1 segundo: com 5 s por decisão o bot fazia só 3 simulações e na prática jogava a heurística com ruído. Agora faz umas 76.

| Etapa | O que entra | Resultado esperado |
|---|---|---|
| Interação 1 | Simulação mais rápida no motor, sem mudar nenhum resultado: coordenadas sem revalidar, clonar o estado sem copiar as 572 casas, conferir progresso sem serializar o jogo inteiro. Busca de cada decisão em vários núcleos ao mesmo tempo. | **Feito em 28/11.** 3v3: de 3 para 76 simulações por decisão. 2v2: de 6 para 75 com 7 núcleos. Ficou abaixo dos 100 a 300 estimados para o 3v3; veja a tabela abaixo. |
| Interações 2–3 | Você joga 2v2 e 3v3 contra o bot e aponta as jogadas ruins; ajuste da heurística, do tempo e de quanto ele olha à frente. | Bot minimamente jogável. **Parte 1 feita em 28/11:** a primeira partida mostrou todos abrindo com a dourada e o empate do time decidido por quem não estava empatado; ambos corrigidos. A medição mostrou que nas jogadas calmas a busca escolhia no ruído; agora ela só contraria a heurística com evidência. Coisas como a prateada do Gydion na R1T1 só a rede treinada vai enxergar. **Feito em 29/11:** depois da quarta partida, os erros que sobraram ficam para o bot descobrir treinando. |
| Depois | Dados em tensores compactos gravados por quem jogou, loop automático gerar → treinar → arena, uma geração por noite. | Bot que aprende. **Em andamento desde 29/11:** o formato compacto e o treino na GPU estão prontos; g0 e g1 viraram rede (ainda perde do bot de hoje) e a g2 está jogando. O loop automático ainda não existe; cada passo é um comando. Prazo incerto: semanas para superar a busca bem afinada. |
| GPU, assim que compensar | Entra em dois momentos, nesta ordem. Primeiro o treino da rede na placa, logo que os dados estiverem em tensores, testando uma rede maior que a atual (camadas de 32 e 64, 2 de profundidade). Depois, a rede dentro da busca: os tabuleiros pedidos por todos os processos de busca e partidas paralelas vão juntos, numa chamada só à placa. | **Treino na placa feito em 29/11:** um lote de 64 decisões leva 80 ms na GPU e 300 ms na CPU. A rede maior só fica se ganhar da menor na arena. Depois vem o ganho grande: a simulação para de jogar duas rodadas com a heurística e passa a perguntar à rede quem está ganhando. |

### Noite de 28 para 29/11

**Regra do motor:** ataque ou habilidade cujo primeiro passo obrigatório não tem nenhuma opção (sem alvo) não aparece mais no menu. Para saber, o motor ensaia a escolha numa cópia do jogo até a primeira decisão. Vale também para as magias do Gydion: magia de ataque sem alvo não pode ser lançada, e antes ela era gasta sem fazer nada.

**Treino do ludoroo:** uma partida 2v2 LONG leva uns 12 minutos para ser jogada e cerca de 1 hora para ser validada no fim, porque a gravação passa de 6 GB de texto. Numa noite não dá para treinar nada assim; o conserto é o formato compacto que está no roteiro.

**Experimento, uma rede de avaliação pequena:** cada situação vira 106 números públicos (vidas, moedas, níveis, minions na zona de batalha, distância de cada herói até ela, cartas na mão). A heurística jogou 15 mil partidas contra si mesma em 85 minutos, e uma rede pequena treinada na GPU aprendeu a prever o vencedor.

| Medida | Rede | Conta de material de hoje |
|---|---|---|
| Acerta o vencedor, 1.500 partidas fora do treino | 65,6% | 63,1% |
| Erro da previsão (log-loss, menor é melhor; chute = 0,693) | 0,596 | 0,620 |
| Confronto 2v2, a rede no fim de cada simulação de 2 rodadas: 100 partidas em pares, com lados trocados | 51 vitórias | 49 |
| Confronto 2v2, a rede logo após cada jogada, no lugar das 2 rodadas, 3 s por decisão para os dois: 60 partidas | 11 vitórias (18%) | 49 |

A rede prevê um pouco melhor, mas no lugar em que entrou não mudou a jogada: depois de 2 rodadas jogadas pela heurística, as situações ficam parecidas qualquer que tenha sido a escolha. Logo após cada jogada ela perdeu feio (18%, intervalo de 11% a 30%), mesmo com a busca fazendo muito mais simulações. Conclusão: 106 números são pouco para avaliar uma posição sem simular o que vem depois. Esse papel fica para a rede grande do Gen1, que lê o tabuleiro inteiro.

### Terceira e quarta partidas, 29/11

Na terceira, de Xargatha, a busca pegou bem os seus descuidos (Swift e Tigerclaw te mataram duas vezes). Os erros apontados viraram correções:

- **Repetir da Cleave:** o motor perguntava "repetir?" mesmo quando o único herói ao lado estava imune (Tigerclaw na Blend into Shadows). Agora só pergunta se a repetição tem alvo. O defeito vinha de antes do nosso trabalho.
- **Wasp na base:** ela escolhia viagem rápida e depois pulava o destino, por 6 turnos seguidos. A nota de posição era negativa longe da luta e pular valia zero; agora qualquer destino vale mais que pular. Refeitas as 6 decisões da partida, o bot novo sai da base em todas.
- **Renascer:** o Swift passou a vez de renascer uma vez sem ganhar nada; agora renasce sempre que pode.
- **Viagem rápida:** o consenso entrou como dica fraca do bot ao vivo: viagem rápida em vez de andar, salvo quando andar entra numa zona com inimigo ou o movimento da carta faz algo próprio. Na terceira partida os bots já seguiam o consenso em 20 das 22 vezes em que ele valia.

Gabarito de especialista com 10 casos: 90% no bot ao vivo. Na quarta partida, de Silverarrow, sobraram erros pequenos; a partir daqui, o bot aprende sozinho.

### Treino Gen1 em tensores compactos, 29/11

Cada decisão agora vira, no próprio processo que jogou, os mesmos tensores que o treino lê, gravados compactados por partida. O treino lê direto deles, na GPU. O que se perde é a trilha de auditoria do formato antigo (recibos e reprodutibilidade byte a byte); o que fica: só partidas com vencedor são publicadas, as metas conferem com as jogadas legais, e as seeds de validação nunca entram no treino.

| Medida | Antes | Agora |
|---|---|---|
| Espaço por decisão gravada | ~740 KB de texto | 3,2 KB |
| Preparar uma partida para o treino | ~1 h, 1 núcleo | nada: já sai pronta |
| Converter uma decisão em tensores | ~175 ms | ~33 ms |
| Treinar um lote de 64 decisões (ida e volta) | 380 ms, só CPU | 80 ms na GPU |

No caminho apareceu um defeito antigo do fork: toda partida com Wuk quebrava na hora em que ela limpava árvores, porque o codificador procurava as árvores entre as unidades. Corrigido.

**Primeira geração (g0):** 330 partidas LONG, 300 de treino e 30 de validação, 2 em 3v3 para cada 2v2, heróis sorteados entre os 11 mais jogados, 32 simulações por decisão com a busca heurística como professora. Resultado na seção seguinte.

### Primeira volta do aprendizado, 29 e 30/11

**Partidas arrastadas:** a primeira tentativa da g0 sorteava toda jogada a partir das visitas da busca, e as partidas iam a 19–20 rodadas (só 1 em 54 terminou até a 10ª). Agora o sorteio vale só na rodada 1 e depois o bot joga a melhor: mediana de 12 rodadas. As 54 partidas arrastadas ficaram fora do treino.

**Gerações:** g0 com 329 partidas em 7,5 h (13 núcleos) e g1 com mais 193 durante a noite, sem nenhuma falha. Dois defeitos achados no caminho e corrigidos: o renascimento de minion em duas etapas perguntava a casa de novo quando a busca copiava o jogo, e o modelo exportado não carregava depois da primeira partida de cada processo (heróis de teste Knight e Rogue entrando na lista no meio).

| Modelo, medido nas 30 partidas de validação | Acerta quem ganha | Erro (0,693 = chute) |
|---|---|---|
| Chute fixo no lado que mais ganhou | 53,5% | — |
| g0, rede padrão (camadas 32/64) | 61,7% | 0,649 |
| g0, rede maior (64/128) | 64,3% | 0,621 |
| g0, aprendizado mais lento | 62,1% | 0,644 |
| **g0+g1 (492 partidas), rede maior** | **64,5%** | **0,608** |

A parte que sugere jogadas quase não aprendeu, e não por falha da rede: com 32 simulações a busca espalha as visitas quase por igual, então a "resposta certa" já é quase um chute (erro mínimo possível 0,938 contra 1,008 do chute; a rede chegou a 0,984).

| Confronto 3v3 contra o bot de hoje (3 s por decisão, pares com lados trocados) | Vitórias do modelo |
|---|---|
| g0, a rede guia tudo (jogadas a olhar, continuação, avaliação) | 1 de 60 (2%) |
| g0, busca de hoje e a rede só avalia quem está ganhando | 7 de 30 (23%) |
| g0+g1, rede maior, só avaliando | 8 de 30 (27%) |

**Por que perdeu:** não faltou simulação ao modelo (fez 8–9 por decisão; o bot de hoje, com 1 núcleo e 3 s, fez 2, o que o deixa quase igual à heurística com as dicas do bot ao vivo). Guiando tudo, a rede quase não sabe sugerir jogadas, então a busca e as continuações ficam perto do aleatório. Só avaliando, 64% de acerto ainda não substitui 2 rodadas jogadas de verdade mais a conta de material. É o mesmo padrão da rede pequena, cujo único empate veio mantendo as 2 rodadas jogadas e usando a rede só no fim.

**Próximos passos:** (1) mais partidas, agora com o Mac ajudando; (2) testar a rede grande no fim das 2 rodadas jogadas pela heurística; (3) tarefas extras para a rede (moedas e mortes da rodada), a etapa 1 do sinal por etapas; (4) mais simulações por decisão, para metas de jogada menos indecisas.

### Mais rápido sem mudar regra: Python 3.14, 30/11

A mesma partida, com a mesma seed, em cada versão do Python; o estado final saiu idêntico em todas. Médias de 2 rodadas, em segundos:

| Versão | 3 partidas só com heurística | 2 rodadas com busca |
|---|---|---|
| 3.11, a que usávamos | 23,0 | 61,4 |
| 3.11 com Pydantic novo | 21,9 | 59,1 |
| **3.14** | **14,0** | **39,8** |
| 3.15 | 14,4 | 39,1 |
| 3.15 com JIT | 13,6 | 41,6 |

Cerca de 1,5× vindo do Python, mais do que testes de laço puro sugeriam, porque o motor cria e copia muitos objetos. Migrado para o 3.14 aqui e no Mac; a bateria completa passa (5.577 testes, agora em 6 minutos). O backend principal segue no 3.11. O PyPy não serve: o PyTorch não roda nele e o Pydantic fica mais lento.

**Duas máquinas:** o MacBook Pro (M3 Pro, 11 núcleos) gera partidas o dia todo, já no Python 3.14 como este PC, e elas vêm para cá a cada 10 minutos. Ritmo medido das 11h00 às 15h15 de 30/11, no 3.14: Mac ~54 por hora com 10 núcleos (no 3.11 eram ~49), este PC ~45 por hora com 11 núcleos de dia. Das 8h30 às 19h30 este PC cede 13 dos 16 núcleos ao bot e deixa 3 livres (até a tarde de 30/11 eram 11), e usa tudo à noite; o treino roda na GPU daqui. Descoberto no caminho: o cabo de rede deste PC estava negociando 10 Mbit/s; reencaixado, voltou a 1000.

Testes: a bateria rápida roda em 3,7 minutos em 14 processos e deixa de fora só os dois arquivos que treinam redes de verdade (11 minutos ou mais cada), que rodam quando o código do Gen1 muda. O teste que falhava às vezes comparava números de arquivo que o sistema reaproveita; corrigido.

### Curva de aprendizado, 30/11

A mesma rede maior (camadas 64/128), 4.000 passos na GPU, medida nas mesmas 140 partidas que nenhuma das duas vê (as 30 de validação da g0 mais 1 em cada 10 das outras):

| Partidas no treino | Acerta quem ganha | Erro (0,693 = chute) | Jogadas (1,008 = chute) |
|---|---|---|---|
| 982 (g0+g1+g2) | 67,6% | 0,599 | 0,992 |
| 491 (metade das mesmas) | 63,5% | 0,594 | 0,994 |
| 2.103 (g0 a g3, 18 heróis; 6.000 passos) | **68,8%** | **0,550** | 0,992 |

**01/12, terceiro ponto:** com 2.103 partidas (g0 a g3, a g3 já com 18 heróis) e 6.000 passos, conferida nas mesmas 140, a rede acerta 68,8%. O erro da probabilidade agora caiu de verdade (0,599 → 0,550), então mais partidas melhoram a nota de quem ganha. As jogadas continuam paradas (0,992), como o diagnóstico abaixo explica.

**Leitura:** dobrar as partidas subiu o acerto em 4 pontos (63,5% → 67,6%), mas o erro da probabilidade ficou igual (0,594 × 0,599) e as jogadas não mudaram nada (0,994 × 0,992). Para a avaliação de quem ganha, o sinal é misto: mais partidas ajudam um pouco. Para as jogadas, não ajudam: a professora (32 simulações) é indecisa, então a melhora tem que vir de metas melhores, com mais simulações por lance, e não de mais partidas iguais.

Tropeço no caminho: a primeira tentativa da metade pegou partidas que chegaram depois e acabou medida num conjunto diferente. Refeita sobre a lista exata da rede de 982 (`runs/gen1/curve-split.json`). Desde então todo treino grava em `split.json` as partidas que usou e as que separou, e `--split` repete essa divisão.

**Confronto híbrido, noite de 30/11 para 01/12:** a rede de 982 partidas (`curve-full-model`) jogou contra o bot de hoje em 3v3, com 10 s por lance para os dois lados e 30 pares de lados trocados. As simulações eram as do bot de hoje; só a nota no fim de cada uma vinha da rede.

| Confronto contra o bot de hoje | Vitórias da rede |
|---|---|
| g0, a rede guia tudo, 3 s | 1 de 60 (2%) |
| g0+g1, rede só avaliando logo após a jogada, 3 s | 8 de 30 (27%) |
| **982 partidas, híbrido, 10 s** | **31 de 60 (52%; intervalo de 95%: 39–64%)** |

Empate técnico: no fim das simulações, a nota da rede já vale pelo menos tanto quanto a conta de material. Para contar como vitória seriam 38 de 60. Detalhes: 16 de 30 jogando de vermelho e 15 de 30 de azul. Em 6 pares a rede ganhou dos dois lados, em 5 perdeu dos dois e em 19 dividiu, então a composição pesa muito. Mediana de 8 rodadas e 77 min por partida, nenhuma decisão caiu no plano B por falta de tempo. Por herói da rede (amostras pequenas): Xargatha 14 de 19 e Brogan 11 de 16 foram bem; Min 5 de 16, Misa 5 de 13 e Silverarrow 6 de 17 foram mal. Todas as 60 partidas estão gravadas como replay.

**Como o confronto terminou:** 52 das 60 partidas acabaram com um lado sem vidas. A rede ganhou 6 por empurrão de lane, e o bot de hoje só 2 (1 empurrão e 1 último empurrão). Num mesmo par (Xargatha, Wasp e Gydion contra Wuk, Swift e Silverarrow) ela empurrou a lane jogando dos dois lados. É um indício, ainda com poucas partidas, de que a nota da rede enxerga a lane que a conta de material ignora.

### Por que a rede não aprende jogadas, madrugada de 01/12

A meta de jogadas é a proporção de visitas da busca em cada opção, e ela sai quase uniforme. Medições:

| Medida | Resultado |
|---|---|
| Custo por decisão, 3v3, com 32 / 64 / 128 simulações | 1,05 / 1,78 / 2,75 s (2v2: 0,88 / 1,19 / 2,17 s) |
| Quão decidida é a meta, com 32 / 64 / 128 simulações | entropia 0,98 / 0,99 / 1,005; a favorita fica com ~50% em todas |
| Mesmas posições (decisões com 3+ opções), 32 simulações: conta de material × nota da rede | a favorita com 23,3% × 23,4% das visitas, praticamente iguais |
| Explorando menos (constante 0,3 em vez de 1,4) | 24–25%, quase nada muda |
| Diferença entre a nota da melhor e da pior jogada (escala 0 a 1), busca do treino | material: 0,000 (mediana e 90%); rede: 0,007 (90%: 0,047) |
| A mesma diferença com simulações de 2 rodadas (o bot de hoje e o híbrido) | material: 0,069 (90%: 0,283); rede: 0,085 (90%: 0,578) |
| Opções que a busca chega a testar com 32 simulações | 5,8 de 12,7 em média |
| A geração escolhe o mesmo que a regra de bolso | 86% com 32 simulações, 91% com 8; 8 × 32 concordam em 80% |

**Leitura:** na busca do treino, a nota só olha a próxima fronteira estável, e até lá a conta de material quase nunca muda. Todas as jogadas empatam. As visitas seguem a ordem da regra de bolso e a exploração, e metade das opções nem é testada. Por isso a meta de jogadas é quase uniforme, e mais simulações ou menos exploração não mudam isso. Com simulações de 2 rodadas as notas se separam, e a da rede bem mais, mas cada simulação desse tipo custa ~1,5 s, dezenas de vezes mais caro. As partidas de treino são, no fundo, a regra de bolso jogando com ruído, o que serve para a nota de quem ganha (que aprende com o resultado) e não para as jogadas.

**Opções em aberto:** (1) gerar com 8 simulações em vez de 32, já que quase nada muda, e ter mais partidas por hora para a nota de quem ganha; (2) para as jogadas, usar as notas das jogadas como meta em vez das visitas, com simulações de 2 rodadas e a rede no fim, que é caro e fica para depois; (3) no bot de vocês, a rede entra só como nota no fim das simulações (o modo híbrido), que não depende das jogadas.

### Geração mais barata e o plano a seguir, 01/12

Medido no Mac (4 partidas por configuração, os mesmos heróis, com a geração rodando ao lado):

| Simulações por lance | Por partida | Por lance | Rodadas (média) |
|---|---|---|---|
| 32 (até a g3) | 11,7 min | ~0,65 s | 13,3 |
| **8 (g4 em diante)** | **4,4 min (2,7×)** | ~0,33 s | 9,8 |
| 1 | 3,1 min (3,8×) | ~0,25 s | 8,8 |

Ficou 8, não 1: com uma simulação só, o sorteio da primeira rodada não tem entre o que escolher, e as aberturas deixariam de variar. As partidas com 32 também eram mais longas, provavelmente porque as simulações a mais só trocavam lances empatados por outros ao acaso. A g3 fechou com 1.555 partidas; a g4 (18 heróis, 8 simulações) começou às 9h24.

**Decisão do Jonathan, 01/12:** começar pela geração mais barata. Sobre reforçar os sinais e avaliar jogadas à mão:
- **Nota de quem ganha:** o sinal é raro (um resultado por partida, ~1.000 lances), mas funciona. O jeito seguro de reforçar são tarefas extras: a rede prever moedas, mortes, lacaios e empurrões da rodada. Dar pontos por isso fica para depois, e só na forma que não muda a melhor estratégia (*potential-based shaping*).
- **Jogadas:** o sinal não é fraco, é vazio (visitas iguais). Precisa de outra forma de montar a meta.
- **Avaliar jogadas à mão:** vale como régua (perguntas de prova), não como dado de treino. As partidas inteiras do Jonathan valem mais como exemplo.

**Ideias da literatura que entram no plano:**
- **KataGo** ([arXiv 1902.10565](https://arxiv.org/pdf/1902.10565)): (1) número de simulações sorteado por lance, com a maioria barata e só uma fração com busca completa, e só essa fração vira meta de jogada; (2) tarefas extras (de quem é cada casa, placar). O autor conclui que prever pedaços do objetivo acelera muito o treino. O artigo fala em ~50× menos computação que projetos comparáveis.
- **Gumbel AlphaZero** ([ICLR 2022](https://iclr.cc/virtual/2022/spotlight/6419)): com poucas simulações, a contagem de visitas não serve de meta. Monta-se a meta a partir da nota estimada de cada jogada, e funciona com pouquíssimas simulações. Combina com a medição de 01/12: nas simulações de 2 rodadas com a rede no fim, as notas separam as jogadas, mas as visitas não.

**Ordem:** (1) geração com 8 simulações, feita; (2) tarefas extras no treino, feita (v31); (3) meta de jogadas a partir das notas, com a busca cara (2 rodadas e a rede no fim) só numa fração dos lances.

### Gabarito de jogadas a partir das notas, madrugada de 02/12

**O problema (v26):** na geração, a busca barata dá a mesma nota de material a todas as jogadas, então as visitas saem quase iguais. A rede recebe um gabarito plano e não aprende jogadas: fica em 0,99, com chute de 1,01 e melhor possível de 0,94.

**O que foi feito (`d6b04b3`, `0827c00`), a ideia do Gumbel AlphaZero simplificada:** a jogada que vai para a partida continua vindo da busca barata. Em uma fração das decisões com 2 a 8 opções (`--teacher-fraction`), uma busca cara dá nota a cada opção. Essa busca é a de hoje: simulação de 2 rodadas pela regra de bolso, com a rede all-g3-aux avaliando onde a simulação para (`HybridLeaf`, agora em `automata.search.learned`). Cada opção recebe o mesmo número de simulações (`--teacher-sims`). O gabarito é softmax(β × chance de vitória) (`--teacher-beta`). Só essas decisões viram linha de jogada; as linhas de valor seguem como antes. Para treinar, `train_gen1_npz --policy-teacher-only` usa só essas linhas para as jogadas e todas as partidas para o valor. Código em `automata/training/move_value_teacher.py`.

**As notas são confiáveis?** Cada posição das partidas da arena foi avaliada duas vezes, de forma independente, com 4 simulações por opção:

| Medida | Sorteios separados por opção (432 decisões) | Mesmos sorteios para todas as opções (125) |
|---|---|---|
| A melhor jogada se repete | 43% (acaso 34%) | **59%** (acaso 35%) |
| Correlação da ordem das jogadas | 0,12 | **0,26** |
| β que melhor prevê a outra rodada | ~2 | ~5 |

Sem pareamento, o ruído de cada simulação de 2 rodadas (cartas escondidas sorteadas, escolhas da regra de bolso) é maior que a diferença real entre as jogadas. Com 8 simulações por opção melhorou pouco, numa amostra pequena (31 decisões). Com **números aleatórios comuns** (`--teacher-paired`), a simulação j de todas as opções parte das mesmas cartas sorteadas e das mesmas sementes. A sorte compartilhada se cancela, e o sinal fica cerca de 2,7 vezes maior pelo mesmo custo. Uma busca cara leva ~15 s por decisão.

**Ruído que sobra:** nas decisões em que as jogadas valem quase o mesmo, o gabarito fica perto do plano. Isso é correto: a rede aprende a média, e o ruído sem viés se cancela ao longo de milhares de exemplos. Nas decisões que importam, a diferença aparece.

**Geração g5p (desde 02h34):** este PC com 13 núcleos (seeds 5000+, `runs/gen1/g5p-linux.log`) e o Mac com 10 (seeds 500000+, `~/goa2-selfplay/mac-g5p.log`, trazidas por `pull_mac_games.sh g5p`). Configuração: `--teacher-fraction 0.25 --teacher-sims 4 --teacher-beta 5 --teacher-paired`, rede all-g3-aux. No teste com 10% das decisões, uma partida 3v3 levou 20 min (normal: 4–6) e deu 64 linhas de gabarito. A jogada favorita levou em média 57% do peso, contra 33% de uma divisão igual; no gabarito antigo, 32% contra 31%. A g4 fechou com 3.547 partidas.

**Confronto da nota ajustada (noite de 01/12):** 30 de 60 (faixa de 38% a 62%), empate. Medido como na v30: depois de levar push, os heróis com a nota nova ficaram a 1,1 casa da wave, contra 1,95 do bot de hoje. Heróis mataram 12 lacaios contra 10. Ela muda o comportamento no sentido esperado, mas não ganha mais partidas. Pela decisão de 30/11, a nota fica como está.

### Primeiros treinos de jogadas, manhã de 02/12

**Rede com todas as partidas antigas (all-g4-model, digest `83ec14e7…`):** 6.164 partidas (g0 a g4), as mesmas 140 separadas e 8.000 passos, com as extras. Resultado: 69,8% e erro 0,545, contra 70,3% e 0,540 da all-g3-aux. Triplicar as partidas, com a g4 jogada com 8 simulações, não melhorou a nota de quem ganha. O professor da g5p continua sendo a all-g3-aux.

**Treinos de jogadas (`--policy-teacher-only --policy-share 0.25`, partindo da all-g3-aux):** 119 a 183 partidas da g5p no treino, 14 separadas (2.069 linhas de gabarito). Réguas nessas linhas: chute 1,120 e melhor possível 1,039. Parte dessa distância é ruído das notas, que ninguém consegue prever.

| Treino | Medida de jogadas nas separadas | Favorita da rede = favorita do gabarito |
|---|---|---|
| Antes (all-g3-aux) | 1,1234 | 39,2% |
| A: 1.000 passos | 1,1190 | — |
| B: 3.000 passos | 1,1197 | **43,6%** |
| C: 1.800 passos, peso 4, gabarito ao quadrado (`--policy-weight 4 --policy-temper 2`) | 1,1189 | 42,8% |

O acaso dá 34,6%. Como teto, a busca cara concorda consigo mesma em ~59% das vezes (v33). A rede aprende, mas pouco: mais passos, peso maior e gabarito mais afiado deram o mesmo resultado. O que limita é a quantidade de exemplos. Teste de sanidade: treinando em uma só partida, a rede decora o gabarito, só que devagar (1,154 → 1,076, mínimo 1,046). Portanto aprender jogadas é possível, mas o empurrão de cada exemplo é fraco.

**Ritmo da g5p:** ~38 partidas por hora somando as duas máquinas, com ~130 linhas de gabarito por partida. São cerca de 5 mil linhas por hora; à noite foram ~25 mil.

### Tarefas extras no treino, 01/12

Mesmas 2.103 partidas, mesmas 140 separadas e mesmos 6.000 passos da rede all-g3-model. A única diferença é uma cabeça extra, usada só no treino, que prevê a mudança até a primeira decisão da próxima rodada, para o lado de quem decide: vidas próprias e inimigas, moedas próprias e inimigas, lacaios próprios e inimigos e zona da wave (`--aux-weight 0.5`, `1ced65b`).

| Rede | Acerta quem ganha | Erro da probabilidade | Jogadas |
|---|---|---|---|
| all-g3-model (sem extras) | 68,8% | 0,550 | 0,992 |
| all-g3-aux-model (com extras, digest `fc2d3b7b…`) | 70,3% | 0,540 | 0,991 |

Melhora pequena, e é uma rodada de cada, sem repetir com outra semente. Mesmo assim o sentido é o esperado e o custo na hora de jogar é zero, porque a cabeça extra não é exportada. Por isso as extras ficam ligadas por padrão (`train_gen1_npz --aux-weight` agora vale 0,5). A meta de jogadas não mudou, como previsto: ela depende das metas planas (v26), que é o passo (3) do plano.

### Nona partida (Brogan) e a onda decidindo o jogo, 02/12

Partida `463973bfcabd`: você (Brogan), Wuk e Gydion contra Swift, Min e Tigerclaw, com a rede no fim de cada simulação. O vermelho ganhou no R4T1 por push até a base azul, com 8 vidas contra 7.

- **Como o jogo foi decidido.** No R1T3 o Tigerclaw parou colado no Brogan só com a Dodge (defesa 0) e morreu no R1T4. Com o ouro, o vermelho fechou o R1 com níveis 3, 3 e 2, contra 1, 2 e 1. No R2 os lacaios azuis no meio caíram de 5 para 1, e a onda foi para a praia azul. No R3 a briga foi na praia, mas Swift e Min ficaram o round inteiro no meio, presos pelo Wuk, e o Tigerclaw só chegou no R3T4. Brogan e Gydion mataram 3 lacaios na praia. Na contagem do fim do round (5 a 3), sobrou só o pesado azul, e o Gydion o matou no R4T1 com o Míssil Mágico.
- **A onda, de novo.** É o problema da sétima partida, e desta vez decidiu o jogo. A decisão de deixar o push para a rede aprender continua (v33).
- **Swift no R2T2: repetir a vermelha com a Reload!.** Não havia alvo: o Snipe pede alvo a exatamente 4 casas e em linha reta, e Brogan e Wuk estavam a 4 casas, mas fora da linha. A busca deu ~20% de chance de vitória para as quatro cartas. Os bots usam a Reload! (R1T4 e R3T2 nesta partida), mas a nota rápida dava 6 a toda carta de habilidade e contava 4 alvos para o Snipe quando havia zero.
- **Correções.** (1) O motor (`8340c08`): ao copiar um ataque, a Reload! só oferece "Ataque" se houver alvo. Antes, no R3T2, a Swift repetiu a Prepared Shot sem alvo e o turno acabou sem nada. Respostas gravadas continuam valendo, e as partidas antigas refazem iguais. (2) A nota rápida (`5baaca5`) confere os alvos com a regra de mira da própria carta (cerca de 40 efeitos em 18 heróis, 11 deles no grupo de treino) e dá à Reload! a nota do ataque que ela repete, quando ele tem alvo. Na R2T1 a nota agora vê só o lacaio que a Swift de fato acertou. Medido em partidas só de heurística: 0,75 s por round, contra 0,82 s sem a correção, e as partidas ficaram mais curtas (6 rounds em vez de 7 nas quatro sementes).
- **Wuk no R3 com a Trample.** Dava para atravessar a Swift em linha reta no R3T1, T2 e T3 (ela descartaria 1 carta das 3). Forçando a Trample no R3T3, o bot escolheu andar normalmente nas 3 tentativas. Motivos: para a nota, descarte quase não vale, porque as cartas voltam no fim do round; e com o jogo em ~95% para o vermelho, as cartas ficaram todas iguais (0,90 a 0,96). Arremessar a Swift com a Mighty Throw a deixou 2 casas mais longe da praia azul.
- **Outros.** A Swift gastou a Reload! do R1T4 fazendo o Wuk descartar com a mão vazia. O Tigerclaw recusou renascer no R2T1 e perdeu o turno (a heurística manda renascer; ainda sem causa achada). "Andar para a mesma casa": Tigerclaw R1T3, Wuk R1T3, Gydion R2T3, Swift R3T1.

### Oitava partida (Brogan), primeira com a rede no fim da simulação, 02/12

Partida `a2ba34c5f9d7`, encerrada a pedido. O servidor 8018 passou a jogar com os bots clássicos e a rede `policy-exp-c` valendo onde cada simulação de 2 rounds para (`GOA2_HYBRID_VALUE_MODEL=caminho:digest`, `fc8cfa5`). A rede é carregada uma vez em cada um dos 14 processos da busca.

- **Corrigido (`51cb4b1`).** Bots se aproximavam de lacaio pesado imune como se fosse alvo. Agora ele só conta se uma morte abrir a imunidade (no máximo 1 lacaio o protegendo). O menu de magias do Gydion oferecia viagem rápida sem destino seguro, e o turno acabava sem nada.
- **Rewind (`e43162c`).** A correção da viagem rápida também apertava a conferência das respostas gravadas, e o rewind para a decisão 338 travava ("Cannot commit card in RESOLUTION phase"). Agora só a oferta muda.
- **Explicado, sem erro.** Os descartes do Brogan vieram da Suppress da Swift (R3T2) e da Reload! (R4T3), ambos legais. O Tigerclaw guardou a Dodge, e o azul não tinha ouro para subir de nível no R2.
- **Regra confirmada depois (v37).** Mad Dash e Bullrush terminando ao lado de um pesado imune, ou do Tigerclaw imune a ataques pela carta prateada: o motor seguia a auditoria do projeto original (§1.4, checagem de presença conta unidade imune). Você confirmou que a unidade precisa poder ser alvo, e o motor mudou para partidas novas.
- **Para o aprendizado.** Dividir para conquistar, economia da carta vermelha e noção de perigo.

### Sétima partida (Brogan) e a wave esquecida, 01/12

Partida `e964b471ba5d`, com os mesmos heróis da sexta e o "escolha um" já corrigido. O vermelho ganhou por eliminação na R7T2, com 5 vidas contra 0. O azul morreu 6 vezes e o vermelho 2. Das 6 mortes azuis, 4 foram do Brogan. Você notou que os bots atacam demais e esquecem de se posicionar para a próxima wave.

| | Sexta (`4d817e4bae3c`) | Sétima (`e964b471ba5d`) |
|---|---|---|
| Fim | encerrada na R5T2 | vermelho ganhou na R7T2, 5 vidas × 0 |
| Mortes | azul 6, vermelho 0 | azul 6, vermelho 2 |
| Turnos sem efeito no "escolha um" | 5 (opção sem alvo) | 4, todos do Tree Slam sem nenhuma opção com alvo (R3T2, R4T1, R5T2, R6T1) |
| HOLD podendo se posicionar | 3 | 4 (Min R1T4, Swift R5T3, Wuk R5T4, Swift R6T1) |
| Andar para a mesma casa | 1 (Min) | 0 |
| Defesas | todas certas | certas, menos uma (Gydion R6T1) |

- **O que os números mostram.** No fim do round 3, o vermelho ficou sem lacaios no meio e houve push: a wave foi para a praia vermelha, a um push da base vermelha. Se o vermelho ficasse sem lacaios ali, o azul ganhava. No round 4 inteiro, os seis heróis (o Brogan também) ficaram no meio, a 3–8 casas da wave, e nenhum herói matou lacaio. No jogo todo, Wuk e Gydion mataram 0 lacaios, os bots azuis 2 e o Brogan 3. Nos rounds 1–3, os bots vermelhos mataram heróis 3 vezes, mas os lacaios vermelhos no meio caíram de 6 para 1.
- **Por quê.** A busca de hoje simula 2 rounds e dá ao fim uma nota: vidas + 0,1 por moeda + 0,25 por ponto de lacaio (lacaio comum = 2, pesado = 4). A posição da wave não entra. Ela só conta quando o push termina o jogo, o que quase nunca cabe em 2 rounds. Para a busca, ir até a wave não vale nada, e acertar um herói vale.
- **Quanto vale cada coisa, medido nas partidas.** Ajuste de chance de vitória (regressão logística) nas linhas de valor das 2.103 partidas de treino (g0 a g3), conferido nas mesmas 140 separadas que medem as redes:

| Nota | Acerta quem ganha | Erro da probabilidade |
|---|---|---|
| Nota de hoje | 65,6% | 0,624 |
| Mesmos itens, pesos ajustados | 67,2% | 0,612 |
| Ajustada, com a zona da wave | 70,2% | 0,588 |
| Rede all-g3-model (referência) | 68,8% | 0,550 |

Pesos ajustados, em vidas: **zona de wave 1,78**, lacaio 0,39 (contado por unidade), moeda 0,03. Pelos dados, abater um herói (1 vida + moedas) vale uns 2,5 lacaios; o número sai das partidas, não de preferência nossa.
- **A rede já aprende isso sozinha.** Nas 60 partidas do confronto híbrido (v25), no round logo depois de levar um push, os heróis da rede ficaram em média a 1,3 casa da wave, contra 2,0 do bot de hoje. Heróis da rede mataram 16 lacaios, contra 4 do bot. A tarefa extra "zona da wave na próxima rodada", em teste, ensina isso diretamente.
- **Depois do push de volta (R5), de novo.** O Brogan e o Wuk foram à praia e, no fim do R5, os lacaios vermelhos ganharam a batalha (6 × 3). A wave voltou ao meio. Nos rounds 6 e 7, o Wuk ficou na praia, a 2–3 casas da wave, plantando árvores, e o Gydion renasceu e ficou a 5 casas preparando feitiços. Quem lutou na wave foi o Brogan, sozinho contra os três azuis.
- **Defesa.** Todas certas, inclusive o Sidestep do Tigerclaw (R5T3), que bloqueia ataque à distância de qualquer valor. A exceção é a R6T1: o Gydion já não tinha carta que segurasse o segundo ataque (precisava de 6), jogou a de 3 e morreu do mesmo jeito. Perdeu a carta à toa.
- **Menor, de novo:** com o Mystic Saplings (R7T1), o Wuk move a mesma árvore duas vezes.
- **Turnos perdidos.** Na R3T2, R4T1, R5T2 e R6T1, o Wuk atacou com Tree Slam sem lacaio nem árvore ao lado, e o turno acabou sem nada. A correção da v29 tirava só a opção sem alvo e, quando nenhuma servia, mostrava todas. Agora, quando o motor ensaia o ataque para saber se o oferece, um "escolha um" sem nenhuma opção útil interrompe o ensaio, como já acontecia com os feitiços do Gydion. Assim, o ataque nem aparece. Refeita a partida com a correção, nos quatro turnos o motor oferece só andar, ficar ou limpar.

**Teste da noite de 01/12 (`runs/scripts/night_fitted.sh`):** às 19h30, a busca de hoje com a nota ajustada (`FittedMaterialLeafEvaluator`, `gen1_arena --mode fitted`, sem rede) enfrenta o bot de hoje: 3v3, 10 s por lance para os dois lados, 30 pares com lados trocados, 14 núcleos. Se ganhar com folga (38 de 60), a nota nova passa a valer no bot ao vivo e na geração.

### Sexta partida (Brogan) e o erro do "escolha um", 01/12

Partida `4d817e4bae3c`: você (Brogan), Wuk e Gydion contra Swift, Min e Tigerclaw. Encerrada na R5T2 porque os bots erravam demais. O azul morreu 6 vezes e o vermelho nenhuma.

- **Defesa: sem erro.** Nas 6 vezes em que um bot passou, nenhuma carta segurava o golpe, e nas outras ele usou a carta com menos sobra.
- **"Escolha um":** o Tree Slam do Wuk (R2T1, R4T1), o Reload! do Swift (R2T4, R3T4) e o Trample do Wuk (R3T4) sempre caíam na última opção. A regra de bolso lia qualquer número como "quanto mais, melhor", e a opção escolhida não fazia nada. Como as simulações usam a mesma regra, atacar com o Tree Slam também parecia inútil para a busca. Por isso, em R3T1 e R5T2 a regra de bolso queria atacar o lacaio e a busca trocou por andar. Correção (`2e5a2da`): o motor não oferece a opção de "escolha um" que não teria alvo (o ensaio agora desce pelos passos já empilhados) e a regra de bolso não prefere nenhuma opção. 65 escolhas desse tipo, em 25 heróis.
- **Ficar parado:** em 3 turnos, um bot usou HOLD quando podia se posicionar (Wuk R1T2, Swift R2T2, Gydion R3T2). Em 1 turno, o Min "andou" para a mesma casa podendo atacar (R2T3). A causa ainda não foi achada.
- **Noção de perigo:** Swift e Tigerclaw terminavam o turno ao alcance do Brogan e do Gydion só com cartas de defesa fracas (até 3, contra ataques de 5 a 7). Não é erro de regra: a regra de bolso não mede o dano que o inimigo pode causar na próxima vez, e a busca não enxerga. É o tipo de coisa que a nota da rede tem que aprender, e a tarefa extra "vidas na próxima rodada" mira justamente isso.
- **Menor:** com o Mystic Saplings, o Wuk às vezes remove a árvore que acabou de plantar.

**Noite de 30/11, automática (`runs/scripts/night_arena.sh`):** às 19h30, a rede com mais acerto enfrenta o bot de hoje no modo híbrido: 3v3, 10 s por lance para os dois lados, 30 pares com lados trocados, 14 núcleos. A geração deste PC para durante o confronto e volta depois com 15 núcleos, caindo para 13 às 8h25. O Mac gera a noite toda.

### Quinta partida, de Wasp, 30/11

Partida `97a0a0155cba`: você (Wasp), Misa e Swift contra Garrus, Gydion e Tigerclaw, 3v3 LONG. **O vermelho ganhou por push na R7T1 com 3 vidas contra 6**: perdeu a troca de mortes e ganhou a guerra de lacaios.

| Lance | Quem matou | Quem morreu | Dava para defender? |
|---|---|---|---|
| R2T2 | Gydion | Wasp | Não (precisava 4, tinha 1) |
| R4T3 | Wasp | Gydion | Não (precisava 3, tinha 2) |
| R4T4 | Garrus | Wasp | Não (precisava 8) |
| R5T1 | Swift | Tigerclaw | Não (precisava 5, a melhor tinha 4) |
| R5T3 | Gydion | Misa | Sim, mas era um lance apertado (abaixo) |
| R6T3 | Gydion | Swift | Não (segurou o 1º ataque, ficou sem carta para o 2º) |

| Fim da rodada | Lacaios na zona (vermelho × azul) | O que aconteceu |
|---|---|---|
| R1 | 4 × 4 | empate |
| R3 | 4 × 3 → 4 × 2 | a Wasp matou um; a batalha do fim da rodada tirou outro |
| R4 | 4 × 2 → push | o azul estava 2 contra 4 e nenhuma das suas 12 ações atacou lacaio; a lane recuou de Mid para BlueBeach |
| R5–R6 | 5 × 5 → 2 × 2 | troca dos dois lados |
| R7T1 | 2 × 0 → fim | Wasp e Misa mataram os dois últimos; push final |

**O que a partida mostrou:** quem ganhou a guerra de lacaios foi o humano. Os bots dos dois times iam no herói sempre que havia um ao alcance; o azul passou da R2 à R5 sem matar nenhum lacaio. Quando herói e lacaio estavam no mesmo ataque, a Misa escolheu o lacaio na R7T1, porque a busca viu a vitória imediata: o push só aparece para o bot quando já é o fim do jogo.

**Causa, no código:** a regra de bolso dava 10 pontos a herói e 5 a lacaio. A nota da simulação conta vida (1 por contador), ouro (0,1) e lacaio no tabuleiro (0,25); a posição da lane não entra, só um bônus pequeno no efeito imediato da jogada.

**Decisão do Jonathan, 30/11:** não pôr a lane na nota; o push fica para a rede aprender com quem ganha. Na escolha de alvo, herói e lacaio passam a valer o mesmo, com desempate por sorteio (`60ad569`, bot ao vivo e treino). A nota da simulação ficou como estava. Partidas de treino geradas a partir daí usam a regra nova; cada partida grava a versão do código.

**Misa na R5T3:** a conta do motor estava certa. Magic Missile 1 + upgrade do Gydion 1 dá ataque 2; com −1 do lacaio, ela precisava de defesa 3. Tinha a Sudden Breeze (5) e a Living Tornado (3) e passou. Ao redor estavam Tigerclaw (com Combat Reflexes, ataque 4+1, na mão) e Garrus, e se defendesse ela ficaria sem carta no turno 4. Repetida com 15 s, a busca passou em 2 de 4 vezes. Jogando o resto até a R6, a heurística mostra o mesmo: defendendo com a verde ela morre depois e o vermelho fica 1 a 2 vidas atrás; passando, o saldo fica entre −1 e +1. **Lance apertado, sem regra nova.** O bot sabe as cartas que restam na mão de cada um (no GoA2 isso é público por eliminação); o que ele sorteia é qual delas cada um vai jogar.

**Tigerclaw envenena o aliado (R3T2), notado em 01/12:** o Tigerclaw jogou o Poisoned Dagger ("dê a um herói no alcance um marcador de veneno": −1 de iniciativa, ataque e defesa), e o veneno foi no Gydion, do mesmo time. O motor está certo: a carta não diz "inimigo", e os únicos heróis ao alcance eram Garrus e Gydion, os dois aliados. A regra de bolso põe usar a carta acima de andar e dá −5 a aliado como alvo. Como os dois empatavam em −5, um deles levou o veneno. A busca não trocou por andar ou ficar. Decisão do Jonathan: não interferir. É raro, legal e tem aplicações (por exemplo, a iniciativa menor muda a ordem dos turnos). Se custar partidas, a rede aprende a evitar.

**Arena híbrida (`92783b9`):** é a busca de hoje com o rollout de 2 rodadas, e no fim a rede avalia a próxima fronteira estável no lugar da conta de material. Na partida de teste, com 3 s por lance, cada lado fez só 1 a 2 simulações por decisão, então a nota da rede quase não pesou. O confronto de verdade vai com mais tempo por lance.

**Ritmo real com o Python 3.14:** das 10h50 às 15h35 a g2 ganhou 466 partidas, ~98 por hora somando este PC (11 núcleos de dia) e o Mac (10). No 3.11, à noite, as duas faziam ~91.

### Simulações por decisão, com 5 s para pensar

Uma rodada LONG de bot contra bot, contando em cada decisão quantas simulações completas a busca fez antes do tempo acabar. 2v2: Arien e Brogan contra Wasp e Tigerclaw. 3v3: os mesmos e mais Garrus e Silverarrow.

| Versão | 2v2 | 3v3 |
|---|---|---|
| Antes (1 núcleo) | 6,4 | 3,3 |
| Motor mais rápido (1 núcleo) | 11,8 | 6,2 |
| Motor mais rápido + 7 núcleos | 75 | 40 |
| Motor mais rápido + 14 núcleos | não medido | 76 |

Para passar de 100 no 3v3 há três alavancas: dar 10 s por decisão (dobra as simulações), olhar uma rodada à frente em vez de duas (cada simulação custa perto da metade, mas o bot enxerga menos) e, mais adiante, trocar o fim de cada simulação por uma rede que estima quem está ganhando. As duas primeiras ficam para a próxima interação, porque mudam como o bot joga e dependem do que você sentir jogando contra ele.

Decidido em 28/11: o motor continua o mesmo, só mais rápido. Deixar o estado compacto (mapa e cartas por id) ficou para depois, porque desfazer uma jogada já leva 2 a 3 ms e não muda nada para quem joga. Toda otimização é conferida jogando a mesma partida, com a mesma seed, e comparando o estado final.

## Três camadas

Toda IA de jogo de tabuleiro desse tipo tem as mesmas três partes. A diferença entre os bots é qual delas está ligada.

| Camada | O que é | Estado |
|---|---|---|
| Motor de regras: o jogo em código | Diz o que é legal e o que acontece depois de cada jogada. É o nosso backend. | pronto |
| Busca: o “pensar” | Antes de jogar, simula várias continuações e vê qual deu melhor. É o ISMCTS. | pronto, joga hoje |
| Rede neural: a “intuição” | Olha o tabuleiro e chuta quais jogadas são boas e quem está ganhando. | treinada; ainda perde do bot de hoje |

## Os bots que já jogam

Na criação da partida, cada herói pode virar bot com `"kind": "random"`, `"heuristic"` ou `"ismcts"`. O bot joga sozinho no servidor.

### random

Sorteia entre as jogadas legais. Serve só de piso: qualquer bot que perca dele está quebrado.

### heuristic

Regras escritas à mão. Olha só a decisão atual, sem pensar adiante. Herói e minion valem o mesmo como alvo (até 30/11 o herói valia o dobro), avança para o trono e defende quando ia morrer. Ao escolher a ação da carta, a prioridade é esta:

Ataque 5 · Skill 4 · Fast travel 3,5 · Movimento 3 · Defesa 2 · Clear 1 · Hold 0

### ismcts

Usa a heurística como avaliador, mas antes de cada decisão simula continuações: o padrão pede 200, dentro de um limite de tempo. Cada simulação joga duas rodadas inteiras com a heurística, então o limite de tempo chega bem antes das 200. Medido com 5 s por decisão: no 3v3 eram 3 simulações e agora são 76 (motor mais rápido e 14 núcleos); no 2v2, 6 e agora 75 (7 núcleos). É dele que o treino parte.

## Como o ISMCTS escolhe uma jogada

MCTS é a busca que o AlphaGo usava. O “IS” (*information set*) é a adaptação para cartas escondidas: o bot não vê a mão do adversário, então a cada simulação ele sorteia uma mão possível, coerente com o que já foi revelado na mesa. Assim ele joga sem trapacear e, de quebra, aprende a se proteger contra várias mãos diferentes.

*[Diagrama: Uma iteração do ISMCTS: sorteia as mãos ocultas, desce na árvore, expande uma jogada nova, avalia a posição e devolve o resultado. Repete até 200 vezes e joga a mais visitada.]*

*Uma iteração da busca. O passo 4 é onde a heurística vive hoje: ela olha a posição alguns passos à frente (horizonte 2) e dá uma nota. É exatamente esse encaixe que a rede neural vai ocupar.*

O passo 2 tem um equilíbrio embutido: a busca visita mais as jogadas que vêm dando resultado, mas reserva visitas para as pouco testadas, para não se prender cedo demais numa ideia. No fim, a jogada mais visitada é a escolhida, e as proporções de visita (por exemplo, 60% na jogada A e 30% na B) são justamente o que a rede vai aprender a imitar.

## Onde entra o aprendizado

Os vídeos de “IA aprendendo a jogar” quase sempre mostram aprendizado por reforço puro: o agente tenta, ganha ou perde pontos e ajusta. Funciona, mas pede milhões de tentativas. O fork usa a receita do AlphaZero, que mistura busca com rede. Os termos que você já viu se encaixam assim:

| O que você viu nos vídeos | Como aparece aqui |
|---|---|
| Recompensa | Só no fim: vitória ou derrota do time. Não há pontinho por matar minion. |
| Imitação, direcionamento | **Bootstrap.** Antes de jogar sozinha, a rede copia as escolhas do bot heurístico em milhares de partidas. Tira a rede do zero. |
| Reforço, tentativa e erro | **Self-play.** A busca, já usando a rede, joga contra si mesma. Cada partida gera exemplos novos. |
| “A IA ficou melhor” | **Arena.** O modelo novo enfrenta o campeão em pares de partidas com os lados trocados. Só assume se vencer. |

A rede tem duas saídas, uma para cada encaixe da busca:

- **Policy** (“quais jogadas olhar primeiro”): aprende a prever as proporções de visita da busca. Como a busca enxerga mais longe que a rede, ela é uma professora melhor que a própria rede, e cada ciclo puxa a rede para cima.
- **Value** (“qual a chance de vitória daqui”): aprende com quem ganhou a partida. Substitui a nota da heurística no passo 4.

Para ler o tabuleiro, a rede o trata como um grafo: heróis, minions, casas e cartas viram nós, e alcance, vizinhança e time viram ligações. Ela só recebe o que aquele jogador poderia ver, igual à busca.

*[Diagrama: Ciclo de treino: a campeã gera partidas por self-play, os exemplos vão para o buffer, a rede é treinada, enfrenta a campeã na arena e só vira campeã se vencer; senão é descartada e a campeã continua.]*

*O ciclo completo. A primeira volta é diferente: no lugar da campeã, o bot heurístico gera as partidas (bootstrap). O fork tem todas as peças desse ciclo, mas nenhum código que gire a roda sozinho.*

## O que o ludoroo já testou

Antes de recomeçar do zero, ele treinou seis gerações no pipeline antigo. O que ficou registrado em `docs/LEARNED_MODEL_LINEAGE.md`:

| Geração | O que mudou | Resultado |  |
|---|---|---|---|
| Gen 2 | Rede escolhe as jogadas, heurística avalia | Última campeã de arena | campeã |
| Gen 3 | Novo formato de observação | Só ponto de partida, nunca foi à arena |  |
| Gen 4 | Primeira filha treinada no formato novo | Perdeu de 0 a 16 para a Gen 2 | reprovada |
| Gen 5 | Avaliação ao fim de cada turno completo, 64 partidas | Escolha de jogadas piorou antes da arena | reprovada |
| Gen 6 | 256 partidas, foco em aprender o value | O value aprendeu algo (Brier 0,209 contra 0,25 de um chute neutro), mais nítido depois da rodada 6. A escolha de jogadas não melhorou e perdeu para a Gen 2. | reprovada |

Dois números mostram o custo. Oito partidas com 32 simulações por decisão levaram cerca de 83 minutos. E partidas entre dois bots iguais chegaram a 84 rodadas e estouraram o limite de uma hora, sem vencedor.

Depois disso ele jogou fora o pipeline e reescreveu tudo (“Gen1”) com contratos rígidos: sem vazamento de informação oculta, seeds de teste nunca usadas no treino, partidas incompletas descartadas. Essas regras valem a pena. O que faltava era o resto: não havia comando de linha nem loop automático, e nenhuma partida Gen1 tinha sido gerada. Em 29/11 geramos as primeiras, no formato compacto; o loop automático ainda falta.

Os pesos das gerações antigas ficaram na máquina dele, e o código que lia esse formato foi removido. Recomeçamos do bootstrap.

## Por que é lento, e como acelerar aqui

O tempo vai quase todo para o motor de regras, que roda em Python: cada decisão do bot simula centenas de continuações, e cada uma copia o estado do jogo e avança as regras. A rede é pequena. Por isso a GPU sozinha não resolve: ela acelera a parte que hoje quase não pesa. Esta é a ordem que eu seguiria, da maior alavanca para a menor:

### Medir uma partida antes de otimizar — feito em 28/11

Profiler numa rodada LONG de ISMCTS × ISMCTS. A maior parte do tempo não ia para a busca em si, e sim para a heurística que joga as continuações: para avaliar um fast travel ela testava as 572 casas do mapa e refazia, em cada uma, a mesma checagem de zonas seguras. Em segundo lugar vinha a checagem de topologia (Nebkher), feita para toda casa mesmo sem nenhum efeito de topologia em jogo.

Corrigidos os dois, a mesma rodada ficou 2,1–2,2× mais rápida e a partida sai idêntica, lance por lance, com a mesma seed.

Uma rodada LONG com 8 simulações por decisão custa 27 s no 1v1, 3,6 min no 2v2 e 10,3 min no 3v3; com 32 simulações, 15 min no 2v2 e 38 min no 3v3. O custo cresce bem mais rápido que o número de heróis, porque cada simulação joga duas rodadas inteiras com todos eles.

### Uma partida por núcleo — feito em 28/11

O executor Gen1 jogava as partidas uma de cada vez, em 1 dos 16 núcleos. Agora joga várias ao mesmo tempo, uma por processo, e o resultado sai idêntico ao da versão em série. Um comando monta a rodada de treino sorteando heróis do pool em 2v2 e 3v3.

O primeiro teste parou numa partida com Min: o bot respondia a escolha de caminho pelas minas com o número 0, o motor só aceitava o texto "0" e perguntava de novo, sem fim. Corrigido no motor. E uma partida que não termina agora é pulada e registrada, em vez de derrubar a rodada inteira.

O teste também mostrou o próximo gargalo: depois de jogadas, as partidas são validadas e indexadas para o treino num processo só, e uma partida 2v2 curta levou uns 6 minutos nisso. Quase todo o tempo vai em checagens repetidas, por exemplo a que confere se cada número do tabuleiro é finito, feita em Python, valor por valor.

A raiz é o formato: cada decisão gravada leva uma foto completa do tabuleiro em texto, cerca de 740 KB. Uma partida 2v2 curta vira 0,5 a 1,7 GB de texto (o arquivo compactado tem só 1 a 4 MB), e uma 3v3 LONG passa de 6 GB. Depois de jogada, a partida é relida e revalidada umas 6 vezes, sempre num núcleo só. A saída é converter cada decisão em tensores compactos no próprio processo que jogou a partida, em paralelo, e treinar direto deles. **Feito em 29/11:** 3,2 KB por decisão e nenhuma preparação depois.

Cada partida ocupa cerca de 110 MB de RAM, então 16 em paralelo cabem com folga. O limite é núcleo, não memória.

### Treinar no formato do grupo: 2v2 e 3v3, LONG, heróis de um pool

Das 123 partidas registradas no Guardzin, 67 foram 3v3, 34 foram 2v2 e nenhuma 1v1. Cada partida de treino sorteia os heróis de um pool e alterna os lados. Pool inicial: os 11 mais escolhidos pelo grupo (Min, Wasp, Tigerclaw, Garrus, Brogan, Silverarrow, Swift, Xargatha, Gydion, Misa e Wuk), que somam metade das escolhas. Depois o pool cresce para os 22 que somam 80%.

**30/11, g3:** o pool passou a 18 heróis: os 11 mais escolhidos mais todos os de 1 e 2 estrelas de dificuldade (Arien, Dodger, Sabina, Bain, Rowenna, Ursafar, Whisper). Swift, Gydion e Wuk (3 e 4 estrelas) continuam porque o grupo joga muito com eles. A Cordelia é de playtest e fica fora do escopo do Gen1. Decidido: um modelo só, que aprende o que é comum a todos (lane, lacaios, defesa, posição) com todas as partidas; herói com mecânica própria que ficar fraco ganha mais partidas no treino, não um modelo separado.

A rede aceita qualquer herói, mas só aprende bem quem já jogou com ela. Treinar sempre o mesmo confronto viciaria o bot nele. O modo fica `LONG`: o `QUICK` muda vidas e ondas, e serve só para testar se o pipeline roda.

### Acelerar o motor onde o profiler apontar — feito em 28/11

Um segundo profiler, agora no 2v2, achou de novo a viagem rápida no topo (29% do tempo): a escolha de destino conferia as permissões e as zonas seguras do herói para cada uma das 572 casas. Agora confere uma vez por escolha. As zonas continuam valendo como antes: com inimigo na zona de partida não há viagem rápida, e cada casa ainda precisa estar numa zona segura, vazia e alcançável. O mesmo valeu para o filtro de alcance e para as auras que bloqueiam ações.

Também: as contas com casas do tabuleiro não revalidam mais um objeto a cada soma (2 a 4× mais rápidas), o clone do estado para a busca não copia mais as 572 casas (3,5 → 2,4 ms no 3v3), e a assinatura do estado, que serializa o jogo inteiro, não é mais recalculada quando nada mudou desde a última vez.

A mesma rodada 2v2 com 8 simulações por decisão caiu de 187 s para 84 s, e a partida termina idêntica, conferida pela assinatura do estado final com a mesma seed. Beneficia o bot ao vivo e o treino ao mesmo tempo.

### Pensar cada decisão em vários núcleos — feito em 28/11

Até aqui, o bot ao vivo pensava numa linha só do Python, que usa um núcleo por vez. Agora cada decisão é pensada por vários processos ao mesmo tempo, cada um sorteando as próprias cartas escondidas do oponente e as próprias continuações. No fim, os votos de cada jogada são somados e ganha a mais visitada, a mesma regra de uma busca só.

Liga com `GOA2_SEARCH_WORKERS` (desligado por padrão; o servidor de teste usa 14). Cada processo ocupa uns 150 MB. Com dois bots pensando ao mesmo tempo, na fase de planejamento, os dois dividem os núcleos.

### Usar a GPU assim que o ganho dela for considerável — treino feito em 29/11

**Feito em 29/11:** os passos (1) e (2) abaixo. Na placa, um lote de 64 decisões passou de 210 para 80 ms depois de tirar uma checagem que fazia a CPU esperar a GPU 1.296 vezes por camada; a mesma mudança deixou a CPU um pouco mais rápida (380 → 300 ms). O passo (3) fica para quando houver uma rede que ganhe da heurística.

Antes, o tempo ia para jogar as partidas e preparar os dados, as duas coisas na CPU, então ligar a placa agora não encurtaria o ciclo. A ordem é: (1) dados gravados direto em tensores, que o treino lê em lotes grandes e manda para a placa sem reler texto; (2) treino na GPU, que hoje o código recusa e é uma mudança pequena, aproveitando para testar uma rede maior; (3) avaliação em lote dentro da busca, juntando numa chamada só os pedidos de todos os processos e partidas. Avaliar um tabuleiro por vez na placa seria lento pelo custo de ida e volta; centenas de uma vez cabem com folga nos 16 GB.

Com a rede atual, pequena, o ganho do treino na GPU é modesto, porque mandar os dados custa quase o mesmo que a conta. O ganho real é poder treinar uma rede bem maior no mesmo tempo. Nenhum desses números foi medido aqui ainda, e o tamanho certo da rede sai da arena, não de suposição.

É também o que mais barateia o 3v3: com uma rede que estima quem está ganhando, a simulação para de jogar duas rodadas inteiras com a heurística e passa a perguntar à rede. Antes disso, com uma partida por vez, a GPU fica esperando o Python.

### Girar a roda sozinha

Um comando que faz gerar, treinar, arena e promover em loop, retomável se cair. Desde 29/11 cada peça é um comando (gerar partidas, treinar na GPU, arena contra o bot de hoje); falta o loop que liga uma na outra.

Sem isso, cada geração depende de alguém rodando passo a passo, que é onde o fork parou.

### Melhorar o sinal de aprendizado, por etapas

Hoje a única nota é a vitória no fim, e uma jogada no turno 2 leva o mesmo crédito que uma no turno 30. O motor já registra o que dá para medir durante a partida: moedas ganhas na rodada, heróis derrotados de cada lado (você, aliado, inimigo), minions derrotados de cada lado, onda empurrada e cartas que o oponente descartou.

**Etapa 1, metas auxiliares:** a rede aprende a prever esses números como tarefa extra. O objetivo continua sendo vencer; a tarefa extra só ensina a rede a ler o tabuleiro. **Etapa 2, recompensa intermediária:** alguns desses números passam a valer pontos, com peso pequeno, e cada peso só fica se a versão com ele ganhar na arena da versão sem ele.

O risco da etapa 2 é o bot correr atrás do número em vez da vitória: farmar minion por moeda, ou jogar recuado demais se morrer custar caro. Para cada herói não jogar sozinho, a recompensa conta por time, não por herói. Tudo isso é hipótese até medir.

## Onde o código está aqui

- Remote `ludoroo` no nosso `goa2-backend`, só leitura.
- Worktree `goa2-backend.wt/ludoroo-ai`, branch `ludoroo-ai`, com o `main` dele.
- Bots: `src/automata/agents/`. Busca: `src/automata/search/ismcts/`. Rede: `src/automata/models/shared_encoder/gen1_model.py`. Treino: `src/automata/training/native_*.py`; o formato compacto em `native_npz.py`.
- Comandos: `python -m automata.scripts.gen1_selfplay_npz` (gerar partidas), `train_gen1_npz` (treinar na GPU), `gen1_arena --mode full|value|hybrid` (modelo contra o bot de hoje). Partidas e modelos em `runs/gen1/` (fora do git).
- Esta documentação: `docs/ia/bot-goa2-por-dentro.md`.
- Replays: `gen1_arena` grava cada partida em `data/replays/<id>.jsonl`, no formato do servidor, e o resultado guarda o `replay` de cada uma. O servidor de teste sobe com `GOA2_REPLAY_API=1` para o visualizador do jogo abrir esses arquivos.
- Acompanhamento ao vivo: `runs/scripts/status_page.py` (fora do git, como o resto de `runs/`), servindo na porta 8030; só lê `runs/gen1`, recarrega a cada minuto e mostra alertas (geração parada, Mac sem copiar, nenhuma partida nova em 30 min, erro nos logs, pouco disco).
- A branch `ludoroo-ai` fica publicada no nosso fork (`jonathangoncalves/goa2-backend`, branch `ludoroo-ai`) desde 30/11, com o `main` do fork igualado ao upstream (PedroVIOliv). Ela contém todo o upstream e mais 93 commits (do ludoroo e nossos). Trazer para o upstream é uma PR grande, para depois de a rede ganhar do bot de hoje.

