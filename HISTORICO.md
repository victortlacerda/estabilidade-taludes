# HISTÓRICO

## 22/12/2026: cotas editáveis no croqui e vista 3D (ramo claude/talude-cotas-3d)

- `interface/cotas.js` e `interface/vista3d.js` copiados do solo grampeado (ramo claude/grampos-3d-terrenos);
  na vista 3D, opção nova `linhas` para desenhar o NA na tampa da frente.
- Cotas em verde no croqui, editáveis (mudam o campo do formulário): H, inclinação, altura máxima entre bermas
  e largura da berma (modo programa sem otimizador; nos outros modos a inclinação e a berma do 1.º valor das
  listas aparecem só para leitura), sobrecarga q e início/fim da faixa, profundidades do NA atrás da crista e
  no pé, contorno (frente, trás e fundo em múltiplos de H). L aparece só para leitura.
- Cartão "Vista 3D do talude": o corte extrudado com camadas, faces, bermas e NA; arraste para girar.

## 20/12/2026: modo e memória na seção Calcular

- Os cartões do modo de cálculo e o campo "Memória de cálculo" saíram do início (Identificação e seção 2) e
  ficam na seção Calcular, logo acima do botão (grupo `calcular` em `entrada.py`, fora do formulário).
- A barra de abas deixou de ser fixa (cobria parte do texto ao rolar).

## 18/12/2026: três modos de cálculo explícitos

Pedido: "não ter o otimizador não significa que não deve ser levado ao programa"; três opções: só triagem,
programa sem otimizador e programa com otimizador.

- `modo` com três valores (`TRIAGEM`, `UNICA`, `OTIM`); os valores antigos ("otimizador ...", "geometria única
  ...") são convertidos ao abrir projetos salvos. Só triagem força `so_triagem` no fluxo e no servidor.
- As listas de geometria aparecem na só triagem e no otimizador; Pareto, geometrias por rodada, rodadas e
  arredondamento só no otimizador.
- Tela: três cartões de modo acima das abas (o campo da seção 2 fica oculto), um botão só que segue o modo
  ("Calcular (só triagem)", "Rodar no Slide (geometria única)", "Rodar no Slide com otimizador").
- Exemplo novo `exemplo_talude_so_triagem.json`; testados os três modos (geometria única pela tela, no Slide
  real).

## 18/12/2026: modo geometria única, aba do otimizador e memória simplificada

Pedido: opção de memória simplificada (entradas, resultados, cálculos, gráficos e prints principais) e opção
com ou sem otimizador, com o otimizador numa aba separada para a entrada ficar mais simples.

- Campo `modo` (seção 2): "otimizador" ou "geometria única". Na geometria única entram `n_unico`, `hb_unico` e
  `b_unico` (a largura some sem bermas); `grade()` devolve só essa geometria; o fluxo roda uma rodada, sem
  correção e sem ranking (escolha `geometria_unica`); a memória completa troca a triagem por um parágrafo.
- Interface: abas **Modelo** e **Otimizador**. A seção 6 (listas, Pareto, geometrias por rodada, rodadas e
  arredondamento de n) foi para a aba Otimizador; no modo geometria única a aba só mostra um aviso. O croqui
  ganhou mais largura.
- Campo `memoria_tipo` (seção 1): completa, simplificada ou as duas. `memoria.gerar_simplificada`: resumo,
  entradas em tabelas, resultados, gráficos gerais e, por geometria escolhida, os cálculos principais
  (β, bermas e L, Bishop com o círculo e as somas, FS do programa, deslocamentos, composição do custo), a
  seção, as forças nas fatias, o FS por método e os prints de resultado.
- Campos do otimizador, do modo e da memória fora do hash das entradas: mudar a lista de geometrias não
  descarta mais os casos já calculados.
- Testado no Slide real: geometria única n1,5 hb6 b3 (FS 1,653, GLE não circular; manual 1,670) e o exemplo
  com as duas memórias.

## 18/12/2026: primeira versão (adaptação do app da cortina atirantada)

Pedido: adaptar o app da cortina atirantada para estabilidade de taludes sem nenhuma contenção e criar um
projeto exemplo para comparar com outros projetos.

- Base: `cortina-atirantada` (servidor HTML, terminal, documento ABNT, gerador de `.slim` e leitor do `.s01`
  do Slide, API do PLAXIS com várias grafias por comando). Pacote renomeado para `talude/`.
- Entradas novas (`talude/entrada.py`): H, origem (corte ou natural), sobrecarga, NA por duas profundidades,
  listas de n, altura máxima entre bermas e largura da berma, FS mínimo pela NBR 11682 (Tabela 3) ou
  informado, parâmetros do cálculo manual e preços (escavação, proteção, canaletas, terreno).
- `talude/geometria.py`: perfil com bermas, terreno, NA limitado ao terreno, camadas, regiões (shapely),
  quantidades e custo.
- `talude/lem.py`: Bishop simplificado vetorizado com grelha de centros, raios, círculo pelo pé,
  refinamento, m_α ≤ 0,2, profundidade mínima e avisos (borda da grelha, fundo do modelo).
- Conferência com o Slide real (`aslidew.exe` 6.0), mesmas geometrias: Bishop do app 1 a 3 % abaixo do Bishop
  do Slide (o refinamento acha círculos um pouco piores que a grelha do Slide).
- Slide: o γ saturado é o token `uwbwt:` logo depois de `uw:` na linha do material do `.sli` (achado no
  `aslidew.exe` e conferido mudando γsat e vendo o FS mudar; `uwbwt: 1 uwb: x` corrompia a leitura).
- Slide: o modelo ganhou duas buscas (circular e não circular com Optimize), Minimum Depth, grelha da regra
  do app; governa o menor entre Spencer e GLE. Uma geometria leva cerca de 45 s (a busca não circular otimizada
  é a mais lenta).
- PLAXIS: corte em etapas (K0 procedure + uma fase por trecho + Safety) e natural (Gravity loading); leitura
  dos nós da face, da crista e do pé. [não testado no PLAXIS real]: testado com o simulador.
- Gráficos pedidos pelo Victor, adaptados ao talude: FS × n, FS × altura entre bermas, FS × largura da berma
  (triagem e programa), custo × FS com Pareto, forças nas fatias, poropressão e tensão efetiva na base, FS por
  método, deslocamento da face, recalque da crista e curva ΣMsf (PLAXIS).
- Exemplo: `exemplos/exemplo_talude.json` (corte de 12 m, 25 geometrias), rodado no Slide real.
- PLAXIS real, exemplo completo com otimizador (25/12/2026): 24 casos em 5003 s. Para caber no disco, cada fase
  guarda 5 passos e a Safety 40 (`PASSOS_GUARDADOS_FASE` e `PASSOS_GUARDADOS_SAFETY` em `talude/plaxis/modelo.py`), e o
  motor apaga o `debug.*` do `.p2dxdat` depois de cada caso: 77 MB por caso em vez de 435 MB. Um caso
  (n1p75_hb4_b2) falhou na 1.ª escavação (LogInfo 110), ainda a investigar.

- 25/12/2026: sondagem SPT importada de planilha .xlsx, com botão para baixar a planilha padrão (planilha_ensaios.py, o mesmo arquivo dos apps de CPT). Teste: testes/teste_planilha_ensaios.py.
