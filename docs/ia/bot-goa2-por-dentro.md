# Bot do GoA2 por dentro

> Documento vivo do trabalho de IA no fork ludoroo (branch `ludoroo-ai`). Fica no git; a página no claude.ai é só uma cópia opcional.
> **Regra:** cada fato (decisão, número medido, resultado) mora no corpo, na seção do assunto, no estado atual. O que ficou velho é substituído ou vira uma nota curta de histórico, sem empilhar. O "O que mudou", logo abaixo, só diz em uma linha o que mudou e em que seção.

O fork do ludoroo veio com três bots que já jogavam e um pipeline de treino que nunca tinha rodado até o fim. Desde 28/11 deixamos o bot jogável, geramos ~7.800 partidas e treinamos várias redes. Aqui está como cada peça funciona, o que medimos e o que decidimos.

## O que mudou

Uma linha por versão, a mais recente primeiro. O detalhe está na seção indicada.

- **v114 · 09/12** — Treino misturado (degrau 1 + 2): d2b-m2 julga melhor que a h3-b (75,3%), mas empata na régua de 9 (25 de 60); a trava não deixa a rede trocar lances nem com 32 simulações, então a régua só mede desempates; tudo pausado até o motor em Rust (→ Onde estamos, Treinos e resultados, Confrontos, Decisões).
- **v113 · 08/12** — Primeiras redes do degrau 2 pelo hybrid (d2b-a, a2, a3) imitam os lances mas julgam pior que a h3-b: poucas partidas; régua nova com 9 simulações fixas (h3-b: 27 de 60); medições E1 e E1b de onde a rede discordaria da regra de bolso (→ Treinos e resultados, Confrontos, Decisões).
- **v112 · 07/12** — O hybrid com 9 simulações nunca troca a favorita da regra de bolso, só desempata; a geração pula a busca quando a favorita é única (mesmos lances, busca 2,2× mais rápida); portão 52 de 60 (→ Defeitos achados na geração).
- **v111 · 07/12** — A busca do degrau 2 ignorava a rede e jogava quase ao acaso; corrigida (`with_learned_root`), com trava, teste e alertas; corrigida fez 52 de 120 contra a regra de bolso, então o degrau 2 passa a ser jogado pelo hybrid (`--hybrid`); partidas d2a e d2a-a fora do treino (→ Defeitos achados na geração, Confrontos, Decisões).
- **v110 · 06/12** — Arena da h3-b: 35 de 60, a primeira rede acima do bot de referência (sem prova ainda); a h3-b é o bot do servidor; correção do Razzle no degrau 2 (→ Confrontos).
- **v109 · 06/12** — Sexta rede (h3-b, 32 heróis): imitação 78,9% (81,1% sem os upgrades), quem ganha 74,2%; upgrade segue no acaso; degrau 2 começou no Mac com a h3-b (→ Treinos e resultados).
- **v108 · 06/12** — Degrau 2 12% mais rápido, mesmos lances: o caro era traduzir a posição para a rede, não a rede (→ Velocidade).
- **v107 · 06/12** — Corpo a corpo +4,0 x à distância −6,7 na força dos heróis (correlação −0,54); vira régua do ciclo (→ Força dos heróis).
- **v106 · 06/12** — Decisões suas: Find Familiar copiada mostra as magias a quem copia (opção A, partidas não são mais puladas); onde parar fica para o aprendizado (→ Decisões do Jonathan).
- **v105 · 06/12** — Arena da h3-a: 27 de 60 (45%), no nível do bot de referência; h3-b treina com 12.000 partidas (→ Confrontos, Treinos e resultados).
- **v104 · 06/12** — Quinta rede (h3-a, 32 heróis, 3.066 partidas): imitação 76,6% (igual à h2-a, com a carta melhor), quem ganha 70,3%, upgrade quase no acaso ainda; arena dela contra o bot de referência rodando; carregamento antecipado no treino tentado e desfeito (→ Treinos e resultados, Treino na placa de vídeo).
- **v103 · 06/12** — Por que o NebKher é o mais fraco: termina colado no inimigo e morre no turno seguinte; corrigidas a cor sempre azul e a ilusão sorteada do Phantasmal (fora da h3); três mudanças para você decidir (→ Força dos heróis).
- **v102 · 06/12** — Degrau 2 com o upgrade: o bot de busca escolhe por ensaio e grava a lição, como no degrau 1; h3 gerando nas duas máquinas, sem falhas desde a correção da Razzle; montagem do grafo −4,5% (→ Formato de gravação, Gravar custa mais que jogar).
- **v101 · 06/12** — Sua escolha A: habilidade cuja condição depende de heróis inimigos conta como aberta (Dodger 38,6% → 43,8%, Whisper 51,5% → 55,0%); próxima geração, h3, com os 32 heróis (→ A regra de bolso hoje, As gerações).
- **v100 · 06/12** — O upgrade entra no aprendizado: as partidas do degrau 1 escolhem por ensaio e gravam cada escolha como lição, com as notas do ensaio de gabarito; partida +45% por rodada (já com −10% das ligações fixas guardadas), para você decidir (→ Formato de gravação, Gravar custa mais que jogar).
- **v99 · 06/12** — Varredura depois das correções: forças mais próximas (desvio 15,1 → 11,6); quedas de Brynn, Dodger e Whisper explicadas; confronto especial entre heróis não aparece além do acaso (→ Força dos heróis).
- **v98 · 05/12** — Decisão sua: toda escolha do jogo é estratégia, nenhuma fica de fora; a tratar, o upgrade (a risada do NebKher e o draft você já ponderou).
- **v97 · 05/12** — As correções da varredura dos heróis: upgrade por ensaio, defesa com texto ensaiada, peça da Razzle, Combat Reflexes, habilidade com condição que falha, leitura adiante, passo do inimigo recusado, exposição; motor mais rápido nos ensaios.
- **v96 · 05/12** — Força dos 32 heróis na varredura equilibrada e investigação dos 9 extremos: nenhum bug de motor; upgrade e leitura da defesa são os erros que mais pesam.
- **v95 · 05/12** — Varredura equilibrada dos 32 heróis rodando (6.400 partidas de regra de bolso, 320 com a busca), parciais na página de acompanhamento, seção Heróis.
- **v94 · 05/12** — Wuk (árvores) e Trinkets (torreta) entram na regra das peças (→ A regra de bolso hoje).
- **v93 · 05/12** — Mortimer testado nas 6 partidas da varredura: zumbis na luta desde o round 1 e 4 vitórias em 6 (antes 2) (→ A regra de bolso hoje).
- **v92 · 05/12** — Mortimer chama os zumbis para a luta, com a mesma regra do Pyro do Widget, que passa a contar o Pyro longe da luta como ausente (→ A regra de bolso hoje).
- **v91 · 05/12** — Partida de Brynn: a Tali limpou o Pyro do Widget e morreu sem defender; corrigidos fichas pelo dono, recuperar carta, ajudar aliado e morrer só com evidência forte (→ Partidas avaliadas com você, A regra de bolso hoje).
- **v90 · 05/12** — A rede passa a saber se a moeda de iniciativa está com ela (antes só via a cor, sem saber a própria) (→ O que a rede enxerga).
- **v89 · 05/12** — Widget chama o Pyro perto da luta: empurrão na Dragon Bond enquanto o Pyro está fora e a luta está ao alcance (→ A regra de bolso hoje).
- **v88 · 05/12** — Tabela v5: a rede passa a ver as runas do Snorri, qual em cada turno e qual está ativa (→ O que a rede enxerga).
- **v87 · 05/12** — Regra nova sua: cada piora de velocidade vem com uma melhora. A primeira: partidas automáticas sem as cópias de "desfazer", ~19% mais rápidas, mesmos lances (→ Velocidade).
- **v86 · 05/12** — Quanto vale cada coisa nas partidas do degrau 1: moedas e upgrades pesam no começo e somem no fim; a onda, com vidas iguais, não pesa (→ A nota no fim da simulação).
- **v85 · 05/12** — Regra da praia revertida, a seu pedido (→ Decisões do Jonathan, Partidas avaliadas com você).
- **v84 · 05/12** — A regra da praia é proposta minha, não decisão sua (eu tinha registrado como aprovada) (→ A regra de bolso hoje, Partidas avaliadas com você).
- **v83 · 05/12** — Por que o NebKher morreu sem defender (renascer o trazia de volta à praia) e a regra da praia: com a luta na própria praia, quem está longe volta (→ Partidas avaliadas com você, A regra de bolso hoje).
- **v82 · 05/12** — Partidas com heróis novos (Emmitt): os erros de cada uma e a vitória de `fd88f5cd1711` (→ Partidas avaliadas com você).
- **v81 · 05/12** — Modos de "escolha um" e feitiços testados numa cópia do jogo, com 1 em 4 sorteado (Trinkets sem matar o pesado, Gydion lançando o primeiro feitiço) (→ A regra de bolso hoje, Decisões do Jonathan).
- **v80 · 05/12** — Na própria base, com a luta longe, sair ganha de habilidade (Tali presa na base) (→ A regra de bolso hoje, Decisões do Jonathan).
- **v79 · 05/12** — Varredura dos 32 heróis: o que marca e o resultado das 2.000 partidas só de regra de bolso (→ Como evitamos falhas silenciosas).
- **v78 · 05/12** — Pesado imune não atrai mais, nem a uma morte de abrir: três bots parados no pesado sem matar o protetor (→ A regra de bolso hoje, Decisões do Jonathan).
- **v77 · 05/12** — Geração parada até corrigir os heróis novos; NebKher ri sem ser perguntado; lista das perguntas de sim/não que sobram (→ A regra de bolso hoje, Geração de partidas, Decisões do Jonathan).
- **v76 · 05/12** — Sim/não prefere "sim" (NebKher sem rir); o round 2 da partida de teste foi jogado antes das correções da v75 (→ A regra de bolso hoje).
- **v75 · 05/12** — Correções da partida com heróis novos: Razzle sai da base, habilidade que não muda nada vale zero, e a busca volta a ouvir a regra de bolso depois de descartar a favorita (→ A busca, A regra de bolso hoje).
- **v74 · 05/12** — Partidas da h1 (tabela v3) apagadas, com o seu ok (→ Treinos e resultados, Geração de partidas).
- **v73 · 05/12** — Degrau 1 aprovado (h2-b: 84% de imitação, carta 72%, defesa 96%); partidas da tabela cega apagadas; a busca só contraria a regra de bolso com 8+ simulações em cada opção (Mrak parado na base) (→ Treinos e resultados, A busca).
- **v72 · 05/12** — Decidido: os outros 14 heróis entram ainda no degrau 1 (→ Decisões do Jonathan).
- **v71 · 05/12** — Tabela v4 resolve a defesa (54% → 96%, no teto); escolha de carta caiu para 53% nesta rodada, provavelmente treino curto; degrau 1 aguarda a h2-b (→ Treinos e resultados).
- **v70 · 04/12** — Segunda rede do degrau 1: carta 72% (perto do teto), defesa parada em 54%; tabela v4 leva à rede os números da pergunta (valor do ataque, defesa de cada carta, valor de cada ação); geração h2 e treinos do fim de semana (→ O que a rede enxerga, Treinos e resultados, Geração de partidas).
- **v69 · 04/12** — Ideias para quando o modelo estiver sólido: jogar contra ele, níveis de dificuldade e chance de vitória ao vivo (→ Para quando tivermos um modelo sólido).
- **v68 · 04/12** — Primeira rede do degrau 1: imita a regra de bolso em 72% (teto ~79%), acerta quem ganha em 78%; escolha de carta ainda em 52% (→ Treinos e resultados).
- **v67 · 04/12** — Suas decisões das 14h30: apagar as partidas antigas quando o degrau 1 for aprovado; relações entre unidades só depois do treino (→ Decisões do Jonathan).
- **v66 · 04/12** — Mais duas suposições escondidas achadas e corrigidas: coluna fixa no treino e página de acompanhamento cega para a h1 (→ Como evitamos falhas silenciosas).
- **v65 · 04/12** — Gravação ~1,5× mais rápida, gravando exatamente o mesmo (→ Velocidade).
- **v64 · 04/12** — Degrau 1 começou às 12h35 nas duas máquinas: regra de bolso contra regra de bolso, gravando a escolha dela, quem ganha e a lista de lances (→ Geração de partidas, Velocidade).
- **v63 · 04/12** — Documento reorganizado por assunto, com changelog curto; achado da rede cega (a tradução perdia quase tudo das cartas), tabela v3 que corrige e plano por degraus (→ O que a rede enxerga, Como evitamos falhas silenciosas, Onde estamos).
- **v62 · 04/12** — Geração g7, sem gabarito, começou às 11h27 (→ Geração de partidas).
- **v61 · 04/12** — Geração g6 parada às 11h25 com 293 partidas (→ Geração de partidas).
- **v60 · 04/12** — Primeiro treino na g6 (`policy-exp-i`): não aprendeu as jogadas, 38,4% contra 42,3% (→ Treinos e resultados, Gabarito de jogadas).
- **v59 · 04/12** — Gabarito 14% mais rápido, com os mesmos resultados (→ Velocidade).
- **v58 · 04/12** — Onde o gabarito gasta o tempo (→ Velocidade).
- **v57 · 03/12** — O gabarito de 16 simulações é 96% do tempo da g6; a g6 segue igual até o primeiro treino (→ Gabarito de jogadas).
- **v56 · 03/12** — A rede 2× mais larga aprende o mesmo (→ Treinos e resultados).
- **v55 · 03/12** — Bot que lê as cartas venceu 35 de 60; PC entra na g6; `--merge-chunks` (→ Treinos e resultados, Velocidade).
- **v54 · 03/12** — Treinar mais nas partidas antigas não ajuda (→ Treinos e resultados).
- **v53 · 03/12** — Geração g6 começou, com gabarito de 16 simulações (→ Geração de partidas).
- **v52 · 03/12** — Testes em paralelo e posições inimigas calculadas uma vez: simulação 1,9× mais rápida (→ Velocidade).
- **v51 · 03/12** — Checagem de progresso barata, cópia de carta leve e treino com os lotes juntos (→ Velocidade).
- **v50 · 03/12** — Onde vai o tempo da simulação e do treino (→ Velocidade).
- **v49 · 03/12** — Trava dos bots ao vivo de 2 para 3 desvios (→ Bot ao vivo).
- **v48 · 03/12** — Com 14 partidas, a rede decora (→ Treinos e resultados).
- **v47 · 03/12** — Turnos parados da 10ª partida: a causa é a trava (→ Partidas avaliadas com você).
- **v46 · 03/12** — Teste "a rede consegue decorar o gabarito?" (→ Treinos e resultados).
- **v45 · 03/12** — Décima partida, a primeira com os bots lendo as cartas (→ Partidas avaliadas com você).
- **v44 · 03/12** — Nomes: bot de referência, bot híbrido, a rede (→ Palavras usadas aqui, Bot ao vivo).
- **v43 · 03/12** — Leitura das cartas, passo 2: nas simulações; cartas jogadas com erro de 120 para 7 (→ Bot ao vivo).
- **v42 · 03/12** — Leitura das cartas, passo 1; geração parada (→ Bot ao vivo).
- **v41 · 03/12** — Auditoria das cartas: a nota rápida errava 11,5% (→ Bot ao vivo).
- **v40 · 03/12** — Partida de Ursafar: Blink Strike sem alvo (→ Partidas avaliadas com você).
- **v39 · 03/12** — Gabarito de 16 simulações por opção: a melhor jogada se repete 64% (→ Gabarito de jogadas).
- **v38 · 02/12** — Retreino com 629 partidas não melhora as jogadas (→ Treinos e resultados).
- **v37 · 02/12** — Regra do avanço até um inimigo confirmada (→ Decisões do Jonathan).
- **v36 · 02/12** — Nona partida; Reload! e mira das cartas corrigidas (→ Partidas avaliadas com você).
- **v35 · 02/12** — Oitava partida, a primeira contra o bot híbrido (→ Partidas avaliadas com você).
- **v34 · 02/12** — Primeiros treinos de jogadas com gabarito: 43,6% (→ Treinos e resultados).
- **v33 · 02/12** — Nota ajustada empatou; gabarito pareado pronto; g5p (→ Bot ao vivo, Gabarito de jogadas, Geração de partidas).
- **v32 · 01/12** — Tigerclaw envenena o aliado: não interferir; gráficos na página (→ Partidas avaliadas com você).
- **v31 · 01/12** — Tarefas extras ligadas por padrão (→ Treinos e resultados).
- **v30 · 01/12** — Sétima partida e a wave esquecida; nota ajustada pelos dados (→ Partidas avaliadas com você, Bot ao vivo).
- **v29 · 01/12** — "Escolha um" corrigido (→ Partidas avaliadas com você).
- **v28 · 01/12** — Gerar com 8 simulações em vez de 32; plano do KataGo e do Gumbel (→ Geração de partidas, Gabarito de jogadas).
- **v27 · 01/12** — Rede com 2.103 partidas: 68,8% (→ Treinos e resultados).
- **v26 · 01/12** — Causa de a rede não aprender jogadas: visitas planas (→ Gabarito de jogadas).
- **v25 · 01/12** — Bot híbrido empatou com o bot de referência, 31 de 60 (→ Treinos e resultados).
- **v24 · 30/11** — Confrontos viram replay (→ Onde o código está).
- **v23 · 30/11** — Curva de aprendizado (→ Treinos e resultados).
- **v22 · 30/11** — Rede com 982 partidas: 67,6%; todo treino grava a divisão (→ Treinos e resultados).
- **v21 · 30/11** — Correção: o Mac já roda no Python 3.14 (→ Geração de partidas).
- **v20 · 30/11** — Um modelo só; g3 com 18 heróis (→ Geração de partidas, Decisões do Jonathan).
- **v19 · 30/11** — Página de acompanhamento na porta 8030 (→ Onde o código está).
- **v18 · 30/11** — Branch publicada no fork; 13 de 16 núcleos de dia (→ Onde o código está, Geração de partidas).
- **v17 · 30/11** — Documentação no git; quinta partida; herói e lacaio valem o mesmo (→ Partidas avaliadas com você).
- **v16 · 30/11** — Primeira volta do aprendizado; Mac entra; Python 3.14 (→ Treinos e resultados, Velocidade).
- **v15 · 29/11** — Terceira e quarta partidas; fim dos ajustes à mão; gravação compacta; g0 (→ Partidas avaliadas com você, Geração de partidas).
- **v14 · 29/11** — Motor sem ataque sem alvo; treino do ludoroo lento; rede pequena empatou 51 a 49 (→ Partidas avaliadas com você, Treinos e resultados).
- **v13 · 29/11** — Segunda partida; dicas fracas no bot ao vivo (→ Partidas avaliadas com você, Bot ao vivo).
- **v12 · 28/11** — Primeira partida; regra de bolso só com regras de erro (→ Partidas avaliadas com você, Bot ao vivo).
- **v11 · 28/11** — Placa de vídeo no roteiro (→ Velocidade).
- **v10 · 28/11** — Motor 2,2× mais rápido e busca em vários núcleos (→ Velocidade).
- **v9 · 28/11** — Roteiro em 3 interações; estado compacto adiado (→ Onde estamos, Decisões do Jonathan).
- **v8 · 28/11** — Piloto parado: 740 KB por decisão (→ Geração de partidas).
- **v7 · 28/11** — Upstream trazido; minas da Min; piloto de 16 partidas (→ Geração de partidas).
- **v6 · 28/11** — Gerador de partidas em paralelo (→ Velocidade).
- **v5 · 28/11** — Treino em 2v2 e 3v3 com pool do Guardzin (→ Geração de partidas).
- **v4 · 28/11** — Bot ao vivo pensa 5 s por decisão (→ Bot ao vivo).
- **v3 · 28/11** — Profiler e duas otimizações do motor, 2,1–2,2× (→ Velocidade).
- **v2 · 28/11** — Treinar sempre em LONG; sinal em duas etapas (→ Decisões do Jonathan).
- **v1 · 28/11** — Primeira versão: como os bots pensam, ciclo de treino, o que o ludoroo testou (→ Como o bot funciona, O que o ludoroo já testou).

### Palavras usadas aqui

| Palavra | O que quer dizer |
|---|---|
| Regra de bolso | As regras escritas à mão que escolhem uma jogada olhando só a decisão atual. No código, "heurística". |
| Busca | Antes de jogar, o bot imagina várias continuações e fica com a que deu melhor (o ISMCTS). |
| Simulação | Uma continuação imaginada: a busca joga 2 rodadas inteiras com a regra de bolso e dá uma nota no fim. |
| Bot de referência | A busca com a regra de bolso dentro das simulações e a "nota de material" no fim (vidas, moedas, lacaios). É a régua dos confrontos. No texto antigo, "bot de hoje". |
| Bot híbrido | O mesmo, mas quem dá a nota no fim de cada simulação é a rede. Joga no servidor desde 02/12. |
| A rede | O programa treinado com as partidas. Olha o tabuleiro e dá duas respostas: a chance de vitória e quais jogadas parecem boas. |
| Tradução, tabela | Como o jogo vira números para a rede ler (em inglês, *schema* de tensores). |
| Gabarito | O alvo de jogadas que a rede tenta imitar em cada decisão. |
| Partidas separadas | Partidas que a rede não vê no treino; servem só para medir. |
| Acaso | O acerto de quem escolhe uma opção por sorteio. |
| Confronto, arena | Pares de partidas entre dois bots, com os lados trocados. Em 60 partidas, vitória clara pede 38. |
| R3T2 | Rodada 3, turno 2. |

## Onde estamos

**Em 09/12: pausado até o motor em Rust (sua decisão).** No Python cada medida custa horas; o trabalho do bot volta quando o motor em Rust estiver pronto.

- **Redes:** a h3-b (degrau 1) é o bot do servidor 8018. A d2b-m2 (degrau 1 + degrau 2 misturados) julga quem ganha melhor (75,3% contra 73,8%), mas não foi promovida: nenhuma régua até agora consegue mostrar se isso vira vitória.
- **Por quê:** a trava só deixa a busca contrariar a regra de bolso com 8 visitas na favorita e na concorrente e vantagem de 3 erros padrão. Com 9 simulações isso é impossível; com 32 aconteceu 0 vezes em 162 decisões comparáveis (07/12). Na prática os dois lados da arena e a geração jogam a regra de bolso, e a rede só desempata.
- **Por onde retomar:** o duelo pareado (mesmas cartas ocultas e mesmas sortes para as opções) é o único jeito medido de a rede trocar lances com segurança: no E1b, ~2,8 lances claramente melhores por partida, só nas decisões quase indecisas, a ~42 min a mais por partida no Python. Com simulações baratas, entra na geração e na régua.
- **Partidas:** d2b encerrada em 2.384 (09/12). As ~7.800 antigas (g0 a g7) não servem para a rede nova e esperam o seu ok para serem apagadas: 34 GB no PC, 0,4 GB no Mac.

**O que já se sabe, medido com a tradução cega:**

- A nota de quem ganha funciona: a rede acerta ~70% (melhor marca: 70,3%). Usada no fim das simulações, empatou com o bot de referência (31 de 60).
- As jogadas não: 42,3% de acerto contra 33,8% do acaso, abaixo da regra boba "sempre a 1ª opção" (47,8%).
- Os bots melhoraram muito com correções no motor e na regra de bolso, sobretudo quando passaram a ler as cartas (03/12). Nas suas palavras: "uma diferença absurda na qualidade das jogadas".

### Plano por degraus (decidido com você em 04/12)

Começar pela geração mais simples e só subir quando o degrau de baixo passar na checagem dele.

| Degrau | Partidas | O que a rede aprende | Passa se |
|---|---|---|---|
| 0 | nenhuma | — | a checagem da tradução passa com os 32 heróis. **Feito em 04/12.** |
| 1 | regra de bolso contra regra de bolso (~6 s por partida para jogar). **Gerando desde 04/12 12h35 (h1).** | imitar a regra de bolso e prever quem ganha | imitar com acerto alto em todo tipo de decisão. A regra de bolso decide só com o que o jogador vê, então uma rede que vê tudo deve conseguir copiá-la. |
| 2 | com busca (8 simulações), sem gabarito | o que a busca escolheu e quem ganhou | superar o degrau 1 e as regras bobas, e ganhar do bot de referência na arena |
| 3 | gabarito caro | o gabarito | só entra se o degrau 2 mostrar que o limite é o gabarito |

### O caminho até aqui

| Quando | Etapa | Resultado |
|---|---|---|
| 28/11 | Motor mais rápido e cada decisão pensada em vários núcleos | 3v3: de 3 para 76 simulações por decisão (→ Velocidade) |
| 28–29/11 | Você joga contra o bot e aponta as jogadas ruins | bot jogável; depois da 4ª partida, fim dos ajustes à mão |
| 29/11 | Gravação compacta e treino na placa de vídeo | g0 gerada e treinada |
| 29/11–01/12 | Gerações g0 a g4, curva de aprendizado | nota de quem ganha ~70%; jogadas paradas |
| 01–02/12 | Diagnóstico das jogadas e gabarito tirado das notas | g5p; acerto de jogadas 43,6% |
| 02/12 | Bot híbrido no servidor | empate com o bot de referência |
| 03/12 | Bots leem as cartas; simulação 1,9× mais rápida | 35 de 60 contra o bot que não lê; g6 |
| 03–04/12 | Testes: decorar, treinar mais, rede maior, gabarito de 16 simulações | nada ensinou as jogadas |
| 04/12 | Achado da rede cega; tabela v3 | recomeço pelos degraus |

**Ainda não existe** o laço automático gerar → treinar → arena → promover, retomável se cair. Cada peça é um comando separado (gerar partidas, treinar na placa, confronto), e cada geração depende de alguém rodando passo a passo, que é onde o fork tinha parado. Estimativa de 29/11: prazo incerto, semanas para a rede superar uma busca bem afinada.

## O que a rede enxerga

**Como ela lê o tabuleiro.** A rede trata a partida como um grafo: heróis, lacaios, casas e cartas (e também efeitos em jogo, marcadores e fichas) viram peças, e vizinhança, alcance e time viram ligações entre elas. Cada peça chega como uma lista de números, montada pela tradução. A rede só recebe o que aquele jogador poderia ver, igual à busca.

### O achado de 04/12: a rede estava cega

A tradução que a rede usava (tabela v2, herdada do fork do ludoroo, em `src/automata/models/shared_encoder/schema/feature_schema.py`) tem, para cada categoria, a lista dos valores que conhece. Todo valor fora da lista vira "desconhecido". Várias listas estavam vazias:

| O quê | Como chegava à rede |
|---|---|
| Cartas: área (mão, descarte, baralho), nome, efeito, cor, nível, tipo de ação (ataque, movimento, habilidade), estado e item | sempre "desconhecido" |
| Ações secundárias da carta (defesa, movimento) | só quantas eram, sem os valores |
| Efeitos em jogo: tipo e atributo | "desconhecido" |
| Marcadores, tipo de ficha, tipo de entidade | "desconhecido" |
| Nome do herói | só 4 na lista (Razzle, Wasp, Arien, Brogan); os outros, "desconhecido" |
| Tipo de partida | a lista tinha QUICK e STANDARD; o jogo usa LONG, que chegava sempre "desconhecido" |
| Fase | a lista tinha END; faltavam REVELATION, CLEANUP, LEVEL_UP e GAME_OVER |
| Lacaios | faltava o pesado (HEAVY) |
| Mapas | faltavam magma_and_ice e vexing_cliffs_v2 |
| Iniciativa, valor e alcance da carta; vida, posição, aliado ou inimigo, lacaios, onda | certo |

Os quatro itens de tipo de partida, fase, lacaio pesado e mapas foram pegos pela checagem nova. Na prática, a rede sabia onde cada um estava e quanta vida tinha, mas não sabia que carta era qual: via iniciativa, valor e alcance, sem nome, cor, tipo de ação nem efeito.

**A medição que revelou.** Rede `policy-exp-e`, nas 29 partidas separadas da g6 (3.754 decisões com gabarito). "Acerto" = a favorita da rede é a favorita do gabarito. Comparada com o acaso e com a regra boba "sempre a 1ª opção":

| Tipo de pergunta | Decisões | Rede | Acaso | Sempre a 1ª |
|---|---|---|---|---|
| Escolher a ação da carta (CHOOSE_ACTION) | 1.502 | 49,9% | 35,4% | 57,5% |
| Carta do planejamento | 1.375 | 29,7% | 31,1% | 34,0% |
| Escolher casa (SELECT_HEX) | 300 | 26,0% | 21,7% | 34,3% |
| Escolher unidade | 128 | 57,0% | 42,6% | 64,8% |
| Escolher quem age | 114 | 86,0% | 49,6% | 88,6% |
| Carta ou passar | 95 | 56,8% | 32,3% | 52,6% |
| **Total** | **3.754** | **42,3%** | **33,8%** | **47,8%** |

A rede perde para "sempre a 1ª opção" em quase todo tipo, e na carta do planejamento fica abaixo do acaso. Pela certeza do gabarito (peso da opção favorita):

| Gabarito | Parte das decisões | Rede | Acaso |
|---|---|---|---|
| fraco (abaixo de 0,4) | 41,0% | 31,3% | 25,1% |
| médio (0,4 a 0,6) | 39,9% | 50,7% | 38,6% |
| firme (0,6 ou mais) | 19,2% | 48,5% | 42,2% |

**O que isso explica:** por que mais partidas, treino mais longo, rede maior e gabarito melhor não adiantaram (→ Treinos e resultados), e por que a previsão de quem ganha empacou em ~70%. Todos os resultados de treino deste documento foram medidos com essa tradução cega.

**Consequência para as partidas gravadas.** As ~7.800 partidas (g0 a g7) guardam só a tradução já feita, com os "desconhecidos", e não guardam a lista de lances. Sem os lances não dá para refazer a tradução, então elas não servem para a rede nova.

### A correção: tabela v3

- Nome: `goa2-tensor-features-v3`. A tabela da nota de quem ganha virou `goa2-stable-value-tensor-v2`.
- Listas congeladas em `src/automata/models/shared_encoder/schema/vocabulary_v3.py`: 35 nomes de herói (os 32 do jogo, a Cordelia de playtest e os heróis de teste Knight e Rogue), 625 efeitos de carta e de magia, e as listas dos tipos do motor. Uma trava impede subir código com um tipo novo do motor que esteja fora da lista.
- As cartas passam a ter ataque, defesa e movimento secundários com valor. Os efeitos ganham forma, quem afetam e alcance.
- Teste permanente `tests/automata/test_encoding_coverage.py` (roda em ~20 s): joga partidas da regra de bolso com os 32 heróis e falha se algum valor real chegar como "desconhecido" ou se algum campo ficar sempre igual (fora de uma lista explícita de exceções).
- A v3 não deixou a gravação mais lenta (→ Velocidade).

### Tabela v4: os números da pergunta (04/12, `4118a3b`)

O motor manda, junto com cada pergunta, números que o jogador vê no site e que a regra de bolso usa para decidir, mas a tradução descartava. Levantamento em 16 partidas:

| Pergunta | O que vem junto | Agora a rede recebe |
|---|---|---|
| Defesa (carta ou passar) | valor do ataque, defesa necessária, modificador dos lacaios; para cada carta, a defesa já com bônus e a defesa impressa | tudo |
| Escolher a ação | para cada ação, o valor já calculado (com itens e efeitos) | o valor (o tipo já vinha) |
| Escolher casa | as coordenadas | já vinha |
| As outras | nada além das opções | — |

Motivo: a defesa ficou em ~54% com as duas redes da v3 (teto ~96%), mesmo com 2,7× mais partidas, enquanto a escolha de carta subiu de 52% para 72%. Sem o valor do ataque a rede não sabe quanto precisa segurar. O teste do degrau 1 confere que esses números chegam preenchidos numa partida de verdade.

### Tabela v5: as runas do Snorri e a moeda (05/12, `54ddc49`, `618bdd3`)

Até a v4, a rede via só quantas runas o Snorri tinha. Na partida `4aa7a270ccab`, a regra de bolso deu nota 0 a cada runa ao colocá-las, a busca teve 15 simulações para 4 runas (abaixo do mínimo de 8), e a nota das cartas dele não mudava com nenhuma runa: ninguém planejava em torno delas. Pela sua regra, isso é estilo, para a rede aprender, e ela precisa enxergar: cada herói agora leva a runa embaixo de cada turno (1 a 4) e a runa ativa no turno de agora (machado, pássaro, bigorna, chifre; "faltando" para quem não tem). Na mesma v5, a moeda de iniciativa: a rede recebia só a cor de quem está com ela (vermelho/azul) e nunca é informada da própria cor (os times chegam como "meu/inimigo"); agora recebe também "conosco/com eles", como a onda já chega "a favor/contra". A cor fica, porque o texto azul/laranja da Ignatia lê a face. É uma moeda só no motor; são duas traduções do mesmo dado. Tabela de decisão v5 (`2621c42428d9`), de valor v3 (`842328b1cd43`). As partidas e redes do degrau 1 (v4) deixam de carregar; serão refeitas com os heróis novos. A tradução não ficou mais lenta (58,1 → 57,4 → 58,5 ms por momento, dentro do ruído). O servidor ao vivo segue com a tabela antiga, que a rede exp-c usa.

### O que ainda fica de fora

- Nas relações entre duas unidades, os campos distância por caminho, caminho existe, linha de visão, "alcança", "ameaça" e "protege" nunca são calculados: chegam sempre vazios, desde o fork. Calcular custa velocidade (um caminho por par de unidades). Decidir depois.
- O texto da carta; a ligação do efeito à casa ou unidade de onde ele veio; os dados próprios de cada herói (*adapter features*).
- O que a regra de bolso **calcula** para escolher a carta e a rede não recebe pronto: os valores da carta com os bônus de itens e efeitos, a distância real até o inimigo contornando obstáculos e o ensaio "esta carta tem alvo legal agora?". A rede tem de deduzir isso do tabuleiro. É da mesma família das relações acima; decidir com você depois dos treinos da h2.

### Histórico curto da tradução

- 29/11: toda partida com Wuk quebrava quando ele limpava árvores, porque a tradução procurava as árvores entre as unidades. Corrigido.
- 29/11: o modelo exportado não carregava depois da primeira partida de cada processo, porque os heróis de teste Knight e Rogue entravam na lista no meio. Corrigido.
- 30/11: a Cordelia ficou fora do sorteio da g3 por ser heroína de playtest, que o formato de então não cobria. A v3 já tem o nome dela.

## Como evitamos falhas silenciosas

A rede passou dias cega sem ninguém notar, porque nada conferia o que ela recebia. A regra agora: cada etapa tem uma checagem automática que avisa quando algo sai do esperado.

| Etapa | Checagem | Situação |
|---|---|---|
| Motor | 5.614 testes; partidas de conferência (mesma seed) idênticas lance a lance depois de cada mudança (`runs/scripts/engine_parity.py`) | em uso |
| Partidas geradas | relatório por geração: vitórias de vermelho e de azul, duração, partidas travadas ou com erro | combinado em 04/12 |
| Tradução | teste de cobertura (→ O que a rede enxerga); gravar a lista de lances de cada partida, para refazer a tradução sem jogar de novo | ambos em uso desde 04/12 (a lista de lances vai no `meta.json` de cada partida do degrau 1) |
| Gabarito | testar primeiro com um gabarito de resposta conhecida: imitar a regra de bolso (degrau 1) | combinado em 04/12 |
| Treino | todo resultado comparado, por tipo de decisão, com regras bobas ("sempre a 1ª opção", regra de bolso). Rede que não as bate é alarme. | combinado em 04/12 |
| Arena | juiz final: confronto contra o bot de referência | em uso |
| Heróis (jogo sem sentido) | varredura com os 32 heróis sorteados, só regra de bolso ou com a busca do servidor, procurando os sintomas que você achou jogando (abaixo) | desde 05/12 |

A comparação com regras bobas teria pegado a cegueira já nos primeiros treinos de jogadas, em 02/12.

**Mais duas suposições escondidas, 04/12 à tarde:**
- O treino lia as "tarefas extras" por posição de coluna (o "aliado ou inimigo" do herói era a 3ª coluna). A tabela v3 tirou uma coluna dos heróis e o primeiro treino do degrau 1 parou com erro. Agora as colunas são buscadas pelo nome (`7cc07fe`), e um teste novo grava uma partida curta do degrau 1 e passa por esse cálculo antes de qualquer treino (`tests/automata/test_heuristic_generation.py`).
- A página de acompanhamento só reconhecia gerações chamadas "g" + número e contava como do Mac toda partida com semente acima de 100.000. Com a h1, ela mostrava a g7 parada e "Mac sem partidas", enquanto o Mac gerava ~620 por hora. Agora reconhece "g" e "h", e o Mac é semente a partir de 500.000 (Mac 800.000+, PC 100.000+ na h1). Lição: depois de mudar o fluxo, conferir também o que a página mostra, e não só os registros.

**Varredura dos heróis (05/12).** Jogando, você achou erros que nenhum teste pegava, porque o jogo não trava: são jogadas legais sem sentido. A varredura (`runs/scripts/sweep_heroes.py`, relatório em `sweep_report.py`, partida a partida em `sweep_drill.py`) joga partidas com heróis sorteados entre os 32 e marca:
- partida parada, pelo seu critério: ninguém morreu, ou no máximo 1 lacaio levado de cada lado;
- erro do motor ou partida travada;
- herói 3 turnos no mesmo lugar fora da zona de batalha; "ficar" quando podia agir; habilidade seguida de "pular"; dois ou mais heróis colados num pesado imune; "não" em sim/não;
- com a busca (`SWEEP_SEARCH=<segundos>`): cada vez que a busca contraria a regra de bolso, e cada vez que a busca falha e cai na regra de bolso;
- vitórias por herói (um herói muito acima ou abaixo costuma ser erro da regra de bolso com ele).

Primeira rodada, 2.000 partidas só de regra de bolso (Mac): nenhuma travou nem deu erro; só 1 parada pelo seu critério; nenhum "ficar podendo agir", "não" ou habilidade seguida de "pular" (os casos da sua partida vieram da busca). O sinal "preso fora da luta" é frequente, mas nem sempre erro: fora da zona de batalha o herói pode estar bloqueando a viagem rápida do inimigo (só se viaja entre zonas sem inimigos), como a Silverarrow na praia do adversário. Caso que era erro: a Tali renascendo na base e passando 3 turnos lá usando habilidades (a regra "habilidade ganha de andar quando há herói inimigo a até 6 casas"); corrigido (→ A regra de bolso hoje). Vitórias com a regra de bolso: Razzle 26%, Misa 30%, Tigerclaw 33%, Trinkets 36% contra Rowenna 76%, Mrak 75%, Garrus 68%, Whisper 68%.

**Força dos heróis, varredura equilibrada (05/12).** 6.400 partidas 3v3 só de regra de bolso, cada herói jogando exatamente 1.200 vezes e cada par de heróis se enfrentando 111 a 119 vezes (`runs/scripts/sweep_schedule.py` monta a escala; `sweep_strength.py` faz a conta; a seção Heróis da página de acompanhamento mostra a parcial). A "força ajustada" é quanto o herói soma à chance de vitória de um time médio, descontando parceiros e adversários (regressão logística; margem de ±3,5). Topo: Rowenna +28, Ursafar +24, Arien +22, Whisper +21. Fundo: Misa −27, Razzle −26, Tigerclaw −24, Silverarrow −18, NebKher −14. Vermelho venceu 51,4%; só 2 partidas paradas.

O que pesa, nos 32 heróis: a defesa do baralho (média +0,55, maior defesa +0,60) e o ataque médio (+0,40); movimento e iniciativa quase nada. Faz sentido com a regra de bolso sempre indo para a briga. Mas forte contra fraco não rende além da soma das forças: os 4 do topo vencem 59/78/92% contra times com 0/1/2+ dos 5 fracos, e a soma prevê 59/78/92%.

Investigação dos 9 extremos, refazendo 80 a 200 partidas de cada um (scripts e dados em scratchpad, fora do git):
- **Nenhum bug de motor** nos 9. Os 4 do topo são fortes de verdade: matam 2,2 a 2,9 heróis por partida (os outros, ~1,3). Rowenna: Feat of Bravery e Paragon of Valor batem 8–9. Ursafar: defesa alta e Angry Roar copiando o ataque. Whisper: Swift Justice cedo força o descarte, Blood Fury mata. Arien: Violent Torrent a 9 com repetição.
- **Upgrade (vale para todos):** a regra pega a cor com ataque e sempre a primeira carta do par (`_choose_upgrade`); metade das cartas II/III nunca entra em jogo nem nos dados de treino. Ajuda os fortes (as recusadas viram itens: +2 de ataque no Arien, 61%→53% sem eles; +3 de defesa no Ursafar) e afunda a Misa (fica com ataque 3; com o maior ataque do par ela vai de 28,5% a 49,5% em 200 partidas; sorteando no par, 40%).
- **Defesa lida pelo número impresso:** cartas que bloqueiam pelo texto (azuis do Tigerclaw: Dodge, Sidestep, Evade, Parry, Riposte; também Wasp, Bain, Snorri, Min) valem 0, e a Crowd Control da Razzle vale o impresso sem os +2 por peça próxima. A regra passa e o herói morre: 25% das mortes do Tigerclaw, 33% das da Razzle.
- **Outros erros claros:** a peça da Razzle que age é sorteada (metade dos ataques com várias peças sai sem alvo); Combat Reflexes do Tigerclaw esquece o passo antes do ataque na hora de agir; habilidade que não faz nada valendo como habilidade (Blend Into Shadows sem terreno, habilidades de raiva do Ursafar sem raiva); Phantasmal Warrior/Champion do NebKher move uma ilusão que não chega em ninguém (23% dos turnos de ataque); o inimigo sempre aceita o passo opcional da Throw the Gauntlet da Rowenna (dá 2 moedas a ela, ~7 por partida; não muda a vitória, mas infla o nível nos dados).
- **Testes só no herói corrigido:** Tigerclaw com 3 correções 31%→52% (120 partidas); Razzle com defesa e peça 29,5%→36,5% (200 partidas).
- **Estilo, para decidir:** a Misa se coloca ao lado de 2+ inimigos que ainda agem (−5 por herói inimigo a até 2 casas: 28,5%→37%); a Silverarrow anda até colar sem defesa na mão; peças da Razzle nascem coladas no inimigo; a jogada da praia da Silverarrow não resolve sozinha (chega à praia, mas morre igual).

**Depois das correções (05/12 23h33, código `b5394b0`, upgrade por sorteio).** As mesmas 6.400 partidas (seeds 30001+): forças mais próximas (desvio 15,1 → 11,6; margem ±3,1), rodadas 6,3 → 6,7, nenhuma parada. Topo: Rowenna +23, Ursafar +21, Mrak +19, Arien +17. Fundo: Silverarrow −19, Trinkets −18, NebKher −17, Razzle −16, Dodger −14. Maiores altas: Tigerclaw +23 (32% → 49% de vitórias), Misa +16, Snorri +15, Wuk +12, Tali +11, Brogan +11, Razzle +10. Quedas: Whisper −17, Dodger −16, Brynn −16.

**Corpo a corpo x à distância (06/12, sobre a mesma varredura):** os heróis com menos da metade dos ataques à distância somam +4,0 em média (20 heróis); os com metade ou mais, −6,7 (12 heróis); correlação −0,54 entre força e fração de ataques à distância. Dos 10 mais fortes, 1 é de distância (Bain); dos 10 mais fracos, 6. Exceções: Razzle, Min e Takahide são de perto e fracos. Leitura: a regra de bolso posiciona todo herói do mesmo jeito (perto da luta é melhor), o que serve ao corpo a corpo e expõe quem ataca de longe. Por decisão sua (06/12), onde parar fica para o aprendizado; esta diferença é a régua: se a busca com a rede aprende a posicionar, ela encolhe a cada volta do ciclo.
- **Por que caíram** (as mesmas 1.800 partidas em três versões): Brynn pelo upgrade (a regra antiga, cor com ataque e primeira carta, dava 59,7%; o sorteio, 51,8%). Dodger e Whisper pelos dois: a leitura antiga das habilidades valia +6 e +4 pontos, o upgrade antigo +6 e +7. As habilidades em jogo são condicionais e dependem dos inimigos (Death Seeker da Whisper, Death Trap e Dark Ritual do Dodger): a leitura nova está certa na hora do planejamento, mas os inimigos se movem antes de o herói agir, e a leitura otimista jogava melhor com elas. Decisão pendente.
- **Confronto especial (pergunta sua, 05/12):** para cada par, quanto um time ganhou do outro além do que as forças dos 6 em campo previam. 18 de 496 pares passam de 2 desvios (o acaso daria ~23) e 1 de 3 (Arien contra Swift; o acaso daria ~1). Com a regra de bolso dos dois lados, quem ganha de quem se explica pela força; ~115 partidas por par dão ±8 pontos, e enxergar efeitos de ~5 pontos pediria ~16 mil partidas equilibradas. A conta fica pronta para as partidas dos bots melhores.

**NebKher, o mais fraco na h3 (06/12 madrugada).** 295 partidas da h3 com ele, refeitas lance a lance (o vencedor bateu nas 295): vence 30,5%, morre 2,0 vezes por partida (aliados 1,6, adversários 1,1), derruba 0,7 herói (aliados 1,4). Sem erro de motor.
- Defesa certa: bloqueou nas 836 vezes em que tinha carta suficiente; nas 590 mortes nenhuma carta bastava (faltavam 2,4 em média). O problema é onde termina o turno: colado num herói inimigo em 34% dos turnos, e colado ele morre antes do turno seguinte em 18% (a 2 casas, 5%); 3 de cada 4 mortes vêm daí. A checagem de perigo só olha inimigos que ainda agem no mesmo turno, e a troca com ilusão nem passa por ela (fichas não têm time na regra de bolso: valem 0).
- Ilusões: 832 postas, só 11% usadas num turno seguinte; o ataque de longe do Phantasmal Sentry só estava disponível em 61 de 437 ataques.
- Ataque das cartas dele em herói passa 14% (outros heróis, 35%); em lacaio, 100%.
- **Corrigidos (`404676b`, fora da h3 em andamento):** a cor da Imbue Doubt e família era sempre BLUE (sem nota, a primeira da lista: 270 de 270), agora conta os inimigos que não mostraram aquela cor (jogadas viradas e descarte), empate sorteado; a ilusão do Phantasmal Warrior/Champion era sorteada (54 de 114 sem ataque), agora uma escolha de ficha que deixa o resto da carta sem nada a fazer vale menos (lida em cópias dos passos que esperam na pilha). Medido nas 1.200 partidas com ele da escala equilibrada, mesmas sementes: 36,8% → 38,1% (+1,3, dentro do acaso: 183 viraram para vitória, 168 para derrota). Certas, mas pequenas: o que mata o NebKher é terminar colado, que depende da mudança abaixo.
- **Decidido (06/12):** onde parar fica para o aprendizado (degrau 2), não para a regra de bolso; não entra a regra do perigo do turno seguinte. Para decidir ainda: pôr a ilusão perto de herói, não de lacaio; preferir lacaio quando o herói quase certamente bloqueia (empurrão fraco).

**Regra do Jonathan (04/12):** toda mudança no fluxo de geração é medida antes e depois, para não piorar sem decidir.

**Conferências que já existiam:**

- Toda otimização do motor é conferida jogando a mesma partida, com a mesma seed, e comparando o estado final (desde 28/11).
- Contratos do Gen1, herdados do ludoroo: nada de informação oculta vazando para a rede; seeds de teste nunca entram no treino; partidas incompletas são descartadas. Só partidas com vencedor são publicadas, e as metas conferem com as jogadas legais.
- Todo treino grava em `split.json` as partidas que usou e as que separou, e `--split` repete a divisão (desde 30/11, depois que uma medição saiu, por engano, em partidas diferentes).
- Cada partida grava a versão do código.
- A página de acompanhamento (porta 8030) avisa quando a geração para, o Mac não copia, não chega partida nova em 30 min, aparece erro nos logs ou falta disco (→ Onde o código está).

## Geração de partidas

**Formato (decidido em 28/11):** sempre LONG; 2v2 e 3v3, duas 3v3 para cada 2v2; heróis sorteados de um pool, com os lados alternados. Nada de 1v1 nem de confronto fixo, que viciaria o bot. Motivo: das 123 partidas registradas no Guardzin, 67 foram 3v3, 34 foram 2v2 e nenhuma 1v1. O QUICK muda vidas e ondas e serve só para testar se o pipeline roda. A rede aceita qualquer herói, mas só aprende bem quem já jogou com ela.

**Pool de heróis:** até a g2, os 11 mais escolhidos pelo grupo (Min, Wasp, Tigerclaw, Garrus, Brogan, Silverarrow, Swift, Xargatha, Gydion, Misa e Wuk), que somam metade das escolhas. O plano inicial era crescer para os 22 que somam 80%. Desde a g3 (30/11) são 18: os 11 mais todos os de 1 e 2 estrelas de dificuldade (Arien, Dodger, Sabina, Bain, Rowenna, Ursafar, Whisper). Swift, Gydion e Wuk (3 e 4 estrelas) ficam porque o grupo joga muito com eles. A Cordelia (playtest) ficou fora.

**Como sai a jogada:** a busca joga. Na rodada 1, a jogada é sorteada pelas visitas da busca, para variar as aberturas; depois o bot joga a melhor. A primeira tentativa da g0 sorteava todas as jogadas, e as partidas iam a 19–20 rodadas (só 1 em 54 terminou até a 10ª). Com o sorteio só na rodada 1, a mediana caiu para 12 rodadas. As 54 partidas arrastadas ficaram fora do treino.

**Simulações por lance: 32 até a g3, 8 desde a g4 (01/12).** Medido no Mac, 4 partidas por configuração, os mesmos heróis, com a geração rodando ao lado:

| Simulações por lance | Por partida | Por lance | Rodadas (média) |
|---|---|---|---|
| 32 (até a g3) | 11,7 min | ~0,65 s | 13,3 |
| **8 (g4 em diante)** | **4,4 min (2,7×)** | ~0,33 s | 9,8 |
| 1 | 3,1 min (3,8×) | ~0,25 s | 8,8 |

Ficou 8, não 1: com uma simulação só, o sorteio da primeira rodada não tem entre o que escolher, e as aberturas deixariam de variar. As partidas com 32 eram mais longas, provavelmente porque as simulações a mais só trocavam lances empatados por outros ao acaso.

### As gerações

| Geração | Quando | Partidas | Configuração | Máquinas e ritmo |
|---|---|---|---|---|
| g0 | 29/11 | 329 em 7,5 h (planejadas 330: 300 de treino, 30 de validação) | 11 heróis; 32 simulações; a busca com a regra de bolso como professora | PC, 13 núcleos |
| g1 | noite de 29 para 30/11 | +193, sem nenhuma falha (g0+g1 = 522) | igual | PC |
| g2 | 30/11 | 466 das 10h50 às 15h35 | igual | ~98 por hora: PC (11 núcleos de dia) e Mac (10). No Python 3.11, à noite, as duas faziam ~91. |
| g3 | 30/11 a 01/12 | 1.555 | 18 heróis; 32 simulações | PC e Mac |
| g4 | 01/12, desde 9h24 | 3.547 | 18 heróis; 8 simulações | PC e Mac |
| g5p | 02/12 02h34 até 03/12 | 629 no treino de 02/12 à noite (total final não anotado) | 8 simulações + gabarito de 4 simulações por opção, pareado, β 5, em 25% das decisões; professor `all-g3-aux` | ~38 por hora nas duas; PC 13 núcleos (seeds 5000+), Mac 10 (seeds 500000+) |
| g6 | 03/12 16h30 (Mac) e 17h47 (PC) até 04/12 11h25 | 293 (PC 145, Mac 148) | primeira com o bot que lê as cartas e o motor mais rápido; gabarito de 16 simulações por opção, pareado, β 10, em 25% das decisões; professor `all-g3-aux`; código `76455d5` | ~14 por hora nas duas; Mac 10 processos (seeds 600000+), PC 15 (seeds 6000+) |
| h2 (degrau 1, tabela v4) | 04/12 19h35 até 05/12 ~10h | 17.973 (parada para corrigir os heróis novos) | igual à h1, com a tabela v4; código `4118a3b` | Mac 10 processos (seeds 820000+, até 20.000 partidas, ~48 GB lá); PC 15 com os 16 núcleos (trava do dia desligada no fim de semana, seeds 120000+); `runs/gen1/h2/train` |
| h3 (degrau 1, tabela v5, 32 heróis) | 06/12 desde 01h22 | meta 16.000 para o treino h3-b | regra de bolso contra regra de bolso com o upgrade por ensaio e gravado como lição; os 32 heróis (fora Cordelia, Knight e Rogue); código `ee5a927`, `ca816e8` desde 01h33 | PC 15 processos (seeds 130000+), Mac 10 (830000+); `runs/gen1/h3/train`; treino encadeado em `runs/scripts/h3_chain.sh` (h3-a com 5.000, h3-b com 16.000) |
| h1 (degrau 1) | 04/12, 12h35 até 19h30 | 7.204 (apagadas em 05/12) | regra de bolso contra regra de bolso (com as dicas do bot ao vivo), tabela v3, código `77b2069`; grava a escolha da regra de bolso em cada decisão com 2+ opções, quem ganha em cada fronteira e a lista de lances | Mac 10 processos (seeds 800000+, ~450 por hora); PC 15, presos a 13 núcleos das 8h30 às 19h30 (seeds 100000+); `runs/gen1/h1/train` |
| g7 | 04/12 11h27 até 12h00 | 15 | o bot da g6, sem gabarito; código `442c2ff` (com as otimizações de 04/12) | Mac 10 processos (seeds 700000+); PC 15, presos a 13 núcleos das 8h30 às 19h30 (seeds 70000+) |

- **g5p:** `--teacher-fraction 0.25 --teacher-sims 4 --teacher-beta 5 --teacher-paired`. No teste com 10% das decisões com gabarito, uma partida 3v3 levou 20 min (normal: 4–6) e deu 64 linhas de gabarito; a jogada favorita levou em média 57% do peso, contra 33% de uma divisão igual (no gabarito antigo, de visitas, 32% contra 31%). Na produção, ~130 linhas por partida, ~5 mil por hora, ~25 mil numa noite. Logs: `runs/gen1/g5p-linux.log` e, no Mac, `~/goa2-selfplay/mac-g5p.log`. Parada em 03/12, aqui e no Mac: não adiantava gerar partidas com um bot que não lia as cartas (→ Bot ao vivo).
- **g6:** meta de 1.000 partidas. O PC entrou sozinho (`runs/scripts/night_g6.sh`) quando o confronto das cartas e o treino longo acabaram. As partidas do Mac vinham para `runs/gen1/g6/train` a cada 10 min. Ao começar, a estimativa era que o gabarito de 16 custaria ~4× o de 4, mesmo com o motor 1,9× mais rápido. No PC, a rodada 3v3 levou 13,1 min (5,0 na g5p) e a 2v2, 6,4 (2,1 na g5p): o gabarito era 96% do tempo (→ Gabarito de jogadas). Parada a seu pedido; as partidas em andamento foram descartadas, e a cópia automática do Mac e o limite de núcleos do dia foram desligados junto.
- **g7:** a seu pedido, para a nota de quem ganha, sem as 16 simulações por opção. Limite de núcleos com `runs/scripts/day_cap.sh g7`; partidas do Mac copiadas para `runs/gen1/g7/train` a cada 10 min. Ressalva já medida: triplicar as partidas (g0–g3 → g0–g4) não tinha melhorado a previsão de quem ganha; a aposta era que o bot melhor, que lê as cartas, dá partidas que refletem jogo melhor. Parada às 12h00 pelo achado da rede cega.

### Máquinas

- **PC:** 16 núcleos e placa NVIDIA de 16 GB, onde roda o treino. Das 8h30 às 19h30 cede 13 núcleos ao bot e deixa 3 livres (até a tarde de 30/11 eram 11); à noite usa tudo. Em 30/11, ~45 partidas por hora com 11 núcleos de dia. O cabo de rede negociava 10 Mbit/s; reencaixado, voltou a 1000.
- **Mac:** MacBook Pro M3 Pro, 11 núcleos, 10 processos de geração. No Python 3.14 desde 30/11: ~54 partidas por hora (no 3.11 eram ~49). As partidas vêm para o PC a cada 10 min (`pull_mac_games.sh <geração>`). Disco: em 03/12 tinha 23 GB livres; foi a 42 GB apagando as cópias das gerações antigas (conferidas uma a uma no PC) e o Python 3.11 aposentado.

### Formato de gravação

**Antes (formato do fork):** cada decisão gravava uma foto completa do tabuleiro em texto, ~740 KB. Uma partida 2v2 curta virava 0,5 a 1,7 GB de texto (compactada, 1 a 4 MB), e uma 3v3 LONG passava de 6 GB. Depois de jogada, a partida era relida e revalidada umas 6 vezes, num núcleo só: no teste de 28/11, uma 2v2 curta levou ~6 min nisso; uma 2v2 LONG levava 12 min para jogar e ~1 h para validar. Quase todo o tempo ia em checagens repetidas, como conferir em Python, valor por valor, se cada número do tabuleiro é finito. O piloto de 16 partidas LONG (28/11) foi parado antes da preparação por isso. Numa noite, não dava para treinar nada.

**Desde 29/11:** cada decisão vira tensores no próprio processo que jogou, gravados compactados por partida, e o treino lê direto deles, na placa.

| Medida | Antes | Agora |
|---|---|---|
| Espaço por decisão gravada | ~740 KB de texto | 3,2 KB |
| Preparar uma partida para o treino | ~1 h, 1 núcleo | nada: já sai pronta |
| Converter uma decisão em tensores | ~175 ms | ~33 ms |
| Treinar um lote de 64 decisões (ida e volta) | 380 ms, só CPU | 80 ms na placa |

Perdeu-se a trilha de auditoria do formato antigo (recibos e reprodutibilidade byte a byte). **Lição de 04/12:** gravar só a tradução impede refazê-la; as próximas gerações gravam também a lista de lances. Cada partida ocupa ~110 MB de RAM, então 16 em paralelo cabem com folga: o limite é núcleo, não memória.

**O upgrade como lição (06/12, decisão sua: toda escolha é estratégia).** Até aqui o upgrade ficava fora: a busca não o ramifica, o codificador de decisões o recusava e a geração sorteava. Agora, no degrau 1, os bots escolhem por ensaio, como o bot ao vivo, e cada escolha vira uma linha de jogada: o pedido simultâneo vira, para o herói que sobe de nível, uma escolha entre as cartas oferecidas (`upgrade_request`), que já estão no baralho dele no grafo, então a tabela não muda. O gabarito é `softmax(5 × vidas à frente)` sobre as notas do ensaio, e as notas vão também no lance (`moves`), para refazer o alvo sem jogar de novo. Quem vê é o herói que sobe, não o bot que respondeu (ele pode responder por outro herói, e veria o baralho errado). Upgrade sorteado (uma opção só) não vira linha. No degrau 2 (partidas com busca), desde `b34a793`, o bot de busca também escolhe o upgrade por ensaio e cada escolha vira a mesma lição; essas partidas passam a gravar também a lista de lances. Falta: a busca ramificar o upgrade.

**Defeitos achados na geração e corrigidos:** **A busca do degrau 2 ignorava a rede (achado em 07/12, ativo desde o início do degrau 2):** a geração (`gen1_selfplay_npz`) e o modo full da arena montavam a busca com `SearchConfig(iterations, leaf_mode=STABLE_TRANSITION)`, sem peso para a sugestão da rede (`puct_c=0`, `root_puct_c=None`). Assim a rede só decidia a ordem em que as opções eram abertas; a fórmula clássica (UCB1, exploração 1,4) espalhava as 8 simulações por igual (2, 2, 2, 1), as notas saíam quase empatadas e o desempate ia para a primeira da lista. Ex.: a rede dava 100% para Trailblazer e a busca jogava Shoot and Scoot. Na prática, o degrau 2 jogou quase ao acaso entre as ~5 favoritas: só 27% das decisões tinham gabarito com favorita clara (degrau 1: 99%), e as partidas iam a 11 rodadas de mediana (degrau 1: 7). O bot do servidor não tinha o defeito (já ligava o peso na raiz). Medido no jogo, a sugestão da rede bate 74% com a regra de bolso e o julgamento é coerente (vermelho ≈ −azul), então o defeito era só a busca. **Correção:** `with_learned_root` (`search/config.py`) liga na raiz o peso da rede (PUCT 1,5) e a abertura controlada (1,0 · N^0,5), a mesma receita do bot do servidor, agora usada pela geração, pela arena full e pelo servidor; com ela 6 das 8 visitas vão para a favorita da rede. `ISMCTSStrategy` liga sozinho esse peso quando recebe sugestão de rede sem peso (nenhum caminho, nem o pipeline nativo, joga mais com o defeito), e `tests/automata/test_learned_root_schedule.py` falha com a configuração antiga (escolhia a opção 1 com visitas 2-2-2-2 em vez da favorita 4). A página de status acende alerta se os gabaritos ficarem quase uniformes ou a duração das partidas mudar muito. As partidas d2a e a d2a-a ficam fora do treino. Corrigida, a busca do degrau 2 ganhou 52 de 120 da regra de bolso pura (43%): saiu do zero, mas segue quase igual à rede, que imita a regra de bolso, porque a nota olha só um lance à frente. Por isso o degrau 2 passou a ser jogado pelo hybrid (`gen1_selfplay_npz --hybrid`, 9 simulações por lance: a busca do bot de referência com a rede julgando onde a simulação de 2 rodadas para), e o gabarito de jogada é o lance que ele joga (as visitas dele também saem espalhadas; quem decide é a trava). Uma partida de teste: 5 rodadas em 23 min, 484 de 502 linhas com o lance jogado (as outras são upgrades). No portão (07/12), esse gerador ganhou 52 de 60 da regra de bolso pura (87%; faixa 76–93%). **Com 9 simulações o hybrid só desempata (achado da sessão do motor Rust, 07/12):** a trava (`choose_root_action`) só troca a favorita da regra de bolso quando ela e a desafiante têm 8 visitas cada (`_EVIDENCE_MIN_VISITS`), e a busca espalha as visitas por igual entre as opções abertas; com 9 simulações isso nunca acontece, então a busca só escolhe entre opções a que a regra de bolso deu a mesma nota. Os 87% vêm desse desempate, e a d2b ensina os desempates e os resultados, não onde a regra de bolso erra. Onde a favorita é única as simulações não mudavam nem o lance nem a linha gravada: `skip_settled_roots` (ligado no gerador hybrid quando há menos de 16 simulações; recusado em buscas mais longas) joga a favorita direto. Conferido em duas partidas 3v3 de 3 rodadas: 171 de 307 decisões com favorita única, 0 lances diferentes da busca completa, tempo de busca 2,2× menor (1.156 s → 519 s). Mais simulações não mudam isso: com 32 por lance (2 partidas 3v3, 320 decisões com escolha), a trava teve como comparar em 162 e não trocou a favorita nenhuma vez, a 4–6× do custo (39 e 62 min para 3 rodadas, contra ~10). Ensinar à rede onde a regra de bolso erra pede outro mecanismo, em aberto. **SKIP duplo do Razzle na busca (06/12 noite, `00649dc`):** no degrau 2 a busca usa as chaves canônicas da rede (`legal_keys_for_decision`), que ainda guardavam o "SKIP" explícito do "Keep all pieces" ao lado do SKIP de `can_skip`; ~11% das partidas com Razzle falhavam (4 de 36). O codificador e as chaves agora leem as opções pela mesma função; as partidas que falharam terminam.

**Find Familiar copiada (06/12, decisão sua: opção A, quem copia vê as magias do Gydion e escolhe):** o NebKher copia a magia do Gydion com a carta amarela, e o pedido lista a ele as magias preparadas do Gydion, que a visão esconde. O codificador recusava de propósito carta escondida de outro herói, e 37 das primeiras ~6.650 partidas da h3 foram puladas (1 em ~180, um terço dos confrontos NebKher x Gydion). Agora o motor marca essas opções (`revealed_to_chooser`) e o codificador aceita só as marcadas; qualquer outra carta escondida continua barrada. O mesmo vale quando ele copia uma carta do Gydion que lança uma magia preparada ("Choose a prepared spell to cast"): faltou na primeira correção, e 7 partidas ainda caíram até a segunda (mesma manhã); as 7 terminam agora. opção "pular" dobrada da Razzle (06/12: ao remover uma peça, o motor oferece "Keep all pieces" como opção de id SKIP e também o "pode pular"; o codificador lia a opção como unidade e 11 das ~90 primeiras partidas da h3 falharam, todas com a Razzle; `ca816e8`); minas da Min (28/11: o bot respondia o número 0, o motor só aceitava o texto "0" e perguntava de novo, sem fim; desde então uma partida que não termina é pulada e registrada, em vez de derrubar a rodada); renascimento de lacaio em duas etapas, que perguntava a casa de novo quando a busca copiava o jogo (29/11).

## Gabarito de jogadas

### O problema: visitas planas (01/12)

A ideia original (do AlphaZero) era a rede imitar as proporções de visita da busca. Elas saíram quase uniformes:

| Medida | Resultado |
|---|---|
| Custo por decisão com 32 / 64 / 128 simulações | 3v3: 1,05 / 1,78 / 2,75 s; 2v2: 0,88 / 1,19 / 2,17 s |
| Quão decidida é a meta com 32 / 64 / 128 simulações | entropia 0,98 / 0,99 / 1,005; a favorita fica com ~50% das visitas em todas |
| Mesmas posições (3+ opções), 32 simulações: nota de material × nota da rede | a favorita com 23,3% × 23,4% das visitas |
| Explorando menos (constante 0,3 em vez de 1,4) | 24–25%, quase nada muda |
| Diferença entre a nota da melhor e da pior jogada (0 a 1), busca da geração | material: 0,000 (mediana e 90%); rede: 0,007 (90%: 0,047) |
| A mesma diferença com simulações de 2 rodadas (bot de referência e híbrido) | material: 0,069 (90%: 0,283); rede: 0,085 (90%: 0,578) |
| Opções que a busca chega a testar com 32 simulações | 5,8 de 12,7, em média |
| A geração escolhe o mesmo que a regra de bolso | 86% com 32 simulações, 91% com 8; 8 e 32 concordam em 80% |

Na busca da geração, a nota só olha até a próxima fronteira estável, e até lá a conta de material quase nunca muda: todas as jogadas empatam. As visitas seguem a ordem da regra de bolso e a exploração, e metade das opções nem é testada. Mais simulações ou menos exploração não mudam isso. Com simulações de 2 rodadas, as notas se separam (as da rede, mais), mas cada simulação dessas custava ~1,5 s. As partidas da geração são, no fundo, a regra de bolso jogando com ruído: servem para a nota de quem ganha, que aprende com o resultado, e não para as jogadas. Na g0, o melhor erro possível nas jogadas era 0,938, o chute dava 1,008 e a rede chegou a 0,984.

### O desenho (02/12)

Duas ideias da literatura:

- **KataGo** ([arXiv 1902.10565](https://arxiv.org/pdf/1902.10565)): número de simulações sorteado por lance, a maioria barata e só uma fração com busca completa, e só essa fração vira meta de jogada; e tarefas extras (de quem é cada casa, placar). O autor conclui que prever pedaços do objetivo acelera muito o treino; o artigo fala em ~50× menos computação que projetos comparáveis.
- **Gumbel AlphaZero** ([ICLR 2022](https://iclr.cc/virtual/2022/spotlight/6419)): com poucas simulações, a contagem de visitas não serve de meta. Monta-se a meta a partir da nota estimada de cada jogada, e funciona com pouquíssimas simulações.

**O que foi feito (`d6b04b3`, `0827c00`):** a jogada que vai para a partida continua vindo da busca barata. Numa fração das decisões com 2 a 8 opções (`--teacher-fraction`), uma busca cara dá nota a cada opção: simulação de 2 rodadas pela regra de bolso, com a rede `all-g3-aux` avaliando onde a simulação para (`HybridLeaf`, em `automata.search.learned`). Cada opção recebe o mesmo número de simulações (`--teacher-sims`). O gabarito é softmax(β × chance de vitória) (`--teacher-beta`). Só essas decisões viram linha de jogada; as linhas de valor seguem como antes. No treino, `train_gen1_npz --policy-teacher-only` usa só essas linhas para as jogadas e todas as partidas para o valor. Código em `automata/training/move_value_teacher.py`.

**Pareamento** (`--teacher-paired`, "números aleatórios comuns"): a simulação j de todas as opções parte das mesmas cartas sorteadas e das mesmas sementes. A sorte compartilhada se cancela, e o sinal fica ~2,7× maior pelo mesmo custo.

### É confiável?

Cada posição foi avaliada duas vezes, de forma independente:

| Medida | 4 simulações por opção, sorteios separados (432 decisões) | 4 por opção, pareado (125) | 16 por opção, pareado |
|---|---|---|---|
| A melhor jogada se repete | 43% (acaso 34%) | 59% (acaso 35%) | **64%** |
| Correlação da ordem das jogadas | 0,12 | 0,26 | — |
| β que melhor prevê a outra avaliação | ~2 | ~5 | 10 |
| Ruído da nota de cada opção | — | 0,095 | 0,051 |
| Custo por decisão | — | 35 s (~15 s na primeira medição, de 02/12) | 192 s (5,5×) |

- Com 8 simulações por opção sem pareamento, melhorou pouco, numa amostra pequena (31 decisões).
- A diferença real entre as opções ficou em 0,078 numa medição (02/12) e 0,063 noutra (03/12). Com 4 simulações, o ruído (0,095) é maior que ela; com 16 (0,051), fica abaixo. O gabarito de 16 é 3,5× mais informativo que o chute.
- Nas decisões em que as jogadas valem quase o mesmo, o gabarito fica perto do plano. Isso é correto: a rede aprende a média, e o ruído sem viés se cancela em milhares de exemplos.
- Jogadas avaliadas à mão valem como régua (perguntas de prova), não como dado de treino (sua decisão de 01/12).

### Quanto custa

Mesma partida 3v3 LONG (seed 990001), 2 rodadas, 1 processo, máquina cheia (03/12):

| Configuração | Tempo |
|---|---|
| Sem gabarito | 1,0 min (a partida em si: 0,5 min por rodada 3v3) |
| Gabarito de 4 simulações por opção | 6,8 min |
| Gabarito de 16 | 24,6 min |

O gabarito é 96% do tempo da g6. A conta: em 1 de cada 4 decisões, até 8 opções × 16 simulações de 2 rodadas, contra 8 simulações numa decisão normal. Baixar a fração do gabarito dá mais partidas por hora, mas o mesmo número de decisões com gabarito por hora. Para ensinar jogadas mais rápido, o caminho seria baratear cada decisão com gabarito, por exemplo parando de simular as opções que já estão claramente atrás. Onde esse tempo vai e o que já foi otimizado: → Velocidade.

### Conclusão até 04/12

- Com o gabarito de 4 simulações (g5p), a rede chegou a 43,6%; com o de 16 (g6), o primeiro treino ficou em 38,4%, contra 42,3% da rede antiga (→ Treinos e resultados). A rede antiga acerta o gabarito novo tanto quanto o antigo (42%): o gabarito mais firme não ficou mais fácil de aprender. Pela tabela combinada antes do teste, deu "igual": o gabarito não era o problema. A suspeita passou para o que a rede enxerga, confirmada no mesmo dia.
- Daqui em diante, gabarito caro só no degrau 3, se o degrau 2 mostrar que o limite é ele (→ Onde estamos).

## Treinos e resultados

### Degrau 1, com a tabela v3 (04/12)

**Primeira rede (`h1-a-model`):** do zero, 64/128/64 com 2 camadas, 4.000 passos (~2 passadas), 1.378 partidas da regra de bolso contra ela mesma; conferida nas 154 que ficaram de fora (54.975 decisões). O gabarito de jogadas é a escolha da própria regra de bolso.

| Medida nas 154 separadas | Antes de treinar | Depois | Redes antigas (tabela cega) |
|---|---|---|---|
| Erro das jogadas | 1,40 | **0,61** (treino 0,616: não decora) | nunca saíram de ~0,99 (chute ~1,01) |
| Acerta quem ganha | 50% | **77,9%** | ~70% na melhor, mas em partidas da busca, não comparável direto |
| Erro de quem ganha (0,693 = chute) | 0,694 | **0,490** | 0,540 |

Imitação por tipo de decisão, ao lado do acaso, da regra boba "sempre a 1ª opção" e do teto. O teto vem dos empates: a regra de bolso desempata por sorteio (carta do planejamento, unidade, número) ou pela ordem da lista (o resto), e a rede não vê nenhum dos dois, então num empate entre k opções o melhor possível é 1/k. Medido em 24 partidas novas (`runs/scripts/heuristic_ceiling.py`). Nos tipos desempatados pela ordem da lista a rede pode passar do teto, porque a ordem acompanha algo que ela vê (as coordenadas da casa, por exemplo).

| Tipo | Decisões | Opções | Rede | Acaso | Sempre a 1ª | Teto |
|---|---|---|---|---|---|---|
| Escolher a ação da carta | 17.304 | 3,2 | **94,0%** | 34,3% | 87,6% | 99,8% |
| Escolher a carta (planejamento) | 16.489 | 3,6 | **51,7%** | 31,5% | 29,3% | 78,7% |
| Escolher casa | 9.185 | 28,4 | 75,1% | 10,8% | 29,8% | (ordem) |
| Carta ou passar (defesa) | 2.958 | 3,8 | 55,3% | 29,3% | 28,2% | 96,2% |
| Escolher unidade | 2.570 | 2,4 | 60,9% | 44,3% | 54,2% | 50,8% (amostra pequena, 340) |
| Escolher quem age | 1.339 | 2,0 | 100% | 49,4% | 100% | (ordem) |
| Escolher carta (outros pedidos) | 1.067 | 2,7 | 73,2% | 40,7% | 100% | (ordem) |
| Total | 54.975 | 7,4 | **72,4%** | 30,8% | 54,3% | ~79% |

**Segunda rede (`h1-b-model`):** mesma receita, 4.214 partidas (2,7×), 8.000 passos (~as mesmas passadas), conferida nas mesmas 154 separadas. Erro das jogadas 0,61 → **0,44**; quem ganha 77,9% → **78,5%** (erro 0,490 → 0,452).

| Tipo | h1-a | **h1-b** | Teto |
|---|---|---|---|
| Escolher a ação da carta | 94,0% | **97,0%** | 99,8% |
| Escolher a carta (planejamento) | 51,7% | **71,5%** | 78,7% |
| Escolher casa | 75,1% | **80,5%** | (ordem) |
| Carta ou passar (defesa) | 55,3% | 53,7% | 96,2% |
| Escolher unidade | 60,9% | 60,7% | 50,8% |
| Escolher carta (outros pedidos) | 73,2% | 70,7% | (ordem; "sempre a 1ª" dá 100%) |
| Renascer em qual casa | 43,8% | 54,7% | 72,7% |
| Total | 72,4% | **80,2%** | ~79% |

Mais partidas resolveram a escolha de carta (perto do teto) e a de casa. A defesa não se mexeu: faltava informação, não partida, e a v4 corrige. Em "escolher carta (outros pedidos)" a regra de bolso pega sempre a 1ª da lista em caso de empate, e a rede não vê a posição na lista; não vale como sinal de leitura do jogo.

**Terceira rede (`h2-a-model`, tabela v4, 05/12 1h26):** mesma receita, 4.606 partidas de treino da h2, 8.000 passos; conferida em 512 partidas separadas da h2 (186.237 decisões). Erro das jogadas 0,53; quem ganha 74,6% (erro 0,548). São outras partidas separadas, então os números não comparam direto com a h1-b.

| Tipo | h1-b (v3) | **h2-a (v4)** | Teto |
|---|---|---|---|
| **Carta ou passar (defesa)** | 53,7% | **96,2%** | 96,2% |
| Escolher a ação da carta | 97,0% | 95,2% | 99,8% |
| Escolher a carta (planejamento) | 71,5% | 53,3% | 78,7% |
| Escolher casa | 80,5% | 81,5% | (ordem) |
| Total | 80,2% | 76,8% | ~79% |

A defesa foi ao teto: era mesmo falta do valor do ataque. A escolha de carta caiu para 53%, e a curva de treino sugere o motivo: na h1-b, o erro das jogadas despencou entre os passos 5.000 e 6.000 (0,566 → 0,479), o ponto em que a rede "pegou" a escolha de carta; na h2-a a queda veio mais tarde e ainda estava em curso no passo 8.000 (0,554 → 0,518 → 0,493). A h2-b (12.000 partidas, 16.000 passos) confirma ou desmente.

**Quarta rede (`h2-b-model`, 05/12 9h15) — degrau 1 aprovado:** 11.525 partidas da h2, 16.000 passos, conferida nas mesmas 512 separadas da h2-a. Erro das jogadas 0,34; quem ganha 75,6% (erro 0,549, igual à h2-a: mais partidas não melhoraram essa parte, e o treino chega a 0,43, então ela está decorando; fica para o degrau 2).

| Tipo | h2-a | **h2-b** | Teto |
|---|---|---|---|
| Escolher a ação da carta | 95,2% | **98,3%** | 99,8% |
| Escolher a carta (planejamento) | 53,3% | **72,4%** | 78,7% |
| Escolher casa | 81,5% | **85,0%** | (ordem) |
| Carta ou passar (defesa) | 96,2% | **96,2%** | 96,2% |
| Total | 76,8% | **84,2%** | ~79% |

A escolha de carta voltou a 72% (a mesma da h1-b): a queda da h2-a era treino curto. Com isso a rede imita a regra de bolso perto do teto em todos os tipos grandes, e o degrau 1 está aprovado. As partidas da tabela cega (g0 a g7 no PC, mac-g6 e mac-g7 no Mac, ~34 GB) foram apagadas, como combinado; depois, com o seu ok, também as da h1 (tabela v3, ~25 GB), que o treino recusa pelo carimbo da tabela e não valia regravar. Os modelos ficaram.

**Quinta rede (`h3-a-model`, 06/12 6h43, tabela v5, os 32 heróis, upgrade como lição):** 3.066 partidas da h3 (2.759 de treino, 307 separadas), 8.000 passos, a mesma receita da h2-a (que teve 4.606 partidas de 18 heróis). Quem ganha: 70,3% (h2-a 74,6%, h2-b 75,6%): mais heróis e menos partidas. Digest `605e4bb3…`.

| Tipo | h2-a | h2-b | **h3-a** |
|---|---|---|---|
| Escolher a ação da carta | 95,2% | 98,3% | **97,3%** |
| Escolher a carta (planejamento) | 53,3% | 72,4% | **66,8%** |
| Escolher casa | 81,5% | 85,0% | **77,6%** |
| Carta ou passar (defesa) | 96,2% | 96,2% | **90,7%** |
| Total | 76,8% | 84,2% | **76,6%** |

Com quase o dobro de heróis e dois terços das partidas, a h3-a fica no nível da h2-a, com a carta bem melhor (66,8% contra 53,3%). **Upgrade:** a conferência comum dá 30,9%, mas ela só conta acerto se a rede pegar a primeira das empatadas; contando qualquer uma das melhores, e só nos upgrades em que as opções diferem (4.285), a rede acerta 47,0% contra 42,5% do acaso. Quase nada ainda: o gabarito vem de uma rodada jogada por opção, ruidoso, e 37% dos upgrades empatam inteiros. Na arena (busca do bot de referência com a h3-a julgando onde a simulação para, 5 s por lance, 30 pares de lados trocados), 27 de 60: no nível do bot de referência, sem ganhar dele; para ganhar, é o degrau 2. Próximo: h3-b com 12.000 partidas e 16.000 passos (`runs/scripts/h3b_chain.sh`), como a h2-b.

**Sexta rede (`h3-b-model`, 06/12 19h21) — degrau 1 com os 32 heróis:** 11.704 partidas da h3, 16.000 passos (a receita da h2-b), conferida nas mesmas 307 partidas separadas da h3-a. Quem ganha: 74,2% (h3-a 70,3%; h2-b 75,6% com 18 heróis). Digest `e4ddfcb5…`.

| Tipo | h2-b (18 heróis) | h3-a | **h3-b** |
|---|---|---|---|
| Escolher a ação da carta | 98,3% | 97,3% | **98,3%** |
| Escolher a carta (planejamento) | 72,4% | 66,8% | **70,0%** |
| Escolher casa | 85,0% | 77,6% | **81,9%** |
| Carta ou passar (defesa) | 96,2% | 90,7% | **91,3%** |
| Casa de volta ao jogo | — | 46,5% | **56,4%** |
| Total | 84,2% | 76,6% | **78,9%** |

O total é menor que o da h2-b porque a prova é outra: 32 heróis em vez de 18 e os upgrades, que a h2 não tinha. Tirando os upgrades, a h3-b faz 81,1%. A escolha de carta e o acerto de quem ganha ficam perto da h2-b, com quase o dobro de heróis. **Upgrade:** contando qualquer uma das melhores, 46,3% contra 42,5% do acaso (h3-a 47,0%): mais partidas não ensinaram, o gabarito de uma rodada por opção é ruidoso demais. Fica para o degrau 2, em que a busca também julga o upgrade. A h3-b guia o degrau 2 desde 19h28 (Mac) e vai para a arena com os mesmos 60 confrontos da h3-a.

**Leitura da primeira rede:** a tradução nova funcionou. A rede passou de abaixo do acaso para 52% na escolha de carta, e bate "sempre a 1ª" por 18 pontos no total. Mas o degrau 1 **ainda não está aprovado**: na escolha de carta e na defesa ela fica longe do teto (52% contra ~79%, 55% contra ~96%). A segunda rede (acima) respondeu: na escolha de carta faltavam partidas; na defesa, informação.

> Daqui para baixo, tudo foi medido com a tradução cega (→ O que a rede enxerga). Vale como história e para comparar entre si, não como limite da rede.

**A rede:** padrão com camadas de 32 e 64, 2 de profundidade; "rede maior" com 64 e 128. Treino na placa de vídeo (`train_gen1_npz`).

### Nota de quem ganha

| Rede | Partidas no treino | Medida em | Acerta quem ganha | Erro da probabilidade (chute 0,693) | Jogadas (chute 1,008) |
|---|---|---|---|---|---|
| Chute fixo no lado que mais ganhou | — | 30 de validação da g0 | 53,5% | — | — |
| g0, rede padrão | ~300 | 30 | 61,7% | 0,649 | — |
| g0, rede maior | ~300 | 30 | 64,3% | 0,621 | — |
| g0, aprendizado mais lento | ~300 | 30 | 62,1% | 0,644 | — |
| g0+g1, rede maior | 492 | 30 | 64,5% | 0,608 | — |
| metade das 982, rede maior, 4.000 passos | 491 | 140 | 63,5% | 0,594 | 0,994 |
| g0+g1+g2 (`curve-full-model`), rede maior, 4.000 passos | 982 | 140 | 67,6% | 0,599 | 0,992 |
| g0 a g3 (`all-g3-model`), 6.000 passos | 2.103 | 140 | 68,8% | 0,550 | 0,992 |
| g0 a g3 com tarefas extras (`all-g3-aux`, digest `fc2d3b7b…`) | 2.103 | 140 | **70,3%** | **0,540** | 0,991 |
| g0 a g4 com extras (`all-g4-model`, digest `83ec14e7…`), 8.000 passos | 6.164 | 140 | 69,8% | 0,545 | — |

As 140 partidas de medida são as 30 de validação da g0 mais 1 em cada 10 das outras; nenhuma rede as vê.

- Dobrar as partidas (491 → 982) subiu o acerto 4 pontos, mas o erro da probabilidade ficou igual. Com 2.103, o erro caiu de verdade. Com 6.164 (a g4 jogada com 8 simulações), nada melhorou: o teto ficou em ~70%.
- **Tarefas extras** (01/12, `1ced65b`): uma cabeça a mais, usada só no treino, prevê a mudança até a primeira decisão da rodada seguinte, do lado de quem decide: vidas, moedas e lacaios próprios e inimigos, e a zona da wave (`--aux-weight 0.5`). Melhora pequena e de uma rodada só, sem repetir com outra semente, mas no sentido esperado e com custo zero na hora de jogar (a cabeça não é exportada). Ficaram ligadas por padrão.
- Tropeço de 30/11: a primeira tentativa da "metade" pegou partidas que chegaram depois e foi medida num conjunto diferente. Refeita sobre a lista exata da rede de 982 (`runs/gen1/curve-split.json`); daí veio o `split.json` de todo treino.

**Rede pequena de avaliação (29/11).** Cada situação virava 106 números públicos (vidas, moedas, níveis, lacaios na zona de batalha, distância de cada herói até ela, cartas na mão). A regra de bolso jogou 15 mil partidas contra si mesma em 85 minutos, e uma rede pequena treinada na placa aprendeu a prever o vencedor:

| Medida | Rede pequena | Nota de material |
|---|---|---|
| Acerta o vencedor, 1.500 partidas fora do treino | 65,6% | 63,1% |
| Erro da previsão (chute 0,693) | 0,596 | 0,620 |
| Confronto 2v2, a rede no fim de cada simulação de 2 rodadas (100 partidas em pares) | 51 vitórias | 49 |
| Confronto 2v2, a rede logo após cada jogada, no lugar das 2 rodadas, 3 s por decisão (60 partidas) | 11 (18%, intervalo 11–30%) | 49 |

Depois de 2 rodadas jogadas pela regra de bolso, as situações ficam parecidas qualquer que tenha sido a escolha, então ela não mudou as jogadas. Logo após a jogada, perdeu feio, mesmo fazendo muito mais simulações: 106 números são pouco para avaliar uma posição sem simular o que vem depois.

### Jogadas

Réguas nas 14 partidas separadas da g5p (2.069 linhas de gabarito): chute 1,120, melhor possível 1,039 (parte da distância é ruído das notas, que ninguém prevê); acaso 34,6% (34,3% nas de treino). Teto: a busca cara concorda consigo mesma em ~59% (4 simulações) ou 64% (16).

| Rede | O que mudou | Treino: favorita = gabarito | Separadas | Erro das jogadas |
|---|---|---|---|---|
| `all-g3-aux` (antes) | — | — | 39,2% | 1,1234 |
| A | 1.000 passos sobre a `all-g3-aux`, 119–183 partidas da g5p (`--policy-teacher-only --policy-share 0.25`) | — | — | 1,1190 |
| B | 3.000 passos | — | **43,6%** | 1,1197 |
| C | 1.800 passos, peso 4, gabarito ao quadrado (`--policy-weight 4 --policy-temper 2`) | — | 42,8% | 1,1189 |
| `policy-exp-d` | 629 partidas, mesma receita, 3.000 passos | 42,2% (rede-mãe 40,6%) | 43,5% | 1,1188 |
| `policy-exp-e` | 629 partidas, 75% dos lotes em jogadas, ~14 passadas, gabarito ^4, 4.000 passos | 42,7% | 42,7% | treino 1,123 → 1,109 |
| `policy-exp-f` | só 14 partidas, ~120 passadas cada | 69,6% | 35,7% | treino 1,12 → 0,85 |
| `policy-exp-g` | +12.000 passos a partir da e (~5 h) | 42,5% | 40,8% | treino 1,109 → 1,096; separadas 1,120 → 1,125 |
| `policy-exp-h` | 2× mais larga, do zero, 12.000 passos (~4h15) | 43,5% | 43,5% | treino 1,113 |
| `policy-exp-i` | a e ajustada nas 255 partidas de treino da g6, 1.500 passos (~14 passadas) | 40,4% (e: 41,2%), em 14 partidas, 2.077 decisões | 38,4% (e: 42,3%), nas 29 separadas da g6, 3.754 decisões, acaso 33,8% | treino 1,112 |

Notas: para g e h, a medida foi em 14 partidas de treino e 5 separadas, e a `policy-exp-e` dava 42,7% e 42,7% nelas. O ruído dessas medidas é de ±1,1 ponto. Nota de quem ganha: h 66,4%, igual à e; a i ficou em 68,0%, contra 72,2% da e, nas separadas da g6 (ajustar a parte comum da rede em só 255 partidas estragou um pouco o que ela sabia).

**O que se concluiu na época, teste a teste:**

1. Mais partidas (B → d, 3× mais): igual. Não era quantidade.
2. Decorar (e): nem o que viu ela decorou, e treino igual a separadas.
3. Decorar 14 partidas (f): decorou, mas o que decorou não serviu para outras. Num teste de sanidade, treinando numa só partida, ela também decorava, devagar (1,154 → 1,076; mínimo 1,046). Visto depois: decorar não provava que ela via as cartas.
4. Treinar mais (g): igual. Rede maior (h): igual. Gabarito melhor (i): igual ou pior.
5. Em 04/12, a resposta: a tradução cega (→ O que a rede enxerga).

### Degrau 2 pelo hybrid: com poucas partidas a nota piora (08/12)

Com 1.253 partidas d2b (1.127 no treino, 126 separadas), três ajustes da h3-b, todos de 4.000 passos e conferidos nas mesmas 126:

| Rede | Receita | Erro das jogadas (antes 0,862) | Acerta quem ganha (h3-b: 73,8%) |
|---|---|---|---|
| d2b-a | taxa de aprendizado 1e-3 | 0,455 | 69,6% |
| d2b-a2 | taxa 3e-4 | 0,447 | 70,8% |
| d2b-a3 | taxa 3e-4, só a nota (sem os lances) | 0,947 | 69,8% |

As três imitam bem os lances do hybrid quando os treinam, e as três julgam pior quem ganha do que a rede de onde partiram. Como a d2b-a3 nem treinou os lances, não são eles que atrapalham: com ~1.100 partidas (um resultado por partida) a rede decora essas partidas e perde parte do que aprendeu nas 12.000 do degrau 1. Nenhuma foi para a arena (regra do dia: só vai quem julgar melhor que a h3-b nas partidas separadas).

**Misturando os degraus (09/12, `runs/scripts/night_mix.sh`):** mesmas 126 separadas, a partir da h3-b, taxa 3e-4, 4.000 passos, com as partidas do degrau 1 (h3) junto. d2b-m1, com as d2b como estão (13% das partidas), acerta quem ganha em 74,0%; d2b-m2, com as d2b quatro vezes (38%), em 75,3% (erro da probabilidade 0,510 contra 0,530 da h3-b). É a primeira rede do degrau 2 que julga melhor que a de partida: o que faltava era não esquecer o degrau 1. Na régua de 9 simulações ela fez 25 de 60, empate com a h3-b (→ Confrontos).

### Onde a rede discordaria da regra de bolso (E1 e E1b, 08/12)

Pergunta: se a trava deixasse, quantas vezes a rede trocaria o lance? `runs/scripts/duel_probe.py` joga partidas iguais às da geração d2b sem mudar nenhum lance; em cada decisão compara o lance jogado com as duas opções seguintes da regra de bolso, por simulações pareadas (mesmas cartas ocultas e mesmas sortes para as três opções, 2 rodadas jogadas pela regra de bolso, a h3-b julgando no fim). "Clara" = a alternativa ganha por mais de z erros padrão.

| Medição | Decisões | Clara com z ≥ 2 (só por acaso) | Clara com z ≥ 3 (só por acaso) |
|---|---|---|---|
| E1: todas as decisões, 8 pares | 2.904 | 7,2% (~7,5%) | 2,1% (~2%) |
| E1, só onde a regra de bolso está quase indecisa | 276 | 11,6% (~7,5%) | 4,7% (~2%) |
| E1b: só as quase indecisas, 24 pares | 1.112 | 12,5% (~5,5%) | 6,0% (~0,6%) |

- No geral a rede não discorda além do acaso, e a alternativa vale em média o mesmo que o lance jogado (diferença mediana −0,4 ponto): depois de 2 rodadas da regra de bolso, a h3-b vê as três melhores opções como empate. Com 8 pares só aparecem vantagens de ~12 pontos de chance de vitória para cima.
- O sinal real está onde a regra de bolso quase não tem preferência (diferença de nota menor que 0,5 entre as duas primeiras, ~10% das decisões): com 24 pares, 6,0% contra 0,6% de acaso, mais em escolher ação e casa. No jogo todo, ~1 decisão em 170.
- Leitura: deixar a rede trocar o lance mudaria pouco a geração; o limite maior é o juiz, não a trava. Falta o olhar humano nos casos mais fortes (`runs/scripts/e1b_cases.py` lista os casos com link para o visualizador no lance): se a rede acerta, a troca vale só nessas decisões; se erra sempre do mesmo jeito, é ponto cego da rede.

### Confrontos

| Confronto | Resultado do desafiante |
|---|---|
| Rede pequena no fim das simulações, 2v2 (29/11) | 51 de 100 |
| Rede pequena logo após a jogada, 2v2, 3 s | 11 de 60 (18%) |
| g0, a rede guia tudo (o que olhar, continuação, avaliação), 3v3, 3 s | 1 de 60 (2%) |
| g0, a rede só avalia, 3 s | 7 de 30 (23%) |
| g0+g1, rede maior, só avalia, 3 s | 8 de 30 (27%) |
| **Bot híbrido (rede de 982 partidas), 3v3, 10 s (noite de 30/11)** | **31 de 60 (52%; faixa de 95%: 39–64%)** |
| Nota de material ajustada pelos dados, sem rede, 3v3, 10 s (noite de 01/12) | 30 de 60 (faixa 38–62%) |
| Bot que lê as cartas contra o que não lê, 3v3, 10 s (03/12) | 35 de 60 (58%; faixa 46–70%) |
| Bot híbrido com a h3-a (32 heróis, imitação), 3v3, 5 s (manhã de 06/12) | 27 de 60 (45%; faixa 33–58%) |
| **Bot híbrido com a h3-b (32 heróis, imitação), 3v3, 5 s, os mesmos 60 confrontos (noite de 06/12)** | **35 de 60 (58%; faixa 46–70%)**: a primeira rede do lado de cima; para provar seriam 38. É a régua do degrau 2. Desde 23h05 é o bot do servidor 8018. |
| d2a-a (1.003 partidas do degrau 2, defeituosas), modo full, 5 s, Mac (07/12) | 0 de 9, derrotas em 3–5 rodadas; parado |
| d2a-a, híbrido, 5 s, os mesmos confrontos (07/12) | 19 de 39 (a h3-b fez 23 nas mesmas); parado: treinada com partidas defeituosas |
| Busca do degrau 2 com a h3-b (8 simulações, como a geração) contra a **regra de bolso pura** (07/12) | 0 de 18; parado: achado o defeito da busca (→ Defeitos achados na geração) |
| Busca do degrau 2 **corrigida** contra a **regra de bolso pura**, 60 confrontos (Mac 30 + PC 30) (07/12) | 52 de 120 (43%; faixa 35–52%): não serve de professor |
| **Régua nova: híbrido com a h3-b, 9 simulações fixas por lance, os mesmos 60 confrontos (08/12, Mac)** | **27 de 60 (45%; faixa 33–58%)**: a marca que as próximas redes precisam bater |
| Régua de 9 com a d2b-m2 (09/12, Mac) | 25 de 60 (42%; faixa 30–54%): nas mesmas partidas ganhou 12 que a h3-b perdeu e perdeu 14 que ela ganhou, empate |

**Régua nova (08/12):** `gen1_arena --mode hybrid --format 3v3 --pairs 30 --iterations 9 --seconds 600 --first-seed 50000`. Os dois lados fazem 9 simulações por lance, sem relógio: a máquina e a carga deixam de mudar o resultado, e PC e Mac podem dividir as partidas. Com 5 segundos o bot de referência fazia ~9 simulações e o lado da rede menos (cada simulação dela custa ~40% a mais). Nos mesmos 60 confrontos, 22 mudaram de vencedor entre a régua de 5 segundos (35 de 60) e a nova (27 de 60): é o ruído de 60 partidas, e a h3-b joga no nível do bot de referência. Com 9 simulações a trava nunca troca a favorita (precisa de 8 visitas nela e na desafiante), então a régua mede os desempates da rede, como na geração. Confrontos antigos não se comparam com ela. **Limite (09/12):** por isso a d2b-m2, que julga melhor, empatou com a h3-b. Mais simulações não resolvem: com 32 a trava não trocou a favorita nenhuma vez em 162 decisões comparáveis (07/12), porque simulações não pareadas são ruidosas demais para 3 erros padrão. Uma régua de 32 chegou a ser ligada em 09/12 e foi cancelada antes da primeira partida. A régua só vai enxergar a rede quando a rede puder trocar lances (→ Onde estamos).

Contra o bot de referência, menos onde diz "regra de bolso". Confrontos 3v3 da noite: 30 pares de lados trocados, 14 núcleos, a partir das 19h30 (`runs/scripts/night_arena.sh`); a geração do PC para durante o confronto e volta com 15 núcleos, caindo para 13 às 8h25; o Mac gera a noite toda.

- **Por que a g0 perdeu:** não faltou simulação (o modelo fez 8–9 por decisão; o bot de referência, com 1 núcleo e 3 s, fez 2, o que o deixa quase igual à regra de bolso com as dicas do bot ao vivo). Guiando tudo, a rede quase não sabe sugerir jogadas, então a busca fica perto do aleatório. Só avaliando, 64% de acerto não substitui 2 rodadas jogadas de verdade mais a conta de material.
- **O empate do híbrido (31 de 60):** primeiro resultado da rede que não perde (antes, o melhor era 27%); para vitória seriam 38. 16 de 30 de vermelho e 15 de 30 de azul. Em 6 pares a rede ganhou dos dois lados, em 5 perdeu dos dois e em 19 dividiu: a composição pesa muito. Mediana de 8 rodadas e 77 min por partida; nenhuma decisão caiu no plano B por falta de tempo. Por herói da rede (amostras pequenas): Xargatha 14 de 19 e Brogan 11 de 16 foram bem; Min 5 de 16, Misa 5 de 13 e Silverarrow 6 de 17, mal. 52 das 60 acabaram com um lado sem vidas; a rede ganhou 6 por empurrão de lane e o bot de referência 2 (1 empurrão, 1 último empurrão). Num mesmo par (Xargatha, Wasp e Gydion contra Wuk, Swift e Silverarrow) ela empurrou a lane jogando dos dois lados. Depois de levar um push, os heróis da rede ficaram em média a 1,3 casa da wave, contra 2,0, e mataram 16 lacaios, contra 4. Indício de que a nota da rede enxerga a lane que a nota de material ignora.
- **A leitura das cartas (35 de 60):** não dá para cravar que ficou melhor, mas dá para descartar que ficou pior, e era isso que precisava para gerar partidas com ele. Os dois lados usaram a trava antiga (2 desvios).
- A arena híbrida (`92783b9`) é a busca do bot de referência com a rede avaliando no fim, no lugar da nota de material. Com 3 s por lance cada lado fazia só 1 a 2 simulações, e a rede quase não pesava; por isso os confrontos de verdade usam 10 s.
- Desde 30/11 (20h11), toda partida de confronto vira replay, que dá para assistir lance a lance (`/replay/<id>`).

## Velocidade

O tempo vai quase todo para o motor de regras, que roda em Python: cada decisão simula muitas continuações, e cada uma copia o estado e avança as regras. A rede é pequena, então a placa de vídeo sozinha não resolve. **Toda otimização é conferida:** a mesma partida, com a mesma seed, tem que sair idêntica lance a lance (`runs/scripts/engine_parity.py`). Otimizações que não mudam resultado dão gabaritos idênticos e podem entrar até no meio de uma geração.

**Regra (05/12, sua):** cada piora de velocidade vem acompanhada de uma melhora, medida na mesma régua.

### O que já foi feito

| Data | O que mudou | Ganho |
|---|---|---|
| 28/11 | Profiler 1: para avaliar uma viagem rápida, a regra de bolso testava as 572 casas e refazia em cada uma a checagem de zonas seguras; a checagem de topologia (Nebkher) rodava em toda casa mesmo sem efeito de topologia em jogo | rodada 2,1–2,2× mais rápida |
| 28/11 | Profiler 2 (2v2), viagem rápida ainda com 29% do tempo: permissões e zonas seguras conferidas uma vez por escolha (o mesmo no filtro de alcance e nas auras que bloqueiam ações; as regras de zona continuam iguais); contas de casas sem revalidar o objeto (2–4×); clone do estado sem copiar as 572 casas (3,5 → 2,4 ms no 3v3); assinatura do estado só recalculada quando algo mudou | rodada 2v2 com 8 simulações: 187 → 84 s; motor 2,2× num núcleo |
| 28/11 | Cada decisão pensada em vários processos (`GOA2_SEARCH_WORKERS`) | 3v3 de 3 para 76 simulações em 5 s (abaixo dos 100–300 estimados) |
| 28/11 | Gerador de partidas em paralelo, uma por processo | resultado idêntico ao da versão em série |
| 30/11 | Python 3.11 → 3.14 | ~1,5× |
| 01/12 | 8 simulações por lance em vez de 32 | partida 2,7× mais rápida |
| 03/12 | Checagem de progresso barata: só serializa o estado quando uma chave barata (fase, rodada, posições, tamanho das mãos) se repete; um laço de verdade é pego um ciclo depois | 3.603 → 309 serializações em 24 simulações |
| 03/12 | Copiar uma carta sem copiar os dois dicionários que nunca mudam depois de criada | cópia do estado 2,7 → 1,4 ms |
| 03/12 | Regra de bolso calcula as posições inimigas (com a checagem de imunidade) uma vez por pergunta pendente, não por casa | 0,153 → 0,051 s por simulação |
| 04/12 | Seis ajustes no caminho do gabarito (`a8b733a`, abaixo) | 55,7 → 48,0 s, valores idênticos (−14%) |
| 05/12 | Partidas automáticas (rodador de partidas e ensaios da regra de bolso) sem as cópias de "desfazer": a sessão do motor copiava o estado inteiro antes de cada pedido ao dono do turno, e só humano desfaz; a busca já desligava. Mesmos lances (resumo f237736743d3 antes e depois). Paga os ~11% das correções da regra de bolso do mesmo dia. | régua da regra de bolso 18,5 → 15,0 s (−19%) |

**Python 3.14 (30/11).** Mesma partida e seed em cada versão, estado final idêntico em todas. Médias de 2 rodadas, em segundos:

| Versão | 3 partidas só com regra de bolso | 2 rodadas com busca |
|---|---|---|
| 3.11, a que usávamos | 23,0 | 61,4 |
| 3.11 com Pydantic novo | 21,9 | 59,1 |
| **3.14** | **14,0** | **39,8** |
| 3.15 | 14,4 | 39,1 |
| 3.15 com JIT | 13,6 | 41,6 |

Mais do que testes de laço puro sugeriam, porque o motor cria e copia muitos objetos. Migrado aqui e no Mac; o backend principal segue no 3.11. O PyPy não serve: o PyTorch não roda nele e o Pydantic fica mais lento.

**Simulações por decisão com 5 s para pensar** (uma rodada LONG; 2v2: Arien e Brogan contra Wasp e Tigerclaw; 3v3: os mesmos mais Garrus e Silverarrow):

| Versão | 2v2 | 3v3 |
|---|---|---|
| Antes (1 núcleo) | 6,4 | 3,3 |
| Motor mais rápido (1 núcleo) | 11,8 | 6,2 |
| Motor mais rápido + 7 núcleos | 75 | 40 |
| Motor mais rápido + 14 núcleos | não medido | 76 |

Para passar de 100 no 3v3 há três alavancas: 10 s por decisão (dobra as simulações), olhar 1 rodada à frente em vez de 2 (cada simulação custa perto da metade, mas o bot enxerga menos) e trocar o fim da simulação pela rede. Ficaram para depois, porque mudam como o bot joga.

### O degrau 2 em 06/12: a tradução, não a rede

Com a rede guiando a busca (h3-a, 8 simulações por lance), uma partida 3v3 levou 18–20 min (a regra de bolso, 1–2 min). O perfil de 4 rodadas (638 s): montar o grafo da posição 22%, transformá-lo em números 20%, conferir esses números um a um 11%, a rede em si ~11%, o ensaio de upgrade 9%. Pôr a rede em lote na placa de vídeo, a ideia anterior, ganharia pouco: o caro é a tradução.

Três cortes, cada um com a saída conferida byte a byte em 129 posições de 4 partidas:

| Corte | Commit | ms por posição |
|---|---|---|
| Antes | — | 90,4 |
| Não reconferir, valor por valor, o que acabou de ser vetorizado (a guarda de float32 fica, numa conta só sobre o lote) | `f064f9d` | 75,6 |
| Casos comuns de número e categoria em linha, em vez de uma chamada por valor | `f2b2963` | ~72 |
| Não revalidar o grafo inteiro ao embrulhá-lo | `5b0e4f2` | ~70 |

Na partida inteira (3v3, seed 900010, 3 rodadas, as duas versões ao mesmo tempo): **318 → 279 s (−12%), os mesmos 280 lances**. O cache das ligações do tabuleiro acerta 97% numa partida real; não precisa mexer. O que sobra está espalhado em dezenas de funções pequenas da montagem do grafo (2–5% cada).

### A simulação em 03/12

Medido sem profiler (3v3 da 10ª partida, R3, 24 simulações, 1 núcleo com o PC ocupado). De manhã, cada simulação custava 1,09 s com a nota de material no fim e 1,52 s com a rede: o dobro de 28/11, por causa da leitura das cartas e dos ensaios do motor ("essa ação tem alvo?").

- A checagem de progresso serializava o estado inteiro em JSON ~150 vezes por simulação (~1,5 ms cada) só para pegar laços infinitos. Sem ela: 0,86 s (−21%).
- Os ensaios do motor copiavam o estado inteiro ~80 vezes por simulação (~2,7 ms cada, quase tudo nas cartas dos heróis). Sem eles: 0,81 s (−26%; só como teto, porque são necessários). Sem os dois: 0,48 s.
- A rede no fim soma +0,43 s.
- Estimativas da manhã: checagem barata −20%; cópia leve −15% a −20%; treino com os lotes juntos 2× a 4×; posições inimigas guardadas e tradução mais leve −5% a −10% cada.
- Resultado: checagem barata + cópia leve levaram a simulação a 0,64 s (1,7×) com a nota de material e 1,03 s (1,5×) com a rede; com as posições inimigas, **0,56 s e 0,81 s** (1,9× desde a manhã).

**Ler as cartas custa:** a nota rápida passou de 0,6 para 0,8 ms por carta nas simulações (1,4×) com a leitura passo a passo; na decisão de verdade, ensaiar cada carta numa cópia custa ~15 ms por carta. Na auditoria, copiar o jogo para perguntar ao motor custava 4,8 ms, contra 0,47 ms da nota rápida por carta (→ Bot ao vivo). A conferência de mira de cada carta (02/12) não custou nada: partidas só de regra de bolso a 0,75 s por rodada, contra 0,82 s sem ela, e mais curtas (6 rodadas em vez de 7 nas quatro sementes).

**Custos de partida, para referência:** em 28/11, uma rodada LONG com 8 simulações por decisão custava 27 s no 1v1, 3,6 min no 2v2 e 10,3 min no 3v3; com 32, 15 min no 2v2 e 38 min no 3v3. O custo cresce bem mais rápido que o número de heróis, porque cada simulação joga duas rodadas com todos. Hoje: partida da regra de bolso ~6 s; rodada 3v3 da g5p 5,0 min e da g6 13,1 min no PC (→ Geração de partidas).

### Onde o gabarito gasta o tempo (04/12)

3 decisões reais do gabarito numa partida 3v3 da g6 (5, 5 e 7 opções, 16 simulações por opção, ~4–6 min cada com o medidor ligado). Quase tudo está nas 2 rodadas simuladas depois de cada opção. Partes aproximadas, que se sobrepõem:

1. O menu do motor conferindo se cada ação tem o que fazer, copiando a partida inteira a cada conferência: ~23%.
2. A escolha de casa ou alvo testando todas as casas contra todos os filtros: ~25%.
3. A regra de bolso lendo cartas e posições para decidir as jogadas das simulações: ~35%.
4. A rede no fim de cada simulação: ~16%, quase todo em montar a "foto" (a conta da rede é ~1,5%).
5. Sortear as cartas escondidas e chegar à decisão: ~0,3%.

Por isso juntar as avaliações da rede em lote, usar a placa de vídeo ou dividir o gabarito em mais processos não ajudaria. Os ganhos estão no motor e na regra de bolso, que são as mesmas peças das simulações do bot ao vivo.

**As seis mudanças de 04/12 (`a8b733a`).** Régua: as mesmas 2 decisões reais do gabarito (5 opções, 4 simulações por opção), código antigo e novo alternados, 2 rodadas cada: 55,7 → 48,0 s, valores idênticos; partidas de conferência idênticas e 5.614 testes passando.

1. A busca de unidade convertia o id de texto a cada comparação.
2. A escolha de casa testa primeiro o alcance, só nas casas que cabem nele, e o alcance confere a distância antes da conexão.
3. Sem efeito de barreira em jogo (Static Barrier, Spinning Blade), o obstáculo é só a casa.
4. As casas do tabuleiro, que não mudam, deixam de ser copiadas nos ensaios do motor e nas cópias da busca.
5. A regra de bolso calcula as posições inimigas uma vez por mão de cartas e por pergunta de ação, em vez de por carta ou opção.
6. As peças e ligações da "foto" da rede são montadas sem a validação completa quando não há o que validar além de números válidos, que continuam conferidos.

Ficou abaixo da estimativa de 1,5–2×: o tempo está espalhado, sem um gargalo único, e cada ajuste rende 2–5%. O que sobra de maior: copiar a partida nos ensaios do motor (~12%), montar a "foto" da rede (~15%) e a regra de bolso lendo o texto das cartas (~10%).

### Gravar custa mais que jogar (04/12)

Régua: 2 partidas LONG 3v3 só com regra de bolso, 641 registros de "quem ganha".

| Medida | Valor |
|---|---|
| Gravar um registro, tabela v2 | 90,6 ms |
| Gravar um registro, tabela v3 (duas medições) | 89,9 e 91,1 ms |
| Jogar uma partida da regra de bolso | ~6 s |
| Gravar só os registros de quem ganha dessa partida | ~29 s |
| Onde vai o tempo da gravação | montar a "foto" ~45%, converter em números ~23%, conferências ~21% |
| Ligações por foto | ~3.800, das quais ~3.500 do tabuleiro fixo (3.242 de vizinhança entre casas), iguais em toda foto |

**Degrau 1 (4 partidas de teste):** uma 3v3 leva ~55 s, dos quais ~6 s de jogo e ~50 s de gravação; ~650 linhas por partida (230 a 495 de jogada, 173 a 361 de quem ganha) e ~2,2 MB. Dá ~49 partidas por hora por núcleo, contra ~1 da g6.

**Gravação ~1,5× mais rápida (`43546fe`, 04/12 13h40):** as ~3.500 ligações fixas do tabuleiro são montadas e ordenadas uma vez por mapa e reaproveitadas em toda foto; na conversão em números e nas conferências, as ligações sem conteúdo nenhum pulam as checagens, que nelas não conferem nada. Medido com as três versões rodando ao mesmo tempo, sob a mesma carga (a geração ocupava a máquina), 2 rodadas: antes 296 e 305 ms por registro; só a primeira parte, 225 e 212; as duas, **211 e 197**. A gravação saiu idêntica nas três (mesma impressão digital, `96ffe6b31281`). A geração do degrau 1 foi religada com esse código nas duas máquinas.

**06/12, com o upgrade por ensaio:** a partida 3v3 foi de 6,4–6,6 s por rodada para 10,1–11,2 s (+55% a +70%; seeds 11 e 12, os jogos mudam de duração, por isso por rodada). Onde vai o tempo, partida de 46 s sem perfilador: ensaio do upgrade 16,7 s (78 opções, ~0,21 s cada), montar o grafo 8,3 s (14 ms por foto), converter em números 7,9 s (14 ms), juntar 3,0 s, projetar a visão 2,3 s, conferir o valor estável 1,8 s, jogar ~6 s. **Melhora que acompanha:** o vetor de cada ligação fixa do tabuleiro (~3.600 por foto, 2,09 milhões por partida) é guardado e reaproveitado (`_bare_relationship`); a partida foi de 51,3 s para 46,4 s (−10%), com todos os arrays idênticos. Saldo: +45% por rodada na seed 12 (9,3 s contra 6,4 s), para você decidir. **Segunda melhora (06/12 madrugada, `8155447`):** o grafo montado não é mais validado inteiro de novo (cada peça e ligação já nasce validada; as fixas vêm de um cache cuja chave são as próprias referências; a vetorização confere as referências outra vez): −4,5% por partida, arrays idênticos (a mesma partida lado a lado, com a geração rodando: 116,6 s → 111,3 s). Tentado e desfeito: pular a conferência dos vetores de quem ganha montados na própria coleta (−4%), porque ela também barra número que estoura o float32, e a vetorização não. Saldo das duas melhoras: ~−15%; o ensaio continua ~+40% por rodada.

**Como medir sem se enganar:** com a geração rodando, a mesma versão variou de 215 a 287 ms entre uma rodada e outra. Comparação de velocidade só vale com as versões rodando ao mesmo tempo, ou alternadas com a máquina parada.

A v3 não deixou a gravação mais lenta. Em 03/12, montar a "foto" já custava ~0,1 s por avaliação, com ~3.700 ligações validadas uma a uma.

### Treino na placa de vídeo

- 29/11: um lote de 64 decisões passou de 210 para 80 ms na placa, depois de tirar uma checagem que fazia a CPU esperar a placa 1.296 vezes por camada; a mesma mudança levou a CPU de 380 para 300 ms.
- 03/12: a placa ficava ~85% parada, porque cada passo rodava 8 lotes pequenos, um de cada vez, com milhares de operações miúdas. Agora os 8 pacotes viram 2 passadas (jogadas e avaliação), com o mesmo peso por linha: o passo caiu de 1,73 para 0,96 s (1,8×), e o gradiente sai igual até o arredondamento (diferença 1e-6, `runs/scripts/merge_grad_check.py`). Preparar o passo seguinte durante o cálculo deu só 2% e ficou de fora.
- `--merge-chunks N` (03/12, `32c84dc`): passa no máximo N pedaços por vez e soma os gradientes, o que dá o mesmo passo, porque a perda é uma soma por pedaço. Foi o que fez a rede 2× mais larga caber nos 16 GB: com 3 camadas não coube; com 2, só com isso. Com N = 3: pico de 12,4 GB, 1,2 s por passo.
- 06/12, tentado e desfeito (`79b3750`, revertido): carregar os pedaços dos passos seguintes enquanto o atual treina. Num passo de 8 pedaços, abrir os arquivos leva ~0,47 s e juntar ~0,14 s, mas 300 passos na placa livre deram 0,92 s por passo antes e 0,94 depois: as linhas de carregamento disputam a trava do Python com o treino, e o tempo total não muda.
- Em 03/12, às 00:29, o sistema atualizou o driver da NVIDIA, e a placa só voltou depois de reiniciar o PC.
- Ainda não feito: a rede dentro da busca avaliando tabuleiros em lote, juntando os pedidos de todos os processos numa chamada só à placa. Não ajudaria o gabarito, onde a rede é só ~16% do tempo (acima).

### Testes

- 30/11: a bateria rápida caiu de 42 para 3,7 min em 14 processos. Deixa de fora só os dois arquivos que treinam redes de verdade (11 min ou mais cada), que rodam quando o código do Gen1 muda. Um teste que falhava às vezes comparava números de arquivo que o sistema reaproveita; corrigido. A bateria completa, então com 5.577 testes, rodava em 6 min.
- 03/12: com `pytest-xdist`, a bateria completa (5.614 testes) caiu de 32 min para ~4,5 min com `-n 14 --dist worksteal`; o piso é o teste mais lento, ~2,5 min.

**Adiado em 28/11:** o estado compacto do motor (mapa e cartas por id). Desfazer uma jogada já leva 2 a 3 ms, e não muda nada para quem joga.

## Bot ao vivo

- Servidor de teste na porta 8018, com 14 processos de busca por decisão (`GOA2_SEARCH_WORKERS`; ~150 MB cada; desligado por padrão). Cada processo sorteia as próprias cartas escondidas e continuações; no fim, os votos são somados e ganha a jogada mais visitada. Com dois bots pensando ao mesmo tempo (no planejamento), eles dividem os núcleos.
- 5 s por decisão (eram 2; máximo 15).
- **Híbrido desde 02/12:** `GOA2_HYBRID_VALUE_MODEL=caminho:digest` (`fc8cfa5`); a rede `policy-exp-c` é carregada uma vez em cada um dos 14 processos e dá a nota onde cada simulação de 2 rodadas para. Fica até uma rede nova vencê-la.
- `GOA2_REPLAY_API=1` deixa o visualizador do jogo abrir os replays dos confrontos.
- **A rede `policy-exp-c` só funciona com a tabela antiga (v2).** Para religar o servidor, usar o código fixo em `goa2-backend.wt/live-bot-v2` (commit `ecc86c3`, criado em 04/12): `PYTHONPATH=../live-bot-v2/src`, rodando da pasta `ludoroo-ai` com o mesmo `.venv`. O código atual (v3) recusa essa rede.

### A trava: quando a busca pode contrariar a regra de bolso

Desde 28/11, a busca só troca a escolha da regra de bolso quando há evidência: a medição mostrou que, nas jogadas calmas, ela escolhia no ruído. Com a trava de 2 desvios, a sorte sozinha passava em ~2% a 5% das comparações sem diferença real (mais quando há várias alternativas). Em 03/12, a seu pedido, a trava subiu para 3 desvios (`PROD_EVIDENCE_Z`): ~0,1%. O custo: a busca só contraria a regra de bolso quando ganha com folga grande. Vale para o servidor e os confrontos; o gerador de partidas e o gabarito não usam trava. Nas três partidas até 03/12, os bots jogaram a carta da regra de bolso em 83% das escolhas (211 de 253).

Desde 05/12 (`51a12d9`), a trava também exige **8 simulações ou mais em cada uma das duas opções** comparadas; antes bastavam 2. Com o PC ocupado pela geração, a busca do servidor fez ~2 simulações por opção, a variação medida saiu quase zero, e um "ficar parado" com sorte passou a trava: o Mrak ficou na base na rodada 1 da partida `b2b29f57f0ea`. Com 30 segundos (56 simulações), a mesma posição mantém a viagem rápida, embora as simulações ainda deem nota um pouco maior a ficar (0,62 contra 0,53, dentro da margem).

Também desde 05/12 (`d59f8d8`): quando a busca descarta a favorita da regra de bolso, ela não pega simplesmente a opção de nota mais alta. Elimina só as opções claramente piores que a melhor e, entre as que sobram, vale a preferência da regra de bolso. Motivo: na partida `8ea6a1597695` o Trinkets descartou atacar e ficou parado (nota 0,57) em vez de andar (0,50), uma diferença dentro da margem.

### A regra de bolso hoje

- Prioridade da ação da carta: Ataque 5 · Habilidade 4 · Viagem rápida 3,5 · Movimento 3 · Defesa 2 · Limpar 1 · Ficar 0. Toda habilidade vale 6 na nota da carta; decidido não mexer (03/12): estilo de jogo fica para a busca e a rede aprenderem.
- Só regras de erro, nada de estilo (28/11): ficaram "ataque sem alvo não vale" e "defender com a menor carta que segura"; saíram "dourada pela iniciativa" e "andar acima de qualquer habilidade".
- Herói e lacaio valem o mesmo como alvo, com desempate por sorteio (30/11, `60ad569`); antes eram 10 e 5. Aliado como alvo vale −5.
- A posição conta a distância até a zona de batalha (29/11). Avança para o trono e defende quando ia morrer.
- Herói de várias peças (Razzle): andar e viagem rápida valem o que a melhor peça ganha com eles (05/12, `d59f8d8`). Antes essa conta era pulada e valia a nota fixa, em que qualquer habilidade (4) ganhava da viagem rápida (3,5): a Razzle trocava de lugar com um aliado dentro da base em vez de sair.
- Pergunta de sim/não: "sim" vale 1 e "não" vale 0 (05/12). A regra de bolso já respondia "sim" pela ordem da lista, mas a busca desempatava no ruído e o NebKher jogou a Diabolical Laughter sem rir, duas vezes. A risada agora nem é perguntada (abaixo); as perguntas de sim/não que sobram são todas de cartas finais (nível 8): Arien, Cutter, Garrus, Gydion, Min, Silverarrow, Swift, Tigerclaw, Wasp, Widget e Wuk. Em todas, "não" só deixa de fazer o bônus da carta.
- Risada do NebKher automática no motor (05/12, `goa2/engine/steps/effects.py`, `LaughStep`): quem joga a Diabolical Laughter sempre ri. A carta diz "you may", mas recusar desperdiça a carta e rir não custa nada. Vale só neste ramo (servidor de teste e geração); o jogo principal ainda pergunta.
- Modos de "escolha um" e qual feitiço lançar são testados numa cópia do jogo (05/12, você pediu). Antes, todo modo valia 0, e o Gydion lançava o primeiro feitiço da lista. Agora cada opção é jogada até o fim da ação, com as escolhas seguintes do herói pela regra de bolso, e vale o que a ação fez: vidas, moedas, lacaios derrotados (os que a virada da onda tira do tabuleiro não contam como perda) e meia vida por zona que o herói avançou rumo à luta. Na partida `fd88f5cd1711`, a Rapid Redeployment do Trinkets: derrotar o pesado colado 1,4, andar e pôr a torreta 0. É um empurrão, não uma regra: em 1 de cada 4 vezes a regra de bolso sorteia o modo, para as partidas de treino continuarem mostrando o que vale preparar (torreta, ficha); a busca recebe o testado como favorito. Limite: preparar algo para depois vale ~0 nessa conta. Custo ~6% do tempo da regra de bolso (cada teste para onde a ação termina).
- Na própria base, longe da luta, sair ganha de habilidade (05/12).
- Fichas pelo dono: limpar ficha de aliado vale −5, de inimigo +5; a ação de limpar só pontua com ficha inimiga ao alcance; com toda opção ruim e pular permitido, pula (antes nunca pulava). Recuperar uma carta do próprio descarte e escolher aliado quando só há aliados valem 1, acima de pular (05/12).
- Busca: com uma defesa que salva como favorita, deixar o herói morrer exige o dobro de evidência (z ×2, mínimo 0,05) (05/12).
- Cartas que trazem as peças: a Dragon Bond do Widget (Pyro), a Awaken! do Mortimer (zumbis), a Mystic Saplings do Wuk (árvores, raio 3) e a Salvage Parts do Trinkets (torreta, ao lado dele) ganham o empurrão das cartas de abertura (+1,5) enquanto nenhuma dessas peças está na zona de batalha e a carta consegue pôr uma lá (Pyro no raio; zumbi ao lado dele ou em ponto de nascimento no raio 4). Não são cartas de abertura: longe da luta as peças não servem (você, 05/12). Ganham de carta de movimento, perdem para ataque bom. Sem elas, as outras habilidades desses heróis não fazem nada: o Widget jogou 8 habilidades do Pyro só pelo movimento (`4aa7a270ccab`) e o Mortimer abriu "escolha até N vezes" sem escolher nada 10 vezes na varredura. Teste nas 6 partidas da varredura com o Mortimer (mesmas sementes, regra de bolso, sem e com a regra): a Awaken! passou a sair no round 1 turno 2 em todas (antes, do R1T2 ao R4T2), os turnos com zumbi na luta subiram de 0–83% para 83–90%, e o Mortimer venceu 4 de 6 (antes 2). Wuk e Trinkets já chamavam cedo (R1T2 a R2T1); com a regra, sempre R1T2; Wuk venceu 4 de 6 (antes 1), Trinkets 2 de 8 (antes 1). A torreta do Trinkets fica na luta em só 30–50% dos turnos dele, com ou sem a regra: problema à parte. A dourada Rapid Redeployment também põe a torreta, mas ficou de fora (carta dourada, com modo de abater lacaio).
- Lacaio pesado imune nunca atrai os heróis, nem quando só um lacaio o protege (05/12). A exceção de 02/12 fazia o pesado atrair tanto quanto o protetor; como a posição mede a distância até o inimigo mais próximo, no round 6 da partida `8ea6a1597695` Mrak, NebKher e Trinkets ficaram os três colados no pesado vermelho e ninguém foi matar o lacaio que o protegia, então a onda nunca virava. O protetor, um lacaio comum, continua atraindo; quando ele cai, o pesado passa a atrair.
- Habilidade que não muda nada vale o mesmo que ficar parado (05/12): se o texto da habilidade é só de efeitos automáticos, ela é testada numa cópia do jogo, passo a passo; se nenhum passo muda o jogo, não conta como habilidade (Crowd Control da Razzle com uma peça só). Habilidade que muda algo inútil (trocar com aliado na base) não é pega: isso já seria julgar estilo. Custo: ~5% do tempo da regra de bolso.
- **Correções da varredura dos 32 heróis (05/12, aprovadas por você, todas):**
  - *Upgrade:* nos bots ao vivo e nas varreduras, cada opção (cor e carta) joga a rodada seguinte numa cópia, com os mesmos sorteios para todas, e vence a que sai à frente em vidas (empate: sorteio). Custa ~0,4 s por opção, ~2 s por escolha; uma partida automática inteira ficaria 16× mais lenta, por isso as simulações da busca sorteiam dentro da oferta; a geração do degrau 1 ensaia desde 06/12 (→ Formato de gravação). Antes era sempre a primeira carta da cor de ataque: metade das cartas II/III nunca entrava em jogo. Frente a frente (`runs/scripts/upgrade_arena.py`, 800 partidas só de regra de bolso, lados trocados), o time que ensaia vence 60,4% ± 3,4 do que sorteia (ganha os dois lados em 121 seeds, perde os dois em 38).
  - *Defesa com texto* (primária DEFENSE ou DEFENSE_SKILL, 26 cartas no jogo): é jogada numa cópia até o passo do combate, e conta se bloqueia ou não. Dodge e Sidestep contra ataque à distância, Parry e Riposte corpo a corpo, Crowd Control com as peças por perto. Antes valia o número impresso, e o herói passava com a carta certa na mão.
  - *Peça da Razzle que age:* no ataque, a que tem o melhor alvo; nas outras ações, testada numa cópia. Antes era sorteada.
  - *Ataque depois de andar* (Combat Reflexes): na hora de agir, sem ninguém colado, lê o texto como o planejamento já lia.
  - *Habilidade com condição que falha* ("se estiver ao lado de terreno", "se estiver com raiva", "se houver dois heróis no raio"): não faz nada, vale como ficar parado. A contagem que alimenta a condição passou a ser lida como os outros passos de contexto. A Angry Roar sem raiva continua valendo (deixa o Ursafar com raiva). **Exceção (sua escolha, 06/12):** se a condição depende de heróis inimigos, que agem e se movem antes da vez do herói, a habilidade conta como aberta mesmo falhando agora (`_ENEMY_CONDITION_SKILLS`, 22 cartas: Death Seeker, Death Trap, os Rituals e a Necromancy do Dodger, Make a Stand/Hold Ground/Battle Ready, Close Support/Covering Fire, Decoy, True Grit/Die Hard, Devoted Followers, Time Capsule; Sniff Out, Eyes on the Prey e Apex Predator só com raiva; Runetrap/Runebomb só com runa ativa). Lida "agora", o Dodger perdia ~6 pontos e a Whisper ~4; com a exceção, nas mesmas 1.800 partidas, Dodger 38,6% → 43,8% e Whisper 51,5% → 55,0% (a leitura antiga dava 44,4% e 55,3%). Condição no próprio herói, nos aliados ou nos lacaios continua lida como está (das 48 cartas que a leitura nova mudou, em 80 partidas com os 32 heróis).
  - *Cada escolha de unidade é lida adiante:* a Phantasmal Warrior só vale ataque se alguma ilusão tem casa colada num herói inimigo; a Tree Slam, se depois de arrancar a árvore há alvo. Conferido em 9.717 leituras de 20 partidas: 6% mudaram, todas as que olhei de "aberta" para "fechada" estavam certas.
  - *Passo opcional que a carta do inimigo oferece* (Throw the Gauntlet): recusa.
  - *Exposição* (você escolheu, é estilo): terminar o movimento onde um herói inimigo que ainda age no turno alcança com o ataque revelado, sem carta na mão que segure, custa 5 por herói (meia zona). Só informação pública.
  - Velocidade: as partidas ficaram ~12% mais longas (morre-se menos); por rodada, ~3% mais baratas que antes, porque o motor, dentro de um ensaio, para no primeiro modo útil de um "escolha um" (o resultado só depende de existir um).
- Viagem rápida: qualquer destino vale mais que pular. Renasce sempre que pode (29/11).
- "Escolha um": não prefere nenhuma opção (01/12, `2e5a2da`).
- Confere a mira de cada carta (cerca de 40 efeitos em 18 heróis, 11 deles no grupo de treino) e dá à Reload! a nota do ataque que ela repete (02/12, `5baaca5`).
- Lê as cartas (03/12; abaixo).

**Dicas fracas, só no bot ao vivo** (o treino fica sem elas): avançar longe da luta; guardar carta de ataque; as prateadas de abertura de Gydion, Snorri, Ignatia e Silverarrow (29/11); viagem rápida em vez de andar, salvo quando andar entra numa zona com inimigo ou o movimento da carta faz algo próprio (29/11; na 3ª partida os bots já seguiam isso em 20 das 22 vezes em que valia).

**Prova de especialista** (casos de jogada certa, para medir o bot ao vivo; não confundir com o gabarito do treino): 17% → 44% em 28/11; 85% com 9 casos e 90% com 10 casos em 29/11.

### Leitura das cartas (03/12)

A nota rápida decide a carta quando a busca não tem certeza e joga por todos os heróis dentro das simulações. Até 03/12 ela não sabia o que cada carta podia fazer naquela posição. A auditoria (sugerida por você, depois da Blink Strike da partida `ab482f6d7775`) comparou, nas 10 partidas gravadas mais recentes, o que a nota achava de cada carta com o que o motor deixaria fazer:

| Momento | Base | Cartas em que a nota erra | Cartas jogadas com erro |
|---|---|---|---|
| Antes | 1.578 escolhas, 5.466 cartas na mão | 11,5%: 8,7% habilidades que o motor não deixa (Suppress, feitiços do Gydion, Swoop In, Siren's Call, Gifts of Nature, Toss Away); 2,1% ataques que existem e ela não via (Combat Reflexes, Throwing Axe, Mad Dash); 0,7% ataques fantasmas (Tree Slam) | 198 (12,5%) |
| Passo 1 (`de92ef8`, `c9e10f1`) | as mesmas 10 partidas | decisão real: 0; simulações: habilidades fantasmas de 8,8% para 3,9% | decisão real: 0; simulações: 7,4% (120) |
| Passo 2 (`c6ecb50`) | 1.622 escolhas | — | 7, três delas a Combat Reflexes de propósito |

- **Passo 1:** na decisão de verdade, a nota pergunta ao próprio menu do jogo o que cada carta pode fazer, ensaiando numa cópia da partida (~15 ms por carta); a busca usa isso só na raiz. Nas simulações, uma conferência barata pergunta à primeira escolha da carta se há algo a escolher, sem copiar. Sobravam as cartas de "escolha um" (Tree Slam, Throwing Axe), os feitiços do Gydion e os ataques que exigem andar antes (Combat Reflexes).
- **Passo 2:** nas simulações, a nota lê o texto da carta passo a passo na posição de verdade, como o menu, mas sem copiar a partida. Cada modo de "escolha um" é lido separado (Tree Slam, Throwing Axe, Reload!). A carta de escola de magia do Gydion só conta se houver feitiço preparado com algo a fazer, e feitiço de ataque com alvo vale como ataque. A cópia da Reload! é lida como a carta copiada. Ataque depois de "você pode andar" (Combat Reflexes, Mad Dash) só vale se houver inimigo atacável ao alcance do movimento. A escolha de alvo sabe que é um ataque e respeita a imunidade. Os três Combat Reflexes restantes: o jogo oferece o ataque, mas o único inimigo perto é imune, e o bot não conta como ataque.
- Corrigido junto no motor: com o livro de magias vazio (primeira rodada do Gydion), o jogo oferecia a habilidade de magia, que não fazia nada; agora não oferece, e respostas gravadas continuam valendo. O Mac recebeu as regras novas.
- Confronto "lê × não lê" (`gen1_arena --mode cards`, 3v3, 10 s por lance, 30 pares): 35 de 60 (→ Treinos e resultados).

### A nota no fim da simulação

**Nota de material** (bot de referência): vidas + 0,1 por moeda + 0,25 por ponto de lacaio (comum 2, pesado 4), mais um bônus pequeno no efeito imediato da jogada. A posição da wave não entra; ela só conta quando o push termina o jogo, o que quase nunca cabe em 2 rodadas. Para a busca, ir até a wave não vale nada, e acertar um herói vale.

**Ajuste pelos dados (01/12):** regressão logística nas linhas de valor das 2.103 partidas de treino (g0 a g3), conferida nas mesmas 140 separadas das redes:

| Nota | Acerta quem ganha | Erro da probabilidade |
|---|---|---|
| Nota de material | 65,6% | 0,624 |
| Mesmos itens, pesos ajustados | 67,2% | 0,612 |
| Ajustada, com a zona da wave | 70,2% | 0,588 |
| Rede `all-g3-model` (referência) | 68,8% | 0,550 |

Pesos, em vidas: zona de wave 1,78; lacaio 0,39 (por unidade); moeda 0,03. Abater um herói (1 vida + moedas) vale ~2,5 lacaios; o número sai das partidas, não de preferência nossa. No confronto (`FittedMaterialLeafEvaluator`, `gen1_arena --mode fitted`, `runs/scripts/night_fitted.sh`) empatou, 30 de 60. Depois de levar push, os heróis com a nota nova ficaram a 1,1 casa da wave, contra 1,95; mataram 12 lacaios, contra 10. Muda o comportamento no sentido esperado, mas não ganha mais partidas: a nota de material ficou como está. A rede no fim (bot híbrido) já faz isso sozinha (→ Treinos e resultados, confrontos).

**Ajuste de novo, nas partidas do degrau 1 (05/12),** com nível e itens, a pedido seu (você perguntou se a conta leva em conta as moedas e os upgrades do inimigo). Regressão logística nas linhas de valor de 4.000 partidas da h2 (regra de bolso contra regra de bolso), conferida em outras 1.000 (`runs/scripts/fit_weights.py`):

| Nota | Acerta quem ganha | Erro da probabilidade |
|---|---|---|
| Nota de material (a de hoje) | 65,8% | 0,599 |
| Só vidas | 66,9% | 0,580 |
| Vidas, moedas, lacaios ajustados | 67,1% | 0,580 |
| + nível e itens | 67,4% | 0,579 |

Pesos em vidas, por fase:

| | Moeda | Nível (somado no time) | Item | Lacaio |
|---|---|---|---|---|
| Rounds 1–3 | 0,27 | 0,40 | 0,33 | −0,31 |
| Rounds 4–6 | 0,04 | 0,29 | 0,08 | 0,09 |
| Round 7+ | ~0 | ~0 | ~0 | 0,27 |

- Moedas e upgrades pesam no começo (um nível a mais vale ~0,4 vida nos rounds 1–3) e quase nada no fim; no todo, somar nível e itens melhora a previsão pouco (67,1% → 67,4%).
- A onda: com a luta na praia azul o vermelho ganha 54,5%, na vermelha 45%; mas com as vidas iguais, a posição da onda não muda nada (~50% em todo caso, separado por fase e por ondas restantes). Quem empurra é quem está matando heróis. Diferente do ajuste de 01/12 (onda 1,78, em partidas g0–g3, já apagadas).
- Ressalva: são pesos de como a regra de bolso joga, não de como um bom jogador joga. A rede de valor já vê moedas, nível, itens e cartas.

## Partidas avaliadas com você

O motor deixou de oferecer ação sem efeito em 29/11 (noite de trabalho sozinho): ataque ou habilidade cujo primeiro passo obrigatório não tem nenhuma opção não aparece no menu. Para saber, o motor ensaia a escolha numa cópia do jogo até a primeira decisão. Vale também para as magias do Gydion: magia de ataque sem alvo não pode ser lançada (antes era gasta sem fazer nada). Várias correções abaixo refinam essa regra.

**1ª partida (28/11).** Todos abriam com a carta dourada, e no empate do mesmo time decidia quem não estava empatado. Corrigido: decidem os empatados, e a regra de bolso perdeu as regras de estilo. Coisas como a prateada do Gydion na R1T1 só a rede vai enxergar.

**2ª partida (29/11).** Os bots iam para a base inimiga e ficavam dançando lá. Agora a posição conta a distância até a zona de batalha, e o bot ao vivo ganhou as dicas fracas.

**3ª (Xargatha) e 4ª (Silverarrow), 29/11.** Na 3ª, a busca pegou bem os seus descuidos (Swift e Tigerclaw te mataram duas vezes). Corrigido:
- Repetir da Cleave: o motor perguntava "repetir?" mesmo quando o único herói ao lado estava imune (Tigerclaw na Blend into Shadows). Agora só pergunta se a repetição tem alvo. O defeito vinha de antes do nosso trabalho.
- Wasp na base: escolhia viagem rápida e pulava o destino, 6 turnos seguidos, porque a nota de posição era negativa longe da luta e pular valia zero. Agora qualquer destino vale mais que pular; refeitas as 6 decisões, o bot sai da base em todas.
- Renascer: o Swift passou a vez de renascer uma vez sem ganhar nada; agora renasce sempre que pode.
- Viagem rápida virou dica fraca do bot ao vivo.

Na 4ª sobraram erros pequenos. Fim dos ajustes à mão: daqui o bot aprende sozinho.

**5ª, de Wasp (30/11, `97a0a0155cba`).** Você (Wasp), Misa e Swift contra Garrus, Gydion e Tigerclaw. O vermelho ganhou por push na R7T1 com 3 vidas contra 6: perdeu a troca de mortes e ganhou a guerra de lacaios.

| Lance | Quem matou | Quem morreu | Dava para defender? |
|---|---|---|---|
| R2T2 | Gydion | Wasp | Não (precisava 4, tinha 1) |
| R4T3 | Wasp | Gydion | Não (precisava 3, tinha 2) |
| R4T4 | Garrus | Wasp | Não (precisava 8) |
| R5T1 | Swift | Tigerclaw | Não (precisava 5, a melhor tinha 4) |
| R5T3 | Gydion | Misa | Sim, mas era um lance apertado |
| R6T3 | Gydion | Swift | Não (segurou o 1º ataque, ficou sem carta para o 2º) |

- Lacaios na zona (vermelho × azul) no fim de cada rodada: R1 4 × 4; R3 4 × 3 → 4 × 2 (a Wasp matou um, a batalha tirou outro); R4 4 × 2 e push, a lane recuou de Mid para BlueBeach (o azul estava 2 contra 4 e nenhuma das suas 12 ações atacou lacaio); R5–R6 5 × 5 → 2 × 2; R7T1 2 × 0, Wasp e Misa mataram os dois últimos e veio o push final.
- Quem ganhou a guerra de lacaios foi o humano: os bots dos dois times iam no herói sempre que havia um ao alcance, e o azul passou da R2 à R5 sem matar lacaio. Na R7T1, com herói e lacaio no mesmo ataque, a Misa escolheu o lacaio porque a busca viu a vitória imediata. Causa: a regra de bolso dava 10 a herói e 5 a lacaio, e a nota de material não vê a lane. Decisão: herói e lacaio valem o mesmo; a lane não entra na nota; o push fica para a rede aprender (`60ad569`).
- Misa na R5T3: a conta do motor estava certa. Magic Missile 1 + upgrade do Gydion 1 = ataque 2; com −1 do lacaio, ela precisava de defesa 3. Tinha a Sudden Breeze (5) e a Living Tornado (3) e passou. Ao redor estavam Tigerclaw (com Combat Reflexes, ataque 4+1, na mão) e Garrus, e defendendo ela ficaria sem carta no turno 4. Repetida com 15 s, a busca passou em 2 de 4 vezes. Jogando o resto até a R6, defendendo com a verde ela morre depois e o vermelho fica 1 a 2 vidas atrás; passando, o saldo fica entre −1 e +1. Lance apertado, sem regra nova.
- Tigerclaw envenena o aliado (R3T2, notado em 01/12): o Poisoned Dagger ("dê a um herói no alcance um marcador de veneno": −1 de iniciativa, ataque e defesa) foi no Gydion, do mesmo time. O motor está certo: a carta não diz "inimigo", e só Garrus e Gydion, os dois aliados, estavam ao alcance. A regra de bolso põe usar a carta acima de andar e dá −5 a aliado como alvo; os dois empataram em −5, e a busca não trocou por andar ou ficar. Decisão: não interferir (raro, legal e com usos, por exemplo mudar a ordem dos turnos). Se custar partidas, a rede aprende a evitar.

**6ª, de Brogan (01/12, `4d817e4bae3c`).** Você (Brogan), Wuk e Gydion contra Swift, Min e Tigerclaw. Encerrada na R5T2 porque os bots erravam demais; o azul morreu 6 vezes e o vermelho nenhuma.
- Defesa sem erro: nas 6 vezes em que um bot passou, nenhuma carta segurava, e nas outras ele usou a de menor sobra.
- "Escolha um": Tree Slam do Wuk (R2T1, R4T1), Reload! do Swift (R2T4, R3T4) e Trample do Wuk (R3T4) sempre caíam na última opção, que não fazia nada; a regra de bolso lia qualquer número como "quanto mais, melhor". Como as simulações usam a mesma regra, atacar com o Tree Slam parecia inútil também para a busca, que em R3T1 e R5T2 trocou o ataque ao lacaio por andar. Corrigido (`2e5a2da`): o motor não oferece a opção sem alvo (o ensaio desce pelos passos já empilhados) e a regra de bolso não prefere nenhuma opção. São 65 escolhas desse tipo, em 25 heróis.
- Ficar parado: 3 turnos em HOLD podendo se posicionar (Wuk R1T2, Swift R2T2, Gydion R3T2) e o Min "andando" para a mesma casa podendo atacar (R2T3). Sem causa achada na época.
- Noção de perigo: Swift e Tigerclaw terminavam o turno ao alcance de Brogan e Gydion só com defesas até 3, contra ataques de 5 a 7. A regra de bolso não mede o dano que o inimigo pode causar, e a busca não enxerga: é para a rede aprender (a tarefa extra "vidas na próxima rodada" mira isso).
- Menor: com o Mystic Saplings, o Wuk às vezes remove a árvore que acabou de plantar.

**7ª, de Brogan, e a wave esquecida (01/12, `e964b471ba5d`).** Mesmos heróis da 6ª, "escolha um" já corrigido. O vermelho ganhou por eliminação na R7T2, 5 vidas contra 0; o azul morreu 6 vezes (4 pelo Brogan) e o vermelho 2. Você notou que os bots atacam demais e esquecem de se posicionar para a próxima wave.

| | 6ª | 7ª |
|---|---|---|
| Turnos sem efeito no "escolha um" | 5 (opção sem alvo) | 4, todos do Tree Slam sem nenhuma opção com alvo (R3T2, R4T1, R5T2, R6T1) |
| HOLD podendo se posicionar | 3 | 4 (Min R1T4, Swift R5T3, Wuk R5T4, Swift R6T1) |
| Andar para a mesma casa | 1 (Min) | 0 |
| Defesas | todas certas | certas, menos uma (Gydion R6T1) |

- No fim da R3, o vermelho ficou sem lacaios no meio e a wave foi para a praia vermelha, a um push da base vermelha. Na R4 inteira, os seis heróis (o Brogan também) ficaram no meio, a 3–8 casas dela, e nenhum herói matou lacaio. No jogo todo, Wuk e Gydion mataram 0 lacaios, os bots azuis 2 e o Brogan 3. Nas R1–R3, os bots vermelhos mataram heróis 3 vezes, mas os lacaios vermelhos no meio caíram de 6 para 1. Daí veio o ajuste da nota pelos dados (→ Bot ao vivo).
- Na R5, Brogan e Wuk foram à praia e os lacaios vermelhos ganharam a batalha (6 × 3); a wave voltou ao meio. Nas R6–R7, o Wuk ficou na praia a 2–3 casas da wave plantando árvores, e o Gydion renasceu e ficou a 5 casas preparando feitiços. Quem lutou na wave foi o Brogan, sozinho contra os três azuis.
- Defesa: certas, inclusive o Sidestep do Tigerclaw (R5T3), que bloqueia ataque à distância de qualquer valor. Na R6T1, o Gydion já não tinha carta que segurasse o 2º ataque (precisava de 6), jogou a de 3 e morreu do mesmo jeito: perdeu a carta à toa.
- Corrigido: quando nenhuma opção do "escolha um" tem alvo, o ensaio do motor é interrompido (como nos feitiços do Gydion) e o ataque nem aparece. Refeita a partida, nos quatro turnos o motor oferece só andar, ficar ou limpar.
- Menor, de novo: com o Mystic Saplings (R7T1), o Wuk move a mesma árvore duas vezes.

**8ª, de Brogan (02/12, `a2ba34c5f9d7`)**, a primeira contra o bot híbrido; encerrada a pedido. Dos 12 pontos que você levantou, 2 eram erro de regra:
- Corrigido (`51cb4b1`): bots se aproximavam de lacaio pesado imune como se fosse alvo; agora ele só conta se uma morte abrir a imunidade (no máximo 1 lacaio o protegendo). Revisto em 05/12: essa exceção virou ímã (abaixo, em A regra de bolso hoje). O menu de magias do Gydion oferecia viagem rápida sem destino seguro, e o turno acabava sem nada.
- Rewind (`e43162c`): a correção da viagem rápida apertava também a conferência das respostas gravadas, e o rewind para a decisão 338 travava ("Cannot commit card in RESOLUTION phase"). Agora só a oferta muda.
- Explicado, sem erro: os descartes do Brogan vieram da Suppress da Swift (R3T2) e da Reload! (R4T3). O Tigerclaw guardou a Dodge, e o azul não tinha ouro para subir de nível na R2.
- Mad Dash e Bullrush terminando ao lado de pesado imune, ou do Tigerclaw imune a ataques pela prateada, seguiam a auditoria do projeto original; você confirmou a regra contrária depois (→ Decisões do Jonathan, 02/12).
- Para o aprendizado: dividir para conquistar, economia da carta vermelha, noção de perigo.

**9ª, de Brogan (02/12, `463973bfcabd`).** Você (Brogan), Wuk e Gydion contra Swift, Min e Tigerclaw, contra o bot híbrido. O vermelho ganhou na R4T1 por push até a base azul, com 8 vidas contra 7.
- Como foi decidido: na R1T3 o Tigerclaw parou colado no Brogan só com a Dodge (defesa 0) e morreu na R1T4. Com o ouro, o vermelho fechou a R1 com níveis 3, 3 e 2, contra 1, 2 e 1. Na R2 os lacaios azuis no meio caíram de 5 para 1, e a wave foi para a praia azul. Na R3, Swift e Min ficaram a rodada inteira no meio, presos pelo Wuk, e o Tigerclaw só chegou na R3T4; Brogan e Gydion mataram 3 lacaios na praia. Na contagem do fim da rodada (5 a 3), sobrou só o pesado azul, e o Gydion o matou na R4T1 com o Míssil Mágico. A wave, de novo, decidiu o jogo; o push continua para a rede aprender.
- Swift na R2T2, Reload! repetindo a vermelha sem alvo: o Snipe pede alvo a exatamente 4 casas e em linha reta, e Brogan e Wuk estavam a 4 casas fora da linha. A busca deu ~20% de chance de vitória às quatro cartas; a nota rápida dava 6 a toda habilidade e contava 4 alvos para o Snipe quando havia zero. Na R3T2, a Swift repetiu a Prepared Shot sem alvo e o turno acabou sem nada.
- Corrigido: o motor (`8340c08`) só oferece "Ataque" na Reload! se o ataque copiado tiver alvo (respostas gravadas continuam valendo, partidas antigas refazem iguais); a nota rápida (`5baaca5`) confere a mira de cada carta e dá à Reload! a nota do ataque que repete. Na R2T1 a nota agora vê só o lacaio que a Swift de fato acertou.
- Wuk na R3 com a Trample: dava para atravessar a Swift em linha reta na R3T1, T2 e T3 (ela descartaria 1 de 3 cartas). Forçando a Trample na R3T3, o bot escolheu andar normalmente nas 3 tentativas: para a nota, descarte quase não vale (as cartas voltam no fim da rodada), e com o jogo em ~95% para o vermelho as cartas ficaram todas iguais (0,90 a 0,96). Arremessar a Swift com a Mighty Throw a deixou 2 casas mais longe da praia azul.
- Outros: a Swift gastou a Reload! da R1T4 fazendo o Wuk descartar com a mão vazia. O Tigerclaw recusou renascer na R2T1 e perdeu o turno (sem causa achada). "Andar para a mesma casa": Tigerclaw R1T3, Wuk R1T3, Gydion R2T3, Swift R3T1.

**Partida de Ursafar (03/12, `ab482f6d7775`).** Na R4T1 o Tigerclaw jogou a Blink Strike sem alvo válido e "andou" para a mesma casa: a carta exige uma casa livre atrás do inimigo, e atrás do Wuk havia terreno. A nota rápida só conferia a mira do ataque, não a do primeiro passo da carta, onde a Blink Strike escolhe o alvo; por isso dava 19 a ela, contra 17 da Combat Reflexes, que tinha alvo. Agora confere também essa escolha: a Blink Strike vai a 5 e o bot ficaria com a Combat Reflexes. Daí você sugeriu a auditoria das cartas (→ Bot ao vivo).

**10ª, de Ursafar (03/12, `e0c5bcd33d9f`)**, mesmos heróis da anterior, a primeira com os bots lendo as cartas. O vermelho ganhou na R6T1 por vidas: azul 8 → 0, vermelho 8 → 2. Sua impressão: "uma diferença absurda na qualidade das jogadas", com os bots ainda sem estratégia. O Min foi o melhor bot, com 4 abates (Ursafar 2×, Gydion 2×). Nenhuma ação fantasma.
- O erro que se repetiu: 5 turnos parados com ação útil disponível. Três vezes "segurar" no lugar de habilidades de efeito sutil (Smoke Bomb do Min na R2T2, Prepare Spells do Gydion na R3T3, Claim Dominance do Wuk na R4T3) e duas vezes "andar" para a mesma casa (Tigerclaw na R4T2, com ataque disponível; Wuk na R4T4). Nos cinco, a regra de bolso preferia agir e a busca contrariou.
- Investigado (`why_hold_par.py`): os três turnos de "segurar" refeitos 8 vezes cada com a busca do servidor. Nas 24 repetições o bot usou a carta, e a nota de usar e a de segurar empataram (diferença média +0,03 a favor de segurar, dentro do ruído). A causa era a trava de 2 desvios, não a busca: a busca não enxerga valor nessas habilidades em 2 rodadas, e a trava deixava passar por sorte 2% a 5% das comparações sem diferença real (mais com várias alternativas, como o Wuk com 3). Duas repetições chegaram a 1,8 e 1,95 desvios. Com ~100 decisões por bot, dá os 3 a 5 turnos parados por partida. A hipótese de a média das sub-escolhas (onde pôr o token) puxar a habilidade para baixo não se confirmou: a Smoke Bomb empatou com segurar. A trava não contamina o treino. Resultado: trava de 3 desvios.

**Partidas com heróis novos, de Emmitt (05/12).** Você (Emmitt), Razzle e Takahide contra NebKher, Mrak e Trinkets.
- `b2b29f57f0ea` (encerrada no turno 1) e `8ea6a1597695` (até o round 6) mostraram os erros corrigidos neste dia: Mrak parado por poucas simulações, Razzle trocando de lugar na base (herói de várias peças sem conta de posição), Crowd Control sem efeito, NebKher sem rir, Trinkets parado no lugar de andar, três azuis colados no pesado imune, Tali presa na base (varredura) e o Trinkets sem matar o pesado com a Rapid Redeployment (modos de "escolha um" com nota 0). Revisão lance a lance: `runs/scripts/game_review.py <id>`.
- `fd88f5cd1711` (vitória sua no round 8, 1 vida a 0): você fez 6 das 10 mortes. Mrak matou a Razzle duas vezes (rounds 5 e 6, 2 vidas cada); a onda foi do meio para a praia azul no round 2, voltou no 6 e foi de novo no 7.
  - Bom da busca: a Razzle não renasceu nos turnos 2 e 3 do round 6, com o vermelho a 1 vida (renascer dava ao azul a morte que fechava o jogo); e no round 7 defendeu com a Crowd Control, que a regra de bolso daria como insuficiente (ela não soma o +2 por peça por perto), e sobreviveu.
  - Erro: o NebKher abriu o menu da Diabolical Laughter e não escolheu nada, 4 vezes (ri e pula).
  - No round 3, o NebKher passou a defesa com a Time to Reconsider na mão (defesa 7, exatamente o necessário) e morreu. Investigado: ele estava caçando no meio, e a luta na praia azul. Jogado para frente com a regra de bolso, o NebKher vivo passava o round usando habilidades no meio enquanto o vermelho limpava a praia azul (o azul terminava com 2,9 pontos de lacaio contra 7,3); morto, renascia ao lado da praia. Morrer valia uma "viagem de volta", e a busca pesou isso certo, mesmo sem a rede e com a nota ajustada de 01/12. Você achou boa jogada. Propus uma "regra da praia" (com a luta na própria praia, quem está longe volta); você preferiu deixar como estava, e ela foi revertida no mesmo dia.

**De Brynn, heróis novos (05/12, `4aa7a270ccab`), vitória sua no round 6 (5 vidas a 0).** Você, Cutter e Hanu contra Widget, Tali e Snorri. Você fez 3 dos 6 abates do vermelho.
- O Widget guardou a Dragon Bond 16 turnos; quando enfim chamou o Pyro (round 5), a Tali o limpou no turno seguinte com a ação de limpar fichas: a regra de bolso dava 0 a toda ficha, aliada ou não, e a busca escolheu no ruído. Ele terminou com 1 habilidade em 21 turnos.
- A Tali passou a defesa com a Ancestral Totem na mão e morreu: simulada, morrer e sobreviver ficam dentro do ruído; refeita, a busca defende.
- A Cutter gastou 2 cartas defendendo no round 3 e o descarte azul forçado pela Ice Blast da Tali levou a última; o Widget a matou com a mão vazia.
- Corrigido no mesmo dia (→ A regra de bolso hoje): ficha pelo dono, limpar só com ficha inimiga, pular quando toda opção é ruim, recuperar carta e ajudar aliado acima de pular, e morrer com defesa que salva exige o dobro de evidência na busca.

## Decisões do Jonathan

Tudo o que você decidiu ou combinou com você, por data.

| Data | Decisão |
|---|---|
| 28/11 | Treinar e medir sempre em LONG. |
| 28/11 | Sinal de aprendizado em duas etapas: primeiro tarefas extras; depois, talvez, pontos por etapa com peso pequeno, cada um só se ganhar na arena. |
| 28/11 | Treinar em 2v2 e 3v3 com heróis sorteados de um pool tirado do Guardzin; nada de 1v1 nem confronto fixo. |
| 28/11 | Bot ao vivo pensa 5 s por decisão (antes 2; máximo 15). |
| 28/11 | Roteiro: bot jogável em 3 interações (busca mais rápida e em vários núcleos, depois ajustes com o seu retorno), depois o aprendizado. O motor continua o mesmo, só mais rápido; o estado compacto fica para depois. |
| 28/11 | Placa de vídeo assim que o ganho for considerável: primeiro o treino, depois a rede dentro da busca. |
| 28/11 | No empate do mesmo time, decidem os empatados. |
| 28/11 | A regra de bolso fica só com regras de erro, sem estilo; a busca só contraria a regra de bolso com evidência. |
| 29/11 | Dicas fracas só no bot ao vivo; o treino fica sem elas. Viagem rápida em vez de andar vira dica fraca. |
| 29/11 | Depois da 4ª partida, fim dos ajustes à mão: o resto o bot aprende. |
| 30/11 | A documentação vive no git (`docs/ia/`); a página no claude.ai é opcional. |
| 30/11 | A lane não entra na nota; o push fica para a rede aprender. Herói e lacaio valem o mesmo na escolha de alvo, com desempate por sorteio. |
| 30/11 | Misa na R5T3: lance apertado, sem regra nova. |
| 30/11 | Um modelo só para todos os heróis; herói que ficar fraco ganha mais partidas de treino, não modelo próprio. |
| 30/11 | Pool de 18 heróis a partir da g3; Cordelia (playtest) fora. |
| 30/11 | De dia (8h30–19h30), 13 dos 16 núcleos do PC para o bot, 3 livres. |
| 30/11 | A branch é publicada no nosso fork, com o `main` do fork igualado ao upstream. A PR para o upstream fica para depois de a rede ganhar do bot de referência. |
| 01/12 | Tigerclaw envenenando o aliado: não interferir. |
| 01/12 | Começar pela geração mais barata: 8 simulações por lance em vez de 32. Reforçar a nota de quem ganha com tarefas extras; pontos por etapa só depois, e só na forma que não muda a melhor estratégia (*potential-based shaping*). Jogadas avaliadas à mão servem de régua, não de dado de treino; suas partidas inteiras valem mais como exemplo. |
| 01/12 | Tarefas extras ligadas por padrão no treino. |
| 01/12 | A nota ajustada pelos dados (com a wave) só entra se ganhar o confronto e você concordar. Empatou (30 de 60): ficou como está. |
| 02/12 | Quem avança até um inimigo para agir sobre ele só pode parar ao lado de um inimigo que essa ação alcance, e isso depende da imunidade. Vale para os avanços do Brogan (Mad Dash, Bullrush, Furious Charge: ataques), o empurrão depois do ataque do Garrus (Blunt Force, Send Flying) e os avanços do Cutter que fazem descartar (Brace for Impact, Ramming Speed, Crashland: habilidades). Lacaio pesado protegido e herói imune a toda ação inimiga nunca servem de destino. Herói imune só a ataques (Tigerclaw depois da Blend Into Shadows) não serve para Brogan e Garrus, mas serve para o Cutter. Vale para partidas criadas a partir daí (versão de regras 12, `0d262f7` e seguinte); as antigas mantêm a regra anterior, para replay e rewind. É o contrário do que a auditoria do projeto original decidiu (§1.4, "presença conta unidade imune"); você já conversou com o Pedro. |
| 02/12 | g5p com o professor `all-g3-aux`. |
| 03/12 | Parar a geração enquanto os bots não leem as cartas. |
| 03/12 | Não mexer no valor das habilidades (toda habilidade vale 6): estilo é para a busca e a rede aprenderem. |
| 03/12 | Trava dos bots ao vivo de 2 para 3 desvios. |
| 03/12 | g6 com o mesmo professor da g5p (`all-g3-aux`), para mudar uma coisa de cada vez. |
| 03/12, 22h50 | A g6 segue igual até o primeiro treino (~300 partidas); se o gabarito melhor ensinar as jogadas, otimizá-lo antes de escalar. |
| 04/12 | Parar a g6 (11h25) e gerar a g7 sem gabarito (11h27). |
| 04/12 | Parar a g7 (12h00) pelo achado da rede cega. |
| 04/12 | São 32 heróis no jogo, não 33. |
| 04/12 | Plano por degraus: começar pela geração mais simples e evoluir. |
| 04/12 | Toda mudança no fluxo de geração é medida antes e depois, para não piorar sem decidir. |
| 04/12 | As partidas antigas (g0 a g7, tabela cega) são apagadas quando o degrau 1 for aprovado (seu ok às 14h30). Ficam as redes já treinadas e o código do bot ao vivo. |
| 04/12 | O bot ao vivo segue com a `policy-exp-c` até uma rede nova vencê-la. |
| 04/12 | Relações entre unidades (caminho, linha de visão, ameaça): decidir depois do resultado do primeiro treino do degrau 1 ("antes do treino está cedo para dizer"), porque custam velocidade. |
| 04/12 | Trava de núcleos desligada no fim de semana (sexta 19h20): 100% para a geração até você avisar que voltou a trabalhar. |
| 05/12 | Os outros 14 heróis entram ainda no degrau 1, quando eu achar que vale (depois de o degrau 1 passar com os 18): antes, partidas de bot só com os heróis novos para achar travamentos; depois, conferência da imitação herói por herói. Você pode jogar algumas partidas só com heróis novos para testar. |
| 05/12 | Geração parada (PC e Mac) até corrigir os heróis novos. NebKher ri sem ser perguntado. |
| 05/12 | Lacaio pesado imune não atrai nem a uma morte de abrir (revê a exceção pedida em 02/12): os bots ficavam no pesado e não levavam a onda. |
| 05/12 | Regra das 6 casas fica (fora da zona de batalha pode ser bloqueio de viagem rápida, como a Silverarrow na praia do adversário); exceção: na própria base, com a luta longe (não na praia colada), sair ganha de habilidade. |
| 05/12 | Modos de "escolha um" (e feitiço a lançar) avaliados pelo que fazem, como empurrão: 1 em 4 sorteado, para a rede ainda ver o valor de preparar. |
| 05/12 | Sem "regra da praia": fora da própria base, continua a regra das 6 casas mesmo com a luta na própria praia (morrer para voltar e defender foi boa jogada). |
| 09/12 | **Tudo pausado até o motor em Rust ficar pronto**: no Python cada medida custa horas. Geração d2b encerrada em 2.384 partidas; a d2b-m2 só vira juíza quando uma régua conseguir mostrar a diferença. |
| 08/12 | **Tudo medido pela mesma régua**: arena com 9 simulações fixas nos mesmos 30 pares; a h3-b medida primeiro (27 de 60). Mudar a régua, só remedindo a referência nela. |
| 08/12 | **Treino justo**: primeiro medir onde a rede discordaria da regra de bolso (E1, E1b), você confere os casos mais fortes no visualizador, e só então a geração deixa a rede trocar o lance (com portão antes de gerar em escala). |
| 08/12 | Rede nova só vai para a arena se julgar quem ganha melhor que a h3-b nas partidas separadas; senão espera mais partidas (~3.000). |
| 07/12 | **O degrau 2 passa a ser jogado pelo hybrid** (a busca do bot de referência com a rede julgando onde a simulação para), mais lento (~1.000 partidas por dia) e mais forte; a busca guiada pela rede, corrigida, ficou abaixo da regra de bolso (52 de 120). **Portão antes de gerar em escala:** o novo gerador joga contra a regra de bolso pura e precisa de pelo menos 30 de 60; o portão roda no Mac enquanto o PC já gera. Próximo treino com ~1.000 partidas, o ideal é ~3.000. |
| 06/12 | **Onde parar (perto ou longe do inimigo) fica para o aprendizado**, não para a regra de bolso: varia de herói para herói e é das partes mais difíceis do jogo. A proposta de contar o perigo do turno seguinte em todos os heróis foi descartada; a busca com a rede (degrau 2) aprende isso pelos resultados. |
| 05/12 | **Toda escolha do jogo é estratégia**, até o draft: nenhuma escolha que um jogador faria fica fora do bot nem do aprendizado. Pode-se medir se ela pesa no que estamos fazendo, mas não ignorá-la. Fora hoje, a tratar: o upgrade (a busca não ramifica, a rede não aprende, a geração sorteia). Já ponderadas: a risada do NebKher fica automática (quem escolhe a habilidade ri; o sim/não é só sabor); o draft não entra no treino (não interfere nele; as partidas podem ajudar você no pick e ban). |

## Para quando tivermos um modelo sólido

Ideias combinadas com você em 04/12, para depois que uma rede passar nos degraus e ganhar do bot de referência na arena. Nada disso existe ainda; são funções novas no servidor e no site.

### Jogar contra o modelo

A rede pode jogar de dois jeitos:

- **Só por intuição:** olha a mesa e escolhe a jogada que acha melhor, sem simular. Responde na hora, mas é mais fraca.
- **Dentro da busca:** sugere quais jogadas examinar e avalia quem está ganhando no fim de cada simulação. Mais forte, leva os segundos de pensar. É o que o bot híbrido do servidor 8018 já faz, por enquanto só com a parte de "quem ganha".

Trocar o bot do servidor só vale quando a rede nova ganhar do bot atual na arena. A rede do degrau 1 imita a regra de bolso e jogaria como ela.

### Níveis de dificuldade

| Botão | Mais fácil | Mais difícil |
|---|---|---|
| Tempo para pensar | 1 simulação por lance (só intuição) | dezenas de simulações |
| "Temperatura" | sorteia entre as jogadas boas: às vezes a 2ª ou a 3ª melhor | sempre a melhor |
| Qual rede | uma geração mais antiga e mais fraca | a mais recente |

A temperatura costuma dar um bot fácil que erra como gente: escolhe uma jogada razoável, não uma absurda. O difícil é **calibrar** os níveis, isto é, saber que o "nível 3" equivale a um jogador médio do grupo. Ideia: tratar cada nível de bot como um jogador no ranking do Guardzin e ver onde ele fica depois de algumas partidas contra o grupo.

### Chance de vitória durante uma partida real

A parte de "quem ganha" da rede diz, a cada momento, a chance de cada time (na primeira rede do degrau 1: acerta quem ganha em 78% das posições). Usos:

- **Barra de chance no jogo**, atualizada a cada turno. É a mais barata, porque só usa a parte de "quem ganha", que já funciona bem.
- **Análise de replay:** apontar os lances que mais mudaram a chance, por exemplo "a partida virou no R3T2".

Cuidados:

- A rede respeita a informação escondida: calcula pelo olhar de um jogador, com a mão dele e sem a dos adversários. Para quem assiste, fazer a conta pelo olhar de cada time, ou só com o que é público.
- Ela aprende com partidas de bot. Antes de confiar nela em partidas de gente, conferir nas partidas reais do grupo, que o servidor já grava como replay.
- No começo do jogo quase tudo está em aberto, e é natural a chance ficar perto de 50%; ela acerta mais perto do fim.

## Como o bot funciona

### Três camadas

Toda IA de jogo de tabuleiro desse tipo tem as mesmas três partes. A diferença entre os bots é qual delas está ligada.

| Camada | O que é | Estado |
|---|---|---|
| Motor de regras: o jogo em código | Diz o que é legal e o que acontece depois de cada jogada. É o nosso backend. | pronto |
| Busca: o "pensar" | Antes de jogar, simula várias continuações e vê qual deu melhor. É o ISMCTS. | pronto, joga no servidor |
| Rede neural: a "intuição" | Olha o tabuleiro e chuta quais jogadas são boas e quem está ganhando. | a nota de quem ganha já ajuda (bot híbrido empatou com o bot de referência); as jogadas estavam cegas e serão retreinadas com a tabela v3 |

### Os bots que já jogam

Na criação da partida, cada herói pode virar bot com `"kind": "random"`, `"heuristic"` ou `"ismcts"`. O bot joga sozinho no servidor.

- **random:** sorteia entre as jogadas legais. Serve só de piso: qualquer bot que perca dele está quebrado.
- **heuristic:** a regra de bolso. Olha só a decisão atual, sem pensar adiante (→ Bot ao vivo, a regra de bolso hoje).
- **ismcts:** a busca. Antes de cada decisão simula continuações; o padrão pede 200, dentro de um limite de tempo, mas cada simulação joga duas rodadas inteiras com a regra de bolso, então o tempo acaba bem antes das 200 (76 no 3v3 com 5 s e 14 núcleos). Com a nota de material no fim, é o **bot de referência**; com a rede no fim, o **bot híbrido**.

### Como o ISMCTS escolhe uma jogada

MCTS é a busca que o AlphaGo usava. O "IS" (*information set*) é a adaptação para cartas escondidas: o bot não vê a mão do adversário, então a cada simulação sorteia uma mão possível, coerente com o que já foi revelado. No GoA2, as cartas que restam na mão de cada um são públicas por eliminação; o que o bot sorteia é qual delas cada um vai jogar. Assim ele joga sem trapacear e aprende a se proteger contra várias mãos diferentes.

*[Diagrama: Uma iteração do ISMCTS: sorteia as mãos ocultas, desce na árvore, expande uma jogada nova, avalia a posição e devolve o resultado. Repete até 200 vezes e joga a mais visitada.]*

*Uma iteração da busca. O passo 4 é a nota no fim da simulação: no bot de referência, a nota de material depois de 2 rodadas; no bot híbrido, a rede já ocupa esse encaixe.*

O passo 2 tem um equilíbrio embutido: a busca visita mais as jogadas que vêm dando resultado, mas reserva visitas para as pouco testadas, para não se prender cedo numa ideia. No fim, a jogada mais visitada é a escolhida. A ideia original era a rede aprender a imitar as proporções de visita, mas com poucas simulações elas saem planas (→ Gabarito de jogadas).

### Onde entra o aprendizado

Os vídeos de "IA aprendendo a jogar" quase sempre mostram aprendizado por reforço puro: o agente tenta, ganha ou perde pontos e ajusta. Funciona, mas pede milhões de tentativas. O fork usa a receita do AlphaZero, que mistura busca com rede:

| O que você viu nos vídeos | Como aparece aqui |
|---|---|
| Recompensa | Só no fim: vitória ou derrota do time. Não há pontinho por matar lacaio. |
| Imitação, direcionamento | **Bootstrap.** Antes de jogar sozinha, a rede copia as escolhas da regra de bolso em milhares de partidas. É o degrau 1 do plano. |
| Reforço, tentativa e erro | **Self-play.** A busca, já usando a rede, joga contra si mesma. Cada partida gera exemplos novos. |
| "A IA ficou melhor" | **Arena.** O modelo novo enfrenta o campeão em pares de partidas com os lados trocados. Só assume se vencer. |

A rede tem duas saídas, uma para cada encaixe da busca:

- **Jogadas** (*policy*, "quais jogadas olhar primeiro"): aprende com o que a busca escolheu ou com o gabarito. Como a busca enxerga mais longe que a rede, ela é uma professora melhor que a própria rede, e cada ciclo puxa a rede para cima.
- **Quem ganha** (*value*, "qual a chance de vitória daqui"): aprende com quem ganhou a partida. Substitui a nota de material no passo 4.

*[Diagrama: Ciclo de treino: a campeã gera partidas por self-play, os exemplos vão para o buffer, a rede é treinada, enfrenta a campeã na arena e só vira campeã se vencer; senão é descartada e a campeã continua.]*

*O ciclo completo. A primeira volta é diferente: no lugar da campeã, a regra de bolso gera as partidas (bootstrap). Cada peça do ciclo existe como comando, mas o laço que gira a roda sozinho ainda não.*

**Melhorar o sinal, por etapas.** Uma jogada no turno 2 leva o mesmo crédito que uma no turno 30. O motor já registra o que dá para medir durante a partida: moedas ganhas na rodada, heróis derrotados de cada lado, lacaios derrotados de cada lado, onda empurrada e cartas que o oponente descartou.

- **Etapa 1, tarefas extras** (feita em 01/12, → Treinos e resultados): a rede aprende a prever esses números. O objetivo continua sendo vencer; a tarefa extra só ensina a rede a ler o tabuleiro.
- **Etapa 2, pontos intermediários** (não feita): alguns números passam a valer pontos, com peso pequeno, e cada peso só fica se a versão com ele ganhar na arena. O risco é o bot correr atrás do número em vez da vitória: farmar lacaio por moeda, ou jogar recuado demais se morrer custar caro. A recompensa conta por time, não por herói, para ninguém jogar sozinho. Só na forma que não muda a melhor estratégia (*potential-based shaping*).

## O que o ludoroo já testou

Antes de recomeçar do zero, ele treinou seis gerações no pipeline antigo. O que ficou registrado em `docs/LEARNED_MODEL_LINEAGE.md`:

| Geração | O que mudou | Resultado |  |
|---|---|---|---|
| Gen 2 | Rede escolhe as jogadas, regra de bolso avalia | Última campeã de arena | campeã |
| Gen 3 | Novo formato de observação | Só ponto de partida, nunca foi à arena |  |
| Gen 4 | Primeira filha treinada no formato novo | Perdeu de 0 a 16 para a Gen 2 | reprovada |
| Gen 5 | Avaliação ao fim de cada turno completo, 64 partidas | Escolha de jogadas piorou antes da arena | reprovada |
| Gen 6 | 256 partidas, foco em aprender o value | O value aprendeu algo (Brier 0,209 contra 0,25 de um chute neutro), mais nítido depois da rodada 6. A escolha de jogadas não melhorou e perdeu para a Gen 2. | reprovada |

Dois números mostram o custo: oito partidas com 32 simulações por decisão levaram ~83 minutos, e partidas entre dois bots iguais chegaram a 84 rodadas e estouraram o limite de uma hora, sem vencedor.

Depois disso ele jogou fora o pipeline e reescreveu tudo ("Gen1") com contratos rígidos: sem vazamento de informação oculta, seeds de teste nunca usadas no treino, partidas incompletas descartadas. Essas regras valem a pena. Faltavam o comando de linha e o laço automático, e nenhuma partida Gen1 tinha sido gerada. O treino dele também se mostrou lento demais para uma noite (→ Geração de partidas, formato de gravação). Em 29/11 geramos as primeiras partidas Gen1, já no formato compacto. A tradução que ele deixou estava cega para as cartas (→ O que a rede enxerga).

Os pesos das gerações antigas ficaram na máquina dele, e o código que lia esse formato foi removido. Recomeçamos do bootstrap.

## Onde o código está

- Remote `ludoroo` no nosso `goa2-backend`, só leitura. Worktree `goa2-backend.wt/ludoroo-ai`, branch `ludoroo-ai`, com o `main` dele e o upstream trazido para a branch (28/11).
- A branch fica publicada no nosso fork (`jonathangoncalves/goa2-backend`, branch `ludoroo-ai`) desde 30/11, com o `main` do fork igualado ao upstream (PedroVIOliv). Em 30/11 ela tinha todo o upstream e mais 93 commits (do ludoroo e nossos). Trazer para o upstream é uma PR grande, para depois de a rede ganhar do bot de referência.
- Bots: `src/automata/agents/`. Busca: `src/automata/search/ismcts/`; folha híbrida em `automata.search.learned`. Rede: `src/automata/models/shared_encoder/gen1_model.py`.
- Tradução: `src/automata/models/shared_encoder/schema/feature_schema.py`; listas da v3 em `vocabulary_v3.py`, na mesma pasta; teste de cobertura em `tests/automata/test_encoding_coverage.py`.
- Treino: `src/automata/training/native_*.py`; formato compacto em `native_npz.py`; gabarito em `automata/training/move_value_teacher.py`.
- Comandos: `python -m automata.scripts.gen1_selfplay_npz` (gerar partidas), `train_gen1_npz` (treinar na placa), `gen1_arena --mode full|value|hybrid|fitted|cards` (confrontos). Partidas e modelos em `runs/gen1/` (fora do git).
- Scripts em `runs/scripts/` (fora do git): `engine_parity.py` (conferência do motor), `merge_grad_check.py`, `night_arena.sh`, `night_fitted.sh`, `night_g6.sh`, `day_cap.sh`, `long_fit_check.sh`, `big_net_check.sh`, `why_hold_par.py`, `pull_mac_games.sh`.
- Replays: `gen1_arena` grava cada partida em `data/replays/<id>.jsonl`, no formato do servidor, e o resultado guarda o `replay` de cada uma. O servidor de teste sobe com `GOA2_REPLAY_API=1` para o visualizador abrir esses arquivos (`/replay/<id>`).
- Acompanhamento ao vivo: `runs/scripts/status_page.py`, na porta 8030 deste PC (rede de casa). Só lê `runs/gen1`, recarrega a cada minuto e mostra partidas por geração e por hora, o que está rodando, carga, redes treinadas, confrontos, gráficos de evolução (partidas, acerto da rede, confrontos) e alertas.
- Esta documentação: `docs/ia/bot-goa2-por-dentro.md`.
