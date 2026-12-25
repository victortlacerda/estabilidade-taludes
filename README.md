# estabilidade-taludes

**GEO5 2024:** também há o programa do GEO5 (`PROGRAMA_GEO5.bat`). Como ele se conecta ao GEO5 (sem API: GEO5 XML + automação da janela em Python) está em [GEO5.md](GEO5.md).

Dois programas para estudar a **estabilidade de um talude sem contenção** (só geometria: inclinação da face,
bermas e drenagem superficial), um para o **Slide (6.0)** e outro para o **PLAXIS 2D**. É o app da
[cortina atirantada](https://github.com/victortlacerda/cortina-atirantada) adaptado: você preenche os dados
numa página HTML (ou no terminal), o programa calcula à mão (Bishop simplificado com busca do círculo crítico)
todas as geometrias das listas, escolhe as melhores pela fronteira de Pareto custo × FS, monta o modelo no
programa, roda, lê os resultados, corrige as reprovadas e entrega:

- **FS de toda geometria** (manual e do programa; no PLAXIS também deslocamento da face e recalque da crista);
- ranking: mais econômica, equilibrada e mais conservadora;
- **memória de cálculo** passo a passo em HTML, PDF e Word (padrão ABNT, texto em preto e branco, figuras
  coloridas), com croquis, gráficos, tabela das fatias e prints do Slide.

Histórico em [HISTORICO.md](HISTORICO.md), próximos passos em [ROADMAP.md](ROADMAP.md).

## Como usar

1. Uma vez: `windows\INSTALAR_DEPENDENCIAS.bat`.
2. Dois cliques em **`PROGRAMA_SLIDE.bat`** ou **`PROGRAMA_PLAXIS.bat`**. Abre o navegador em
   `http://127.0.0.1:8776` (Slide) ou `:8775` (PLAXIS); portas diferentes das do app da cortina, para os dois
   poderem ficar abertos juntos.
3. Na seção **Calcular** (embaixo, acima do botão), escolha o **modo de cálculo** nos três cartões e a
   **memória de cálculo** a gerar:
   - **1. Só triagem**: cálculo manual (Bishop simplificado) de todas as combinações da aba **Geometrias**,
     sem abrir o programa.
   - **2. Programa sem otimizador**: você monta uma geometria (inclinação da face, altura entre bermas e
     largura da berma, na seção 2) e o Slide/PLAXIS calcula só ela. Sem correção e sem ranking.
   - **3. Programa com otimizador**: triagem de todas as combinações, as melhores vão ao Slide/PLAXIS, as
     reprovadas voltam corrigidas e sai o ranking (aba **Geometrias e otimizador**).
   Preencha de cima para baixo, ou digite direto nas cotas verdes do croqui (H, inclinação, bermas,
   sobrecarga, NA e contorno). Abaixo do croqui, a vista 3D do talude (arraste para girar). À direita, a seção do talude em escala acompanha o que você digita (1.º valor
   de cada lista) e o painel "Calculado pelo programa" mostra cada valor adotado com a conta.
4. Um botão só, **Calcular**, que segue o modo escolhido.
   - Slide: o motor é o `aslidew.exe` da pasta do Slide (padrão `C:\Users\User\Desktop\Slide`); os prints de
     tela abrem o `Slide.exe` e o `SlideInterpret.exe` dessa mesma pasta.
   - PLAXIS: a senha do servidor de scripts vai no campo da página, na variável `PLAXIS_PASSWORD` ou em
     `windows\senha_plaxis.txt` (nunca no projeto nem no GitHub).
5. **Memória de cálculo** (seção Calcular): **completa** (todo o passo a passo), **simplificada** (entradas,
   resultados, cálculos principais de cada geometria escolhida, gráficos e prints principais, para
   apresentar) ou **as duas** (a simplificada vai para `memoria_simplificada\`).
6. Resultados em `resultados\<projeto>_<programa>\`: `triagem.csv`, `analisadas.json`, `resumo.json`,
   `figuras\`, `casos\<caso>\` (modelos `.slim`/`.p2dx`) e `memoria\memoria_de_calculo.{html,pdf,docx}`.
   Pode interromper: ao rodar de novo, o que já foi calculado é lido do disco.

Linha de comando: `python programa_slide.py --projeto exemplos\exemplo_talude.json [--so-triagem]`.

## Entradas

| Seção | Conteúdo |
|---|---|
| 1. Identificação | nome, obra, responsável, empresa, cidade, observações |
| 2. Talude e sobrecarga | H; origem (corte escavado em etapas ou natural); sobrecarga q na crista e sua faixa |
| 3. Camadas | nome, espessura, γ, γsat, c', φ' (PLAXIS também tipo, E, ν, N_SPT) |
| 4. Sondagem | N_SPT por metro (só PLAXIS, para o E), digitado ou importado da planilha padrão .xlsx, que se baixa na própria seção |
| 5. Água | com/sem NA; profundidade do NA atrás da crista e abaixo do pé; γw |
| 6. Geometrias a estudar | listas de n (face 1V:nH), altura máxima entre bermas (0 = sem bermas) e largura da berma |
| 7. Critérios | FS mínimo pela NBR 11682 (Tabela 3: níveis de segurança contra vidas e contra danos materiais, majoração opcional de 10 %) ou informado; deslocamento máximo (PLAXIS); rodadas |
| 8. Cálculo manual | fatias, grelha de centros (regra do app ou personalizada), raios, profundidade mínima |
| 9. Preços | escavação (só corte), proteção superficial, canaletas, terreno ocupado |
| 10. PLAXIS / Slide | caminhos, porta, malha, modelos de solo, Hardening Soil, prints |
| 11. Contorno | frente, trás e fundo do modelo em múltiplos de H |

Campos que não se aplicam somem (ex.: faixa da sobrecarga com q = 0, cotas do NA sem NA, grelha
personalizada, parâmetros do HS). Nada é adotado sem aparecer no painel e na memória.

## Como calcula

- **Geometria**: pé em (0; −H), crista em (L; 0); m = ⌈H/h_máx⌉ trechos de h = H/m, m − 1 bermas de largura b;
  L = n·H + (m − 1)·b.
- **Cálculo manual**: Bishop simplificado, γ natural acima do NA e γsat abaixo, u = γw·(y_NA − y_base),
  sobrecarga no peso da fatia, círculos com m_α ≤ 0,2 descartados (Whitman e Bailey, 1967); grelha 20 × 20 +
  refinamento. Conferido no Slide real: 1 a 3 % abaixo do Bishop do Slide.
- **Slide**: `.slim` gerado a partir de um modelo vazio, 9 métodos, buscas circular (Grid Search) e não
  circular (Path Search + Optimize), Minimum Depth, Unit Weight e Saturated Unit Weight, Water Table,
  Distributed Load. Governa o menor FS entre Spencer e GLE/Morgenstern-Price. Cada valor gravado é lido de
  volta (`modelo_info.json`).
- **PLAXIS 2D**: corte = K0 procedure no terreno horizontal + uma fase de escavação por trecho + Safety;
  natural = Gravity loading + sobrecarga + Safety. FS = ΣMsf; deslocamentos da face, recalque da crista e curva
  ΣMsf × deslocamento lidos do Output. **[não testado no PLAXIS real]**: testado só com o simulador
  (`testes\teste_plaxis_falso.py`).
- **Custo** por metro de talude: escavação além do pé (corte), proteção superficial (comprimento do perfil),
  canaletas (bermas + crista + pé) e ocupação de terreno (L).
- **Correção das reprovadas**: face mais suave n' = n·FS_min/FS (arredondado no passo de n) e, com bermas,
  bermas mais largas até L' = L·FS_min/FS.

## Gráficos na memória

FS × n, FS × altura entre bermas e FS × largura da berma (triagem e programa); custo × FS com a fronteira de
Pareto; seção em escala com o círculo do Bishop e a superfície do programa; forças nas fatias (peso, força
instabilizante, resistência), poropressão e tensão normal efetiva na base; FS por método e por busca (Slide);
deslocamento da face, recalque da crista por fase e curva ΣMsf (PLAXIS).

## Exemplo

`exemplos\exemplo_talude.json`: talude de corte de 12 m (colúvio sobre solo residual), NA a 5 m da crista,
q = 20 kPa, 25 geometrias (n de 1,0 a 2,0; sem bermas, 2 ou 3 trechos; bermas de 2 ou 3 m). A memória gerada
no Slide real fica em `exemplos\memoria_exemplo_slide\` (completa e simplificada) e os modelos calculados em
`exemplos\modelos\`.

`exemplos\exemplo_talude_so_triagem.json`: o mesmo talude no modo só triagem.

`exemplos\exemplo_talude_geometria_unica.json`: o mesmo talude no modo programa sem otimizador (1V:1,5H, bermas de
3 m a cada 6 m). Memória em `exemplos\memoria_exemplo_geometria_unica\`.

## Estrutura

| Pasta/arquivo | Conteúdo |
|---|---|
| `programa_slide.py`, `programa_plaxis.py` | entrada dos dois programas |
| `talude/entrada.py` | campos, ajudas, padrões, FS mínimo da NBR 11682 e derivados |
| `talude/geometria.py`, `lem.py` | perfil, regiões, NA, custo; Bishop simplificado com busca |
| `talude/alternativas.py`, `fluxo.py` | triagem, Pareto, rodadas, correção e ranking |
| `talude/slide/` | geração do `.slim`, cálculo pelo `aslidew.exe` e leitura do `.s01` |
| `talude/plaxis/` | modelo, cálculo e extração no PLAXIS 2D (plxscripting) |
| `talude/memoria.py`, `documento.py`, `croquis.py`, `figuras_programa.py` | memória, gráficos e prints |
| `talude/servidor.py`, `interface/` | servidor local e página HTML |
| `testes/` | Slide e PLAXIS falsos para testar o fluxo |

## Limitações

- Seção plana, camadas horizontais, NA freático sem fluxo (sem chuva, sem sismo).
- O cálculo manual só usa círculos; superfícies não circulares ficam para o programa.
- A Tabela 3 da NBR 11682:2009 foi transcrita de memória e precisa ser conferida na norma.
- PLAXIS não testado no programa real (falta a senha do servidor de scripts nesta máquina).
