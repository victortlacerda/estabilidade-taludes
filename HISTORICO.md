# HISTÓRICO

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
