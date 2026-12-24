"""Entradas do projeto de estabilidade de talude sem contenção: lista única de campos (rótulo, unidade, padrão,
explicação) usada pela interface HTML, pelo modo terminal e pela memória. Também calcula os valores ADOTADOS pelo
programa (os que o usuário não digita), sempre com a fórmula, para aparecerem na tela e na memória.

Convenções: unidades kN, m, kPa; x horizontal com o PÉ do talude em x = 0, a plataforma de baixo em x < 0 (cota
y = −H) e o terreno de cima (crista) em y = 0, à direita; profundidades z positivas para baixo a partir da cota da
crista (z = −y). A massa escorrega da direita para a esquerda (right to left no Slide).

Um projeto é um dicionário {chave: valor} com as chaves de CAMPOS, mais duas tabelas:
    "camadas":  [{nome, tipo, espessura, gamma, gamma_sat, c, phi, E, nu, NSPT}, ...] de cima para baixo
    "sondagem": [{prof, N}, ...]  (opcional, só no PLAXIS: N_SPT para estimar E)
"""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

GRUPOS = [
    ("projeto", "1. Identificação", "Nome do projeto e do responsável. Vão para a capa da memória de cálculo."),
    ("geometria", "2. Talude e sobrecarga",
     "Altura total do talude (do pé à crista), origem do talude e sobrecarga na crista. O terreno "
     "é horizontal atrás da crista e na plataforma do pé. No modo programa sem otimizador você informa aqui a "
     "inclinação e as bermas; nos outros dois elas são as listas da aba Geometrias e otimizador (seção 6)."),
    ("solo", "3. Camadas de solo",
     "Uma linha por camada, de cima para baixo, a partir da cota da crista, com os parâmetros efetivos. As camadas "
     "são horizontais; a última vai até o fundo do modelo."),
    ("sondagem", "4. Sondagem (N_SPT)",
     "Opcional. Perfil de N_SPT da sondagem (golpes dos 30 cm finais), profundidade a partir da cota da crista. Se "
     "ficar vazio, vale o N_SPT de cada camada. Usado só para estimar o módulo E (Teixeira e Godoy, 1996)."),
    ("agua", "5. Nível d'água", "Linha freática (Water Table no Slide; Water level no PLAXIS) e peso da água."),
    ("variar", "6. Geometrias a estudar (triagem) e otimizador",
     "Nos modos só triagem e programa com otimizador. Cada combinação destas listas vira uma geometria de talude, calculada à mão (Bishop "
     "simplificado) em segundos. As melhores (custo × fator de segurança) vão para o programa; as reprovadas voltam "
     "corrigidas nas rodadas seguintes. Escreva os valores separados por vírgula."),
    ("criterios", "7. Critérios de aceitação", "O que uma geometria precisa atender no programa de cálculo."),
    ("manual", "8. Cálculo manual (triagem)", "Busca da superfície circular do cálculo manual (Bishop simplificado)."),
    ("precos", "9. Preços unitários (R$)", "Usados só para comparar alternativas. Troque pelos do seu orçamento."),
    ("plaxis", "10. PLAXIS 2D", "Conexão com o PLAXIS 2D Input (servidor de scripts) e opções do modelo de elementos finitos."),
    ("slide", "10. Slide", "Motor de cálculo do Slide (aslidew.exe) e opções do equilíbrio limite."),
    ("contorno", "11. Contorno do modelo", "Até onde vai o modelo à frente do pé, atrás da crista e abaixo do pé."),
]

TIPOS_SOLO = {   # Teixeira e Godoy (1996): E = α · K · N_SPT ; K em MPa
    "areia com pedregulho": (3, 1.10), "areia": (3, 0.90), "areia siltosa": (3, 0.70), "areia argilosa": (3, 0.55),
    "silte arenoso": (5, 0.45), "silte": (5, 0.35), "silte argiloso": (5, 0.25),
    "argila arenosa": (7, 0.30), "argila siltosa": (7, 0.20), "argila": (7, 0.20),
    "solo residual (silte arenoso)": (5, 0.45), "rocha alterada / saprolito": (3, 0.90),
}
MODELOS_SOLO = {"MC": ["MC"], "HS": ["HS"], "MC e HS": ["MC", "HS"]}
MALHAS = {"very coarse (0,1)": 0.1, "coarse (0,067)": 0.067, "medium (0,05)": 0.05, "fine (0,035)": 0.035,
          "very fine (0,025)": 0.025}
NIVEIS = ["alto", "médio", "baixo"]
# NBR 11682:2009, Tabela 3: fator de segurança mínimo para deslizamentos.
# Linha = nível de segurança contra danos a vidas humanas; coluna = contra danos materiais e ambientais.
FS_NBR11682 = {"alto": {"alto": 1.5, "médio": 1.5, "baixo": 1.4},
               "médio": {"alto": 1.5, "médio": 1.4, "baixo": 1.3},
               "baixo": {"alto": 1.4, "médio": 1.3, "baixo": 1.2}}
TRIAGEM = "só triagem (cálculo manual, sem o programa)"
UNICA = "programa sem otimizador (geometria única)"
OTIM = "programa com otimizador"
MODOS_ANTIGOS = {"otimizador (estuda várias geometrias)": OTIM, "geometria única (eu monto o modelo)": UNICA}
MEM_COMPLETA, MEM_SIMPLES, MEM_AS_DUAS = "completa", "simplificada", "as duas"
CORTE = "corte (escavado em etapas)"
NATURAL = "natural ou existente (sem escavação)"


def C(k, g, rot, un, padrao, ajuda, tipo="num", prog="ambos", opcoes=None, minimo=None, maximo=None, livre=False,
      se=None, rotulos=None, se_pos=None):
    """tipo 'lista' com opcoes: caixas de marcar na interface; livre=True aceita também valores digitados.
    se={campo: [valores]}: o campo só aparece (e só vai para a memória) quando o outro campo tem um desses valores."""
    return {"k": k, "g": g, "rot": rot, "un": un, "padrao": padrao, "ajuda": ajuda, "tipo": tipo, "prog": prog,
            "opcoes": opcoes, "min": minimo, "max": maximo, "livre": livre, "se": se, "rotulos": rotulos,
            "se_pos": se_pos}


def visivel(c, p, _prof=0):
    """Visível quando cada campo de que depende tem um dos valores pedidos E também está visível (em cadeia)."""
    for k, vs in (c.get("se") or {}).items():
        if p.get(k) not in vs:
            return False
        dono = _POR_CHAVE.get(k)
        if dono and _prof < 5 and not visivel(dono, p, _prof + 1):
            return False
    return True


_COM_NA = {"na_modo": ["com NA"]}
_HS = {"modelos_solo": ["HS", "MC e HS"]}
_NBR = {"fs_modo": ["NBR 11682 (Tabela 3)"]}
_GRELHA = {"grelha_modo": ["personalizada"]}

CAMPOS = [
    # 1. identificação
    C("nome", "projeto", "Nome do projeto", "", "Talude", "Aparece no título da memória e no nome da pasta de resultados.", "txt"),
    C("obra", "projeto", "Obra / local", "", "", "Opcional.", "txt"),
    C("responsavel", "projeto", "Responsável técnico", "", "", "Opcional. Vai para a capa da memória.", "txt"),
    C("empresa", "projeto", "Empresa / escritório", "", "", "Opcional. Topo da capa da memória (padrão ABNT).", "txt"),
    C("cidade", "projeto", "Cidade", "", "", "Opcional. Rodapé da capa, com o mês e o ano.", "txt"),
    C("obs", "projeto", "Observações", "", "", "Opcional. Texto livre copiado na memória.", "txt"),
    C("memoria_tipo", "calcular", "Memória de cálculo", "", MEM_COMPLETA,
      "completa: todo o passo a passo (entradas, valores adotados, método, triagem, todas as geometrias, fatias, "
      "prints e custos). simplificada: só as entradas, os resultados, os cálculos principais (geometria, "
      "FS de Bishop com as somas, FS do programa, custo), os gráficos e os prints principais (poucas páginas, para "
      "apresentar). as duas: gera as duas, em pastas separadas.", "opcao",
      opcoes=[MEM_COMPLETA, MEM_SIMPLES, MEM_AS_DUAS]),
    # 2. talude
    C("modo", "calcular", "Modo de cálculo", "", OTIM,
      "só triagem: calcula à mão (Bishop simplificado) todas as combinações da aba Geometrias e otimizador e gera "
      "a memória, sem abrir o programa. programa sem otimizador: você monta uma geometria (inclinação e bermas "
      "logo abaixo), o programa (Slide ou PLAXIS) calcula só ela, sem correção nem ranking, e mostra o resultado. "
      "programa com otimizador: triagem de todas as combinações, as melhores vão ao programa, as reprovadas voltam "
      "corrigidas e sai o ranking (mais econômica, equilibrada, mais conservadora).", "opcao",
      opcoes=[TRIAGEM, UNICA, OTIM]),
    C("n_unico", "geometria", "Inclinação dos taludes entre bermas, 1V : nH", "nH", 1.5,
      "Só no modo programa sem otimizador. Ex.: 1,5 = 1 na vertical para 1,5 na horizontal (33,7°).", minimo=0.1,
      se={"modo": [UNICA]}),
    C("hb_unico", "geometria", "Altura máxima entre bermas (0 = sem bermas)", "m", 0.0,
      "Só no modo programa sem otimizador. O talude é dividido em m = ⌈H / altura máxima⌉ trechos iguais, com uma berma "
      "entre trechos. 0 = um trecho só, sem bermas.", minimo=0.0, se={"modo": [UNICA]}),
    C("b_unico", "geometria", "Largura da berma", "m", 2.0,
      "Só com bermas (altura máxima entre bermas > 0).", minimo=0.1, se={"modo": [UNICA]}, se_pos="hb_unico"),
    C("H", "geometria", "Altura total do talude H (geometria do External Boundary no Slide) (geometria dos Soil polygons no PLAXIS)", "m", 10.0,
      "Desnível entre a plataforma do pé e o terreno atrás da crista.", minimo=1.0, maximo=60.0),
    C("origem", "geometria", "Origem do talude (Initial phase no PLAXIS)", "", CORTE,
      "corte: o terreno era horizontal na cota da crista e é escavado em etapas, uma por trecho entre bermas, de "
      "cima para baixo (no PLAXIS: K0 procedure na fase inicial e escavação em Staged construction). natural ou "
      "existente: o talude já existe, sem escavação (no PLAXIS: Gravity loading na fase inicial, que é o "
      "indicado para terreno inclinado). No Slide (equilíbrio limite) as duas dão o mesmo modelo, só a geometria "
      "final; no custo, a escavação só entra no corte.", "opcao", opcoes=[CORTE, NATURAL]),
    C("q", "geometria", "Sobrecarga na crista q (Distributed Load no Slide) (Line load no PLAXIS)", "kPa", 20.0,
      "Carga vertical distribuída no terreno de cima (tráfego, edificação leve). Use 0 se não houver.", minimo=0),
    C("q_x1", "geometria", "Início da sobrecarga (distância da crista)", "m", 1.0,
      "Distância horizontal da borda da crista até o início da sobrecarga.", minimo=0, se={"q": None}),
    C("q_x2", "geometria", "Fim da sobrecarga (distância da crista)", "m", 11.0,
      "Distância horizontal da borda da crista até o fim da sobrecarga. Se passar do contorno do modelo, é cortada "
      "no contorno.", minimo=0, se={"q": None}),
    # 5. água
    C("na_modo", "agua", "Nível d'água (Water Table no Slide) (Water level no PLAXIS)", "", "com NA",
      "sem NA: solo todo acima do NA (poropressão nula). com NA: linha freática pelos dois pontos abaixo.", "opcao",
      opcoes=["com NA", "sem NA"]),
    C("zw_crista", "agua", "Profundidade do NA atrás da crista", "m", 6.0,
      "Profundidade do NA abaixo do terreno de cima, longe do talude. O NA é horizontal atrás da crista, desce em "
      "linha reta da crista até o pé e fica horizontal na plataforma; onde a reta passaria acima do terreno, o NA "
      "fica no terreno (surgência na face).", minimo=0, se=_COM_NA),
    C("zw_pe", "agua", "Profundidade do NA abaixo da plataforma do pé", "m", 1.0,
      "Profundidade do NA abaixo da plataforma (0 = NA na superfície da plataforma).", minimo=0, se=_COM_NA),
    C("gamma_w", "agua", "Peso específico da água γw (Unit Weight of Water no Slide) (WaterWeight no PLAXIS)", "kN/m³", 9.81,
      "O mesmo valor vai para o Slide, para o PLAXIS e para o cálculo manual. 9,81 é o padrão do Slide; o PLAXIS "
      "usa 10 por padrão.", minimo=9.0, maximo=10.5),
    # 6. geometrias
    C("v_n", "variar", "Inclinação dos taludes entre bermas, 1V : nH (n = horizontal por vertical)", "nH", "1.0, 1.5, 2.0",
      "Inclinação de cada trecho inclinado (face). Ex.: 1,5 = 1 na vertical para 1,5 na horizontal (33,7°).",
      "lista", opcoes=["0.75", "1.0", "1.25", "1.5", "1.75", "2.0", "2.5", "3.0"], livre=True),
    C("v_hb", "variar", "Altura máxima entre bermas (0 = sem bermas)", "m", "0, 5",
      "O talude é dividido em m trechos iguais de altura h = H / m ≤ altura máxima, com m = ⌈H / altura máxima⌉ e "
      "uma berma entre trechos (m − 1 bermas). 0 = um trecho só, sem bermas.", "lista",
      opcoes=["0", "4", "5", "6", "8", "10"], livre=True),
    C("v_b", "variar", "Largura da berma", "m", "2.0",
      "Largura horizontal de cada berma (a berma é horizontal no modelo). Só entra nas geometrias com bermas.",
      "lista", opcoes=["1.5", "2.0", "3.0", "4.0"], livre=True),
    # 7. critérios
    C("fs_modo", "criterios", "Fator de segurança mínimo: como definir", "", "NBR 11682 (Tabela 3)",
      "NBR 11682 (Tabela 3): o programa lê o FS mínimo da tabela da norma pelos dois níveis de segurança abaixo "
      "(o valor e a célula aparecem em 'Calculado pelo programa'). informado: você digita o FS mínimo.", "opcao",
      opcoes=["NBR 11682 (Tabela 3)", "informado"]),
    C("nivel_vidas", "criterios", "Nível de segurança contra danos a vidas humanas (NBR 11682, Tabela 1)", "", "médio",
      "alto: áreas com intensa movimentação e permanência de pessoas (edificações, vias de tráfego intenso). médio: "
      "movimentação e permanência restrita de pessoas. baixo: movimentação e permanência eventual de pessoas.",
      "opcao", opcoes=NIVEIS, se=_NBR),
    C("nivel_materiais", "criterios", "Nível de segurança contra danos materiais e ambientais (NBR 11682, Tabela 2)", "", "médio",
      "alto: danos a propriedades de alto valor histórico, social ou patrimonial, serviços essenciais, risco de "
      "danos ambientais graves. médio: danos moderados. baixo: danos reduzidos.", "opcao", opcoes=NIVEIS, se=_NBR),
    C("fs_majorar", "criterios", "Majorar o FS da tabela em 10 % (grande variabilidade dos ensaios)", "", "não",
      "NBR 11682: com grande variabilidade dos parâmetros geotécnicos, os fatores da Tabela 3 são majorados em 10 %.",
      "opcao", opcoes=["não", "sim"], se=_NBR),
    C("FS_informado", "criterios", "FS mínimo informado (Factor of Safety no Slide) (ΣMsf no PLAXIS)", "", 1.5,
      "Só com 'informado'.", minimo=1.0, maximo=3.0, se={"fs_modo": ["informado"]}),
    C("u_max_mm", "criterios", "Deslocamento máximo da face e da crista (|u| no PLAXIS)", "mm", 0.0,
      "Maior deslocamento total dos pontos da face e da crista na última fase antes da Safety. 0 = não verificar "
      "(o valor aparece na memória só como informação).", minimo=0, prog="plaxis"),
    C("pareto_max", "variar", "Máximo de geometrias na rodada 1 (pontos de Pareto)", "", 12,
      "Na rodada 1 vão para o programa todos os pontos da fronteira de Pareto custo × FS da triagem (mais a mais "
      "barata que passa e a de maior FS), até este limite.", "int", minimo=1),
    C("n_software", "variar", "Geometrias por rodada no programa", "", 6,
      "Quantas geometrias vão para o PLAXIS/Slide em cada rodada de correção.", "int", minimo=1),
    C("rodadas", "variar", "Rodadas", "", 2,
      "Rodada 1: a seleção da triagem. Rodada 2 em diante: cada reprovada volta corrigida. Com r = FS_mín / FS (o "
      "que falta no FS), a nova inclinação é n · r (pelo talude infinito, FS ∝ 1 / tan β = n), arredondada para "
      "cima no passo abaixo; nas geometrias com bermas, outra versão mantém a face e alarga as bermas até a mesma "
      "projeção horizontal L · r. Com 1, só a seleção inicial.", "int", minimo=1, maximo=5),
    C("passo_n", "variar", "Arredondamento da inclinação corrigida (n)", "nH", 0.25,
      "A inclinação corrigida n · r é arredondada para cima neste passo.", minimo=0.05),
    # 8. manual
    C("fatias", "manual", "Número de fatias (Slices no Slide)", "", 25,
      "Fatias de cada superfície, no cálculo manual e no Slide (Slices no Project Settings).", "int", minimo=10, maximo=200),
    C("grelha_modo", "manual", "Grelha de centros da busca circular (Grid no Slide)", "", "regra do app",
      "regra do app: x de (pé − 1,5·H) a (crista + 0,5·H), y da crista até crista + 2,0·H, 20 × 20 intervalos "
      "(a mesma do módulo slide2-automacao). personalizada: os campos abaixo. A grelha vale para o cálculo manual e "
      "para o Slide.", "opcao", opcoes=["regra do app", "personalizada"]),
    C("grelha_x1_H", "manual", "Grelha: x inicial (múltiplo de H a partir do pé; negativo = à frente)", "× H", -1.5, "", se=_GRELHA),
    C("grelha_x2_H", "manual", "Grelha: x final (múltiplo de H além da crista)", "× H", 0.5, "", se=_GRELHA),
    C("grelha_y1_H", "manual", "Grelha: y inicial (múltiplo de H acima da crista)", "× H", 0.0, "", se=_GRELHA),
    C("grelha_y2_H", "manual", "Grelha: y final (múltiplo de H acima da crista)", "× H", 2.0, "", se=_GRELHA),
    C("grelha_n", "manual", "Grelha: número de intervalos em cada direção (Grid Interval no Slide)", "", 20, "",
      "int", minimo=2, maximo=60, se=_GRELHA),
    C("raios", "manual", "Raios por centro (Radius Increment no Slide)", "", 10,
      "Em cada centro da grelha, o cálculo manual testa este número de raios, de forma que o fundo do círculo vá "
      "da profundidade mínima abaixo do pé até o fundo do modelo, mais o círculo que passa pelo pé. No Slide é o "
      "Radius Increment da Grid Search.", "int", minimo=3, maximo=60),
    C("prof_min", "manual", "Profundidade mínima da superfície (Minimum Depth no Slide)", "m", 1.0,
      "Superfícies cuja maior profundidade vertical abaixo do terreno é menor que isto são descartadas (rupturas "
      "superficiais na face, tratadas por proteção superficial e drenagem).", minimo=0.0),
    # 9. preços
    C("pr_escavacao_m3", "precos", "Escavação (corte, carga e transporte)", "R$/m³", 35.0,
      "Volume escavado além do pé, por metro de talude. Só no talude de corte.", se={"origem": [CORTE]}),
    C("pr_protecao_m2", "precos", "Proteção superficial da face e das bermas (grama, hidrossemeadura)", "R$/m²", 25.0,
      "Área = comprimento do perfil do pé à crista (faces inclinadas e bermas) × 1 m."),
    C("pr_canaleta_m", "precos", "Canaleta de drenagem superficial", "R$/m", 120.0,
      "Uma canaleta em cada berma, uma na crista e uma no pé, por metro de talude."),
    C("pr_terreno_m2", "precos", "Ocupação de terreno (faixa do talude)", "R$/m²", 0.0,
      "Valor da área ocupada pela projeção horizontal do talude (do pé à crista). Use 0 se não interessar."),
    # 10. PLAXIS
    C("plaxis_porta", "plaxis", "Porta do servidor do PLAXIS Input", "", 10000, "Porta definida ao abrir o PLAXIS.", "int", prog="plaxis"),
    C("plaxis_exe", "plaxis", "Executável do PLAXIS 2D Input", "", r"C:\Program Files\Bentley\Plaxis2D\Plaxis2DXInput.exe",
      "Usado pelo botão que abre o PLAXIS com o servidor de scripts.", "txt", prog="plaxis"),
    C("plaxis_python", "plaxis", "Pasta site-packages do Python do PLAXIS", "",
      r"C:\ProgramData\Seequent\PLAXIS Python Distribution V3\python\Lib\site-packages",
      "Onde está o pacote plxscripting. O programa acrescenta esta pasta ao Python.", "txt", prog="plaxis"),
    C("modelos_solo", "plaxis", "Modelos constitutivos (Material model do solo no PLAXIS)", "", "MC",
      "MC (Mohr-Coulomb), HS (Hardening Soil) ou os dois (cada geometria roda nos dois; HS dobra o tempo).",
      "opcao", prog="plaxis", opcoes=list(MODELOS_SOLO),
      rotulos={"MC": "MC (Mohr-Coulomb)", "HS": "HS (Hardening Soil)", "MC e HS": "MC e HS (roda os dois)"}),
    C("malha", "plaxis", "Malha (Element distribution do Mesh no PLAXIS)", "", "fine (0,035)",
      "Distribuição dos elementos do PLAXIS. Mais fina = mais precisa e mais lenta.", "opcao", prog="plaxis",
      opcoes=list(MALHAS)),
    C("hs_fator_Eoed", "plaxis", "HS: Eoed,ref / E50,ref (Hardening Soil no PLAXIS)", "", 1.0, "Hardening Soil: E50,ref = E da camada.", prog="plaxis", se=_HS),
    C("hs_fator_Eur", "plaxis", "HS: Eur,ref / E50,ref (Hardening Soil no PLAXIS)", "", 3.0, "", prog="plaxis", se=_HS),
    C("hs_m", "plaxis", "HS: expoente m (power no Hardening Soil do PLAXIS)", "", 0.5, "", prog="plaxis", se=_HS),
    C("hs_pref", "plaxis", "HS: p_ref (pref no Hardening Soil do PLAXIS)", "kPa", 100.0, "", prog="plaxis", se=_HS),
    C("hs_nu_ur", "plaxis", "HS: ν_ur (nu_ur no Hardening Soil do PLAXIS)", "", 0.2, "", prog="plaxis", se=_HS),
    # 10. Slide
    C("slide_aslide", "slide", "Motor do Slide (aslidew.exe)", "", r"C:\Users\User\Desktop\Slide\aslidew.exe",
      "Executável que calcula o .slim pela linha de comando (não precisa abrir o Slide).", "txt", prog="slide"),
    C("slide_exe", "slide", "Slide.exe que o programa deve usar", "", r"C:\Users\User\Desktop\Slide\Slide.exe",
      "O Slide é SEMPRE aberto por este executável (e o SlideInterpret da mesma pasta), para os prints da memória e "
      "para abrir modelos. As DLLs que faltarem nessa pasta são procuradas na instalação do Slide 6.0 em Program Files.",
      "txt", prog="slide"),
    C("slide_timeout", "slide", "Tempo máximo por cálculo (Compute do aslidew)", "s", 600, "", "int", prog="slide"),
    C("slide_capturar_tela", "slide", "Print da tela do Slide e do SlideInterpret na memória", "", "sim",
      "Para as geometrias escolhidas, o programa abre o Slide e o SlideInterpret com o modelo calculado, copia a "
      "janela e fecha. A janela aparece na tela por uns 15 s por busca: não mexa no mouse nesse tempo. 'não': a "
      "memória fica só com os desenhos feitos pelo programa a partir dos arquivos do Slide.",
      "opcao", prog="slide", opcoes=["sim", "não"]),
    # 11. contorno
    C("k_frente", "contorno", "Contorno à frente do pé (múltiplo de H) (External Boundary no Slide) (Model contour no PLAXIS)", "× H", 2.0,
      "O modelo vai de x = −k · H (à frente do pé) até a crista mais o comprimento abaixo.", minimo=0.5, maximo=10),
    C("k_tras", "contorno", "Contorno atrás da crista (múltiplo de H)", "× H", 2.0,
      "O modelo vai até k · H atrás da borda da crista.", minimo=0.5, maximo=10),
    C("k_fundo", "contorno", "Fundo do modelo abaixo do pé (múltiplo de H)", "× H", 1.0,
      "O fundo do modelo fica k · H abaixo da plataforma do pé. Se a superfície crítica encostar no fundo, o "
      "programa avisa para aprofundar.", minimo=0.2, maximo=10),
]
_OTIM = {"modo": [OTIM]}
_LISTAS = {"modo": [TRIAGEM, OTIM]}
_SO_OTIM = ("pareto_max", "n_software", "rodadas", "passo_n")
for _c in CAMPOS:
    if _c["se"] == {"q": None}:     # sobrecarga: início e fim só com q > 0
        _c["se"] = None
        _c["se_pos"] = "q"
    if _c["g"] == "variar" and not _c["se"]:     # aba Geometrias e otimizador
        _c["se"] = _OTIM if _c["k"] in _SO_OTIM else _LISTAS
_POR_CHAVE = {c["k"]: c for c in CAMPOS}
POR_CHAVE = _POR_CHAVE

CAMADA_COLUNAS = [
    ("nome", "Nome", "", "txt", "ambos"), ("tipo", "Tipo (para E pelo N)", "", "opcao", "plaxis"),
    ("espessura", "Espessura", "m", "num", "ambos"),
    ("gamma", "γ natural (Unit Weight no Slide) (γunsat no PLAXIS)", "kN/m³", "num", "ambos"),
    ("gamma_sat", "γ saturado (Saturated Unit Weight no Slide) (γsat no PLAXIS)", "kN/m³", "num", "ambos"),
    ("c", "c' (Cohesion no Slide) (c'ref no PLAXIS)", "kPa", "num", "ambos"),
    ("phi", "φ' (Phi no Slide) (φ' no PLAXIS)", "°", "num", "ambos"),
    ("E", "E (E' ou E50,ref no PLAXIS) (vazio = estimado pelo N_SPT)", "MPa", "num", "plaxis"),
    ("nu", "ν (ν' no PLAXIS)", "", "num", "plaxis"),
    ("NSPT", "N_SPT médio", "golpes", "num", "plaxis"),
]

CAMADAS_PADRAO = [
    {"nome": "Silte argiloso (colúvio)", "tipo": "silte argiloso", "espessura": 3.0, "gamma": 17.0, "gamma_sat": 18.0,
     "c": 8.0, "phi": 26.0, "E": None, "nu": 0.32, "NSPT": 7},
    {"nome": "Silte arenoso (solo residual)", "tipo": "solo residual (silte arenoso)", "espessura": 9.0, "gamma": 18.0,
     "gamma_sat": 19.0, "c": 15.0, "phi": 30.0, "E": None, "nu": 0.30, "NSPT": 18},
    {"nome": "Solo residual jovem", "tipo": "solo residual (silte arenoso)", "espessura": 30.0, "gamma": 19.0,
     "gamma_sat": 20.0, "c": 25.0, "phi": 33.0, "E": None, "nu": 0.30, "NSPT": 35},
]

CHAVES_VARIAR = ["n", "hb", "b"]


def colunas_camada(programa):
    return [c for c in CAMADA_COLUNAS if c[4] in ("ambos", programa) or programa == "ambos"]


def visivel_campo(c, p):
    if c.get("se_pos"):
        try:
            if float(str(p.get(c["se_pos"]) or 0).replace(",", ".")) <= 0:
                return False
        except ValueError:
            return True
    return visivel(c, p)


# ----------------------------------------------------------------------------- projeto
def padrao(programa="ambos"):
    p = {c["k"]: c["padrao"] for c in CAMPOS if c["prog"] in ("ambos", programa) or programa == "ambos"}
    p["camadas"] = copy.deepcopy(CAMADAS_PADRAO)
    p["sondagem"] = []
    p["programa"] = programa
    return p


def so_programa(texto, programa):
    """Tira do texto o que é só do outro programa: o programa do PLAXIS não fala do Slide e vice-versa."""
    import re
    if programa == "geo5":                      # nomes reais do GEO5 no lugar dos do PLAXIS e do Slide
        from .geo5.nomes import traduzir
        return traduzir(texto)
    if not texto or programa not in ("plaxis", "slide"):
        return texto
    atual, outro = ("PLAXIS", "Slide") if programa == "plaxis" else ("Slide", "PLAXIS")
    t = re.sub(r"PLAXIS ?/ ?Slide|PLAXIS ou (o )?Slide|PLAXIS e (o )?Slide|Slide e (o )?PLAXIS", atual, texto)
    t = re.sub(r"\s*\([^()]*\b" + outro + r"\b[^()]*\)", "", t)
    frases = re.split(r"(?<=[.;])\s+", t)
    t = " ".join(f for f in frases if not re.search(r"\b" + outro + r"\b", f))
    return t.strip()


def esquema(programa):
    """O que a interface precisa para montar o formulário."""
    grupos = [g for g in GRUPOS if g[0] not in ("plaxis", "slide") or g[0] == programa]
    if programa == "slide":
        grupos = [g for g in grupos if g[0] != "sondagem"]
    campos = []
    for c in CAMPOS:
        if c["prog"] in ("ambos", programa):
            campos.append(dict(c, rot=so_programa(c["rot"], programa), ajuda=so_programa(c["ajuda"], programa)))
    return {"programa": programa,
            "grupos": [{"id": g, "titulo": t, "texto": so_programa(x, programa),
                        "aba": "otimizador" if g == "variar" else "modelo"} for g, t, x in grupos],
            "modos": {"triagem": TRIAGEM, "unica": UNICA, "otimizador": OTIM},
            "campos": campos,
            "camada_colunas": [{"k": k, "rot": so_programa(r, programa), "un": u, "tipo": t}
                               for k, r, u, t, _ in colunas_camada(programa)],
            "tipos_solo": list(TIPOS_SOLO), "padrao": padrao(programa)}


def _num(v):
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(",", ".").strip())


def lista(v):
    """'1, 2, 3' ou '1,5; 2' -> [1.0, 2.0]."""
    if isinstance(v, (list, tuple)):
        itens = list(v)
    else:
        txt = str(v)
        itens = [x.strip() for x in txt.split(";")] if ";" in txt else txt.replace(",", " ").split()
    saida = []
    for x in itens:
        x = str(x).strip().strip(",")
        if not x:
            continue
        try:
            saida.append(float(x.replace(",", ".")))
        except ValueError:
            saida.append(x.lower())
    return saida


def normalizar(p):
    """Completa com os padrões, converte números e confere o que é obrigatório. Devolve (projeto, erros)."""
    prog = p.get("programa", "ambos")
    base = padrao(prog)
    base.update({k: v for k, v in p.items() if v is not None})
    base["modo"] = MODOS_ANTIGOS.get(base.get("modo"), base.get("modo"))
    if not isinstance(base.get("malha"), str) or base["malha"] not in MALHAS:
        x = _num(base.get("malha")) or 0.035
        base["malha"] = min(MALHAS, key=lambda k: abs(MALHAS[k] - x))
    erros = []
    for c in CAMPOS:
        if c["k"] not in base:
            continue
        v = base[c["k"]]
        try:
            if c["tipo"] in ("num", "int"):
                x = _num(v)
                if x is None:
                    if visivel_campo(c, base) and c["prog"] in ("ambos", base.get("programa")):
                        erros.append(f"{c['rot']}: campo vazio (informe um valor)")
                    x = float(c["padrao"])
                if c["tipo"] == "int":
                    x = int(round(x))
                if visivel_campo(c, base):
                    if c["min"] is not None and x < c["min"]:
                        erros.append(f"{c['rot']}: mínimo {c['min']}")
                    if c["max"] is not None and x > c["max"]:
                        erros.append(f"{c['rot']}: máximo {c['max']}")
                base[c["k"]] = x
            elif c["tipo"] == "lista":
                base[c["k"]] = lista(v)
                if not visivel_campo(c, base):
                    continue
                if not base[c["k"]]:
                    erros.append(f"{c['rot']}: lista vazia")
                elif any(not isinstance(x, float) for x in base[c["k"]]):
                    erros.append(f"{c['rot']}: só números")
            else:
                base[c["k"]] = "" if v is None else str(v)
                if c["tipo"] == "opcao" and c["opcoes"] and base[c["k"]] not in c["opcoes"]:
                    erros.append(f"{c['rot']}: escolha uma das opções ({base[c['k']]!r} não existe)")
        except (TypeError, ValueError):
            erros.append(f"{c['rot']}: valor inválido ({v!r})")
    if not erros and base.get("modo") in (OTIM, TRIAGEM):
        if any(n <= 0 for n in base["v_n"]):
            erros.append("inclinação n: use valores maiores que 0")
        if any(h < 0 for h in base["v_hb"]):
            erros.append("altura entre bermas: use 0 (sem bermas) ou valores positivos")
        if any(b <= 0 for b in base["v_b"]):
            erros.append("largura da berma: use valores maiores que 0")
    if not erros:
        if base["q"] > 0 and base["q_x2"] <= base["q_x1"]:
            erros.append("o fim da sobrecarga deve ficar depois do início")
    cams = []
    usa_def = prog == "plaxis"
    rot_k = {"gamma": "γ natural", "gamma_sat": "γ saturado (se for igual ao natural, repita o valor)", "c": "c'",
             "phi": "φ'", "nu": "ν (Poisson)"}
    for i, cm in enumerate(base.get("camadas") or [], 1):
        d = dict(cm)
        for k in ("espessura", "gamma", "gamma_sat", "c", "phi", "E", "nu", "NSPT"):
            try:
                d[k] = _num(d.get(k))
            except ValueError:
                erros.append(f"camada {i}: {k} inválido")
                d[k] = None
        d["nome"] = d.get("nome") or f"Camada {i}"
        for k in ["gamma", "gamma_sat", "c", "phi"] + (["nu"] if usa_def else []):
            if d.get(k) is None:
                erros.append(f"camada {i} ({d['nome']}): falta {rot_k.get(k, k)}")
        if d.get("espessura") is None or d["espessura"] <= 0:
            erros.append(f"camada {i}: espessura deve ser > 0")
        if d.get("phi") is not None and not 0 <= d["phi"] < 60:
            erros.append(f"camada {i} ({d['nome']}): φ' fora de 0 a 60°")
        if usa_def and not d.get("E") and d.get("tipo") not in TIPOS_SOLO:
            erros.append(f"camada {i} ({d['nome']}): escolha o tipo de solo (entra no E por Teixeira e Godoy) ou informe E")
        cams.append(d)
    if not cams:
        erros.append("informe pelo menos uma camada de solo")
    base["camadas"] = cams
    son = []
    for s in base.get("sondagem") or []:
        try:
            z, n = _num(s.get("prof")), _num(s.get("N"))
        except (ValueError, AttributeError):
            continue
        if z is not None and n is not None:
            son.append({"prof": z, "N": n})
    base["sondagem"] = sorted(son, key=lambda s: s["prof"])
    if usa_def:      # E vazio: precisa de N_SPT da camada ou da sondagem (nenhum valor é suposto)
        z = 0.0
        for i, d in enumerate(cams, 1):
            z_topo, z = z, z + (d.get("espessura") or 0.0)
            if d.get("E") or d.get("NSPT"):
                continue
            if N_sondagem(z_topo, z, son) is None:
                erros.append(f"camada {i} ({d['nome']}): sem E e sem N_SPT" + (" (e a sondagem não tem ponto dentro "
                             "dela)" if son else "") + ". Informe o E (MPa) ou o N_SPT, ou preencha a sondagem (seção 4)")
    return base, erros


def ler(caminho):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def gravar(p, caminho):
    q = {k: v for k, v in p.items() if not k.startswith("_") and k not in ("plaxis_senha",)}
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    Path(caminho).write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return caminho


# ----------------------------------------------------------------------------- valores adotados / calculados
def br(x, n=2):
    if x is None:
        return "—"
    if isinstance(x, str):
        return x
    return f"{x:,.{n}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def N_sondagem(z_topo, z_base, sondagem):
    ns = [s["N"] for s in sondagem or [] if z_topo - 1e-9 <= s["prof"] <= z_base + 1e-9]
    return sum(ns) / len(ns) if ns else None


def E_camada(cm, N_son=None):
    """E (kPa) da camada e a explicação: informado ou Teixeira e Godoy (E = α · K · N)."""
    if cm.get("E"):
        return cm["E"] * 1000.0, f"informado pelo usuário: E = {br(cm['E'], 1)} MPa"
    a, K = TIPOS_SOLO[cm["tipo"]]
    if cm.get("NSPT"):
        N, orig = cm["NSPT"], "N_SPT da camada"
    elif N_son is not None:
        N, orig = N_son, "N_SPT médio da sondagem dentro da camada"
    else:
        raise ValueError(f"camada {cm.get('nome')}: sem E e sem N_SPT (nem na camada nem na sondagem)")
    E = a * K * N
    return E * 1000.0, (f"Teixeira e Godoy (1996), {cm['tipo']}: E = α · K · N = {a} · {br(K)} · {br(N, 0)} = "
                        f"{br(E, 1)} MPa ({orig})")


def FS_minimo(p):
    """FS mínimo e a explicação (NBR 11682:2009, Tabela 3, ou informado)."""
    if p.get("fs_modo") == "informado":
        return p["FS_informado"], "informado pelo usuário"
    v, m = p["nivel_vidas"], p["nivel_materiais"]
    fs = FS_NBR11682[v][m]
    txt = (f"NBR 11682:2009, Tabela 3: nível de segurança contra danos a vidas humanas '{v}' e contra danos "
           f"materiais e ambientais '{m}' → FS = {br(fs, 1)}")
    if p.get("fs_majorar") == "sim":
        txt += f"; majorado em 10 % (grande variabilidade dos ensaios): {br(fs, 2)} · 1,10 = {br(fs * 1.1, 2)}"
        fs = round(fs * 1.1, 4)
    return fs, txt


def derivados(p):
    """Valores calculados pelo programa a partir das entradas: [{k, rot, valor, un, conta}] e um dicionário."""
    out, d = [], {}

    def add(chave, rot, valor, un, conta):
        d[chave] = valor
        out.append({"k": chave, "rot": rot, "valor": valor, "un": un, "conta": conta})

    fs, txt = FS_minimo(p)
    add("FS_min", "Fator de segurança mínimo", fs, "", txt)
    H = p["H"]
    add("y_fundo", "Fundo do modelo (cota)", -(H + p["k_fundo"] * H), "m",
        f"y = −(H + k_fundo · H) = −({br(H)} + {br(p['k_fundo'])} · {br(H)}) = {br(-(H + p['k_fundo'] * H))} m")
    add("x_frente", "Contorno à frente do pé (x)", -p["k_frente"] * H, "m",
        f"x = −k_frente · H = −{br(p['k_frente'])} · {br(H)} = {br(-p['k_frente'] * H)} m")
    add("x_tras", "Contorno atrás da crista", p["k_tras"] * H, "m",
        f"L = k_tras · H = {br(p['k_tras'])} · {br(H)} = {br(p['k_tras'] * H)} m além da crista (a crista anda "
        "com a inclinação de cada geometria)")
    # geometria de cada combinação: quantos trechos
    for hb in sorted(set(grade(p)["hb"])):
        m = 1 if hb <= 0 else max(1, math.ceil(H / hb - 1e-9))
        add(f"m_{hb}", "Sem bermas (h_máx = 0): trechos" if hb <= 0 else f"Trechos com altura máxima {br(hb, 1)} m entre bermas", m, "",
            "sem bermas: 1 trecho" if hb <= 0 else
            f"m = ⌈H / h_máx⌉ = ⌈{br(H)} / {br(hb)}⌉ = {m}; h = H / m = {br(H / m, 2)} m; {m - 1} berma(s)")
    if p.get("na_modo") == "com NA":
        add("na_pe", "NA na plataforma do pé (cota)", -(H + p["zw_pe"]), "m",
            f"y = −(H + z_w,pé) = −({br(H)} + {br(p['zw_pe'])}) = {br(-(H + p['zw_pe']))} m")
        add("na_crista", "NA atrás da crista (cota)", -p["zw_crista"], "m",
            f"y = −z_w,crista = {br(-p['zw_crista'])} m; entre o pé e a crista, reta (limitada ao terreno)")
    if p.get("programa") == "plaxis":
        z = 0.0
        cam = []
        for i, cm in enumerate(p["camadas"]):
            E, txtE = E_camada(cm, N_sondagem(z, z + cm["espessura"], p.get("sondagem")))
            cam.append({"i": i, "nome": cm["nome"], "E": E, "E_txt": txtE, "psi": max(cm["phi"] - 30.0, 0.0),
                        "phi": cm["phi"]})
            z += cm["espessura"]
        d["camadas"] = cam
        for c in cam:
            add(f"E_{c['i']}", f"E da camada {c['nome']}", c["E"] / 1000, "MPa", c["E_txt"])
        for c in cam:
            add(f"psi_{c['i']}", f"Dilatancy angle ψ (PLAXIS): {c['nome']}", c["psi"], "°",
                f"Bolton (1986): ψ = máx(φ' − 30°; 0) = máx({br(c['phi'], 1)} − 30; 0) = {br(c['psi'], 1)}°")
    return out, d


def grade(p):
    """Listas a combinar (n, hb, b). Sem bermas, a largura da berma não importa (uma combinação só).
    Modo programa sem otimizador: só a geometria informada na seção 2."""
    if p.get("modo") == UNICA:
        return {"n": [p["n_unico"]], "hb": [p["hb_unico"]], "b": [p["b_unico"]]}
    return {"n": sorted(set(p["v_n"])), "hb": sorted(set(p["v_hb"])), "b": sorted(set(p["v_b"]))}
