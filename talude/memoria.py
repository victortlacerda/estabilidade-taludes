"""Memória de cálculo do talude passo a passo (HTML, PDF e Word), igual para o PLAXIS e para o Slide.

Ordem: objetivo e método → dados informados → valores adotados e premissas → método manual (Bishop simplificado)
→ triagem (todas as geometrias, gráficos FS × parâmetro e custo × FS) → geometrias calculadas no programa →
quadro de decisão → passo a passo das escolhidas (geometria, fatias, forças, resultado do programa com prints,
custo) → limitações → referências.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path

from . import documento as DOC
from . import entrada as E
from . import geometria as G
from .croquis import forcas_fatias

br = E.br
REFERENCIAS = [
    "ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. **NBR 11682**: estabilidade de encostas. Rio de Janeiro: ABNT, 2009.",
    "BISHOP, A. W. The use of the slip circle in the stability analysis of slopes. **Géotechnique**, London, v. 5, "
    "n. 1, p. 7-17, 1955.",
    "DUNCAN, J. M.; WRIGHT, S. G.; BRANDON, T. L. **Soil strength and slope stability**. 2. ed. Hoboken: John Wiley "
    "& Sons, 2014.",
    "SPENCER, E. A method of analysis of the stability of embankments assuming parallel inter-slice forces. "
    "**Géotechnique**, London, v. 17, n. 1, p. 11-26, 1967.",
    "MORGENSTERN, N. R.; PRICE, V. E. The analysis of the stability of general slip surfaces. **Géotechnique**, "
    "London, v. 15, n. 1, p. 79-93, 1965.",
    "WHITMAN, R. V.; BAILEY, W. A. Use of computers for slope stability analysis. **Journal of the Soil Mechanics "
    "and Foundations Division**, New York, v. 93, n. SM4, p. 475-498, 1967.",
]
REF_PROGRAMA = {
    "plaxis": ["BENTLEY SYSTEMS. **PLAXIS 2D**: reference manual. Exton: Bentley Systems, 2024.",
               "BOLTON, M. D. The strength and dilatancy of sands. **Géotechnique**, London, v. 36, n. 1, p. 65-78, 1986.",
               "TEIXEIRA, A. H.; GODOY, N. S. Análise, projeto e execução de fundações rasas. In: HACHICH, W. et al. "
               "(ed.). **Fundações**: teoria e prática. 2. ed. São Paulo: Pini, 1998."],
    "slide": ["ROCSCIENCE. **Slide**: 2D limit equilibrium slope stability analysis. Version 6.0. Toronto: "
              "Rocscience, 2010."],
}
NOMES_ESC = {"melhor_reprovada": "Melhor entre as reprovadas (NÃO aprovada)", "mais_economica": "Mais econômica",
             "equilibrada": "Equilibrada", "mais_conservadora": "Mais conservadora",
             "geometria_unica": "Geometria analisada"}


def _valor_campo(c, v):
    if c["tipo"] == "lista":
        return ", ".join(br(x, 2) if isinstance(x, float) else str(x) for x in v)
    if c["tipo"] == "num":
        return br(v, 3).rstrip("0").rstrip(",") if isinstance(v, float) else str(v)
    return str(v) if v not in (None, "") else "—"


def secao_entradas(doc, p, programa):
    doc.h(1, "2. Dados informados pelo usuário")
    doc.p("Tudo o que está nesta seção foi digitado (ou confirmado) pelo usuário na tela de entrada.")
    n = 0

    def sub(titulo):
        nonlocal n
        n += 1
        t = titulo.split(". ", 1)[1] if titulo[:1].isdigit() else titulo
        doc.h(2, f"2.{n} {t}")
    for gid, titulo, _ in E.GRUPOS:
        if gid in ("plaxis", "slide") and gid != programa:
            continue
        if gid == "solo":
            sub(titulo)
            cab = ["Camada", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "c' (kPa)", "φ' (°)"]
            if programa == "plaxis":
                cab += ["Tipo", "E (MPa)", "ν", "N_SPT"]
            linhas = []
            for c in p["camadas"]:
                l = [c["nome"], br(c["espessura"]), br(c["gamma"], 1), br(c["gamma_sat"], 1), br(c["c"], 1), br(c["phi"], 1)]
                if programa == "plaxis":
                    l += [c.get("tipo", ""), br(c["E"], 1) if c.get("E") else "pelo N", br(c.get("nu")),
                          br(c.get("NSPT") or 0, 0)]
                linhas.append(l)
            doc.tab(cab, linhas, "Camadas horizontais, espessura a partir da cota da crista. A última continua até o "
                                 "fundo do modelo.")
            continue
        if gid == "sondagem":
            if programa == "plaxis" and p.get("sondagem"):
                sub(titulo)
                doc.tab(["Profundidade (m)", "N_SPT"], [[br(s["prof"]), br(s["N"], 0)] for s in p["sondagem"]])
            continue
        campos = [c for c in E.CAMPOS if c["g"] == gid and c["k"] in p and E.visivel_campo(c, p)]
        if not campos:
            continue
        sub(titulo)
        doc.tab(["Item", "Valor", "Unidade"], [[E.so_programa(c["rot"], programa), _valor_campo(c, p[c["k"]]), c["un"]]
                                               for c in campos])


def secao_adotados(doc, adot, motor, p, der):
    doc.h(1, "3. Valores adotados e calculados pelo programa")
    doc.p("Valores que o usuário não digitou: saem das entradas por fórmula (mostrada ao lado), de norma ou são "
          "premissas do programa. Confira cada um.")
    doc.tab(["Item", "Valor", "Unidade", "Como foi obtido"],
            [[a["rot"], br(a["valor"], 3) if isinstance(a["valor"], (int, float)) else str(a["valor"]), a["un"],
              a["conta"]] for a in adot])
    doc.p("Sinais e eixos: pé do talude em (0; −H), crista em (L; 0); a plataforma do pé fica em y = −H para x < 0 e "
          "o terreno de cima em y = 0 para x > L. O talude desce da direita para a esquerda (Slide: 'right to left').")
    if motor:
        doc.h(2, f"Premissas do modelo no {motor.rotulo}")
        doc.tab(["Item", "Valor adotado", "Origem"], [l for l in motor.premissas(p, der) if l])


def secao_metodo_manual(doc, p):
    doc.h(1, "4. Cálculo manual: Bishop simplificado com busca do círculo crítico")
    doc.p("O cálculo manual faz a triagem de todas as geometrias e confere o programa. Para cada círculo (centro "
          "(x_c; y_c), raio R) a massa acima da superfície é dividida em fatias verticais de mesma largura b. Em cada "
          "fatia: peso W (γ natural acima do NA e γ saturado abaixo, mais a sobrecarga sobre a fatia), inclinação da "
          "base α, poropressão na base u = γw · (y_NA − y_base) ≥ 0 e os parâmetros c' e φ' da camada onde está a "
          "base. O FS de Bishop simplificado (equilíbrio de momentos em torno do centro, forças entre fatias "
          "horizontais) é a raiz de:")
    doc.eq(r"FS = \frac{\sum [c' b + (W - u b) \tan\phi'] / m_\alpha}{\sum W \sin\alpha}")
    doc.eq(r"m_\alpha = \cos\alpha + \frac{\sin\alpha \tan\phi'}{FS}")
    doc.p("O FS aparece dos dois lados: parte de FS = 1 e repete até a diferença entre duas iterações ficar abaixo "
          "de 10⁻⁴. Um círculo é descartado quando alguma fatia tem m_α ≤ 0,2 (Whitman e Bailey, 1967), quando a "
          f"superfície sai do modelo ou quando a profundidade máxima é menor que {br(p['prof_min'])} m "
          "(Minimum Depth, seção 8).")
    gr = ("x de (pé − 1,5·H) a (crista + 0,5·H) e y de 0 a 2·H acima da crista, 20 × 20 centros"
          if p["grelha_modo"] == "regra do app" else
          f"x de {br(p['grelha_x1_H'])}·H a crista + {br(p['grelha_x2_H'])}·H e y de {br(p['grelha_y1_H'])}·H a "
          f"{br(p['grelha_y2_H'])}·H, {p['grelha_n']} × {p['grelha_n']} centros")
    doc.lista([f"Grelha de centros: {gr}. Para cada centro, {p['raios']} raios entre o círculo que toca o terreno e "
               "o que toca o fundo do modelo, mais o círculo que passa pelo pé.",
               "Refinamento: grelha de 10 × 10 centros em ± uma célula em torno do melhor centro, com o dobro de raios.",
               f"Fatias por círculo: {p['fatias']}. É a mesma regra do Slide (Grid Search com Radius Increment), para "
               "os dois cálculos serem comparáveis.",
               "Se o centro crítico cai na borda da grelha ou o círculo chega ao fundo, a memória avisa."])


def secao_triagem(doc, p, itens, total, fs_min, figs_gerais):
    doc.h(1, "5. Triagem de todas as geometrias")
    ok = [x for x in itens if x["manual"]["ok"]]
    doc.p(f"Geometrias distintas estudadas: **{total}** (combinação das listas da seção 2; sem bermas, a largura da "
          f"berma não importa). Com FS manual ≥ FS mínimo = {br(fs_min, 2)}: **{len(ok)}**. O custo é por metro de "
          "talude (comprimento ao longo da crista) e usa os preços da seção 2.")
    from .alternativas import pareto
    front = {x["alt"]["id"] for x in pareto(itens)}
    doc.tab(["Geometria", "n", "Trechos × h (m)", "b (m)", "L (m)", "β médio (°)", "FS Bishop", "Custo (R$/m)", "Pareto"],
            [[x["alt"]["id"], br(x["alt"]["n"], 2), f"{x['geo']['perfil']['m']} × {br(x['geo']['perfil']['h'], 2)}",
              br(x["geo"]["perfil"]["b"], 1), br(x["geo"]["perfil"]["L"], 2), br(x["geo"]["perfil"]["beta_medio"], 1),
              br(x["manual"]["FS"], 3) if x["manual"]["FS"] else "—", br(x["manual"]["custo"]["total"], 0),
              "sim" if x["alt"]["id"] in front else ""]
             for x in sorted(itens, key=lambda x: x["manual"]["custo"]["total"])],
            "Triagem pelo cálculo manual, em ordem de custo. 'Pareto': nenhuma outra geometria é ao mesmo tempo mais "
            "barata e mais segura.")
    for arq, leg in figs_gerais:
        doc.img(arq, leg)


def tabela_analisadas(doc, analisadas, por_id, fs_min, motor, p):
    doc.h(1, f"6. Geometrias calculadas no {motor.rotulo if motor else 'programa'}")
    if not analisadas:
        doc.p("Nenhuma geometria foi calculada no programa nesta execução (só triagem).")
        return
    if p.get("modo") != E.UNICA:
        doc.p("Seleção para o programa: pontos da fronteira de Pareto custo × FS da triagem, a mais barata que fecha "
              "e a melhor de cada família (com e sem bermas). As reprovadas (FS < FS mínimo) voltam corrigidas na "
              "rodada seguinte: face mais suave (n' = n · FS_min / FS, arredondado para cima no passo de n) e, com "
              "bermas, bermas mais largas até a projeção L' = L · FS_min / FS.")
    cab = ["Caso", "Rodada", "Custo (R$/m)", "FS manual", "FS programa", "Governa", "Situação"]
    if any(h["v"].get("u_max_mm") is not None for h in analisadas):
        cab.insert(6, "|u| face (mm)")
    rows = []
    for h in sorted(analisadas, key=lambda h: (h["rodada"], h["custo"])):
        v = h["v"]
        r = [h["id"], str(h["rodada"]), br(h["custo"], 0), br(h.get("FS_manual"), 3), br(v["FS"], 3) if v["FS"] else "—",
             h["res"].get("governa") or "redução c-φ",
             "aprovada" if v["aprovado"] else "reprovada: " + ", ".join(v["motivos"])]
        if len(cab) == 8:
            r.insert(6, br(v.get("u_max_mm"), 1) if v.get("u_max_mm") is not None else "—")
        rows.append(r)
    doc.tab(cab, rows, f"FS mínimo = {br(fs_min, 2)}.")
    origem = [h for h in analisadas if (por_id.get(h["id_alt"]) or {}).get("corrigida_de")]
    if origem:
        doc.lista([f"**{h['id_alt']}**: corrigida de {por_id[h['id_alt']]['corrigida_de']} "
                   f"(FS_min / FS = {br(por_id[h['id_alt']]['razao'], 3)})" for h in origem])


def quadro_decisao(doc, num, esc, linhas_rank, por_id, analisadas, rot):
    lin = {l["id_alt"]: l for l in linhas_rank or []}
    doc.h(1, f"{num}. Quadro de decisão")
    doc.p("Margem = FS / FS mínimo (e, no PLAXIS com limite de deslocamento, a menor folga entre FS e deslocamento). "
          "As três escolhas são geometrias diferentes: mais econômica (menor custo), mais conservadora (maior "
          "margem) e equilibrada (mais perto do ponto ideal custo × margem).")
    rows = []
    for k in ("mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
        if k in esc:
            i = esc[k]
            x, l = por_id.get(i) or {}, lin.get(i) or {}
            fs = [h["v"]["FS"] for h in analisadas if h["id_alt"] == i and h.get("principal", True) and h["v"]["FS"]]
            rows.append([f"**{NOMES_ESC[k]}**", i, br(l.get("custo"), 0), br(l.get("margem_min"), 3),
                         br(fs[0], 3) if fs else "—", br(x["manual"]["FS"], 3) if x else "—", x.get("descricao", "")])
    doc.tab(["Papel", "Geometria", "Custo (R$/m)", "Margem", f"FS ({rot})", "FS manual", "Descrição"], rows)


def figuras_caso(pasta, programa, h, p, log=print):
    from . import figuras_programa as FP
    d = Path(pasta) / "casos" / h["id"]
    if not d.exists():
        return []
    try:
        if programa == "slide":
            if p.get("slide_capturar_tela", "não") == "sim" and h.get("principal", True):
                capturar_telas_slide(d, p, log)
            return FP.slide(d)
        if programa == "plaxis":
            return FP.plaxis(d)
    except Exception as e:  # noqa: BLE001
        log(f"  figuras do caso {h['id']} falharam: {type(e).__name__}: {e}")
    return []


def capturar_telas_slide(d, p, log=print):
    """Abre cada .slim calculado no Slide/SlideInterpret e guarda o print em <caso>/figuras (uma vez por caso)."""
    from . import figuras_programa as FP
    arq_res = d / "resultados.json"
    try:
        res = json.loads(arq_res.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    prints = res.get("prints") or []
    feitos = {x["arquivo"] for x in prints}
    slide_exe = Path(p.get("slide_exe") or Path(p.get("slide_aslide", "")).parent / "Slide.exe")
    exe = FP.interpret_slide(slide_exe)
    telas = [(slide_exe, "nao_circular", "modelo", "Tela do Slide com o modelo (geometria, materiais, NA e sobrecarga)")]
    for busca, rot in (("circular", "busca circular"), ("nao_circular", "busca não circular")):
        telas.append((exe, busca, f"resultado_{busca}", f"Tela do SlideInterpret com o resultado da {rot} "
                                                       "(método de Spencer: superfície crítica e mapa de FS)"))
    for exe_, busca, nome, leg in telas:
        slim = d / f"modelo_{busca}.slim"
        alvo = d / "figuras" / f"slide_tela_{nome}.png"
        if not slim.exists() or str(alvo) in feitos:
            continue
        log(f"  print do Slide: {d.name}, {nome.replace('_', ' ')}")
        if FP.capturar_slide(slim, alvo, exe_, log=log, metodo=None if nome == "modelo" else "Spencer"):
            prints.append({"arquivo": str(alvo), "legenda": leg})
    slim = d / "modelo_circular.slim"
    alvos = {k: d / "figuras" / f"{v}.png" for k, v in FP.SECOES_INFO.items()}
    if slim.exists() and any(str(a) not in feitos for a in alvos.values()):
        log(f"  tabela de materiais do Slide: {d.name}")
        for nome, png in FP.tabelas_slide(slim, d / "figuras", exe, log=log).items():
            if str(png) not in feitos:
                prints.append({"arquivo": str(png), "legenda": "Tabela de propriedades dos materiais do Slide "
                                                                "(Material Properties, Info Viewer)"})
    res["prints"] = prints
    arq_res.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def passo_a_passo(doc, num, titulo, item, p, fs_min, res_prog, figs, pasta, programa, log):
    alt, g, m = item["alt"], item["geo"], item["manual"]
    pf, lem = g["perfil"], m["lem"]
    doc.h(1, f"{num}. {titulo}: {alt['id']}")
    doc.p(item["descricao"] + ".")
    doc.h(2, f"{num}.1 Geometria")
    passos = [f"Altura total H = {br(g['H'])} m; face 1V:{br(alt['n'], 2)}H, ou seja, β = arctan(1/n) = "
              f"arctan(1/{br(alt['n'], 2)}) = {br(pf['beta_face'], 1)}°."]
    if pf["m"] > 1:
        passos.append(f"Altura máxima entre bermas h_máx = {br(alt['hb'])} m → m = ⌈H / h_máx⌉ = ⌈{br(g['H'])} / "
                      f"{br(alt['hb'])}⌉ = {pf['m']} trechos de h = H / m = {br(pf['h'], 3)} m, com {pf['m'] - 1} "
                      f"berma(s) de b = {br(pf['b'], 2)} m.")
        passos.append(f"Projeção horizontal L = n · H + (m − 1) · b = {br(alt['n'], 2)} · {br(g['H'])} + {pf['m'] - 1} · "
                      f"{br(pf['b'], 2)} = {br(pf['L'], 3)} m; inclinação média β_m = arctan(H / L) = "
                      f"{br(pf['beta_medio'], 1)}°.")
    else:
        passos.append(f"Sem bermas: L = n · H = {br(alt['n'], 2)} · {br(g['H'])} = {br(pf['L'], 3)} m.")
    doc.lista(passos)
    doc.tab(["Ponto", "x (m)", "y (m)"], [[str(k), br(x, 3), br(y, 3)] for k, (x, y) in enumerate(pf["pts"], 1)],
            "Pontos do perfil, do pé à crista.")
    if g["nivel_agua"]:
        doc.tab(["x (m)", "y (m)"], [[br(x, 3), br(y, 3)] for x, y in g["nivel_agua"]], "Pontos do nível d'água.")
    for arq, leg in (figs or [])[:1]:
        doc.img(arq, leg, "elaborada pelo programa (croqui em escala)")

    doc.h(2, f"{num}.2 Cálculo manual (Bishop simplificado)")
    if not m["FS"]:
        doc.p("Nenhum círculo válido na grelha.")
    else:
        doc.p(f"Círculo crítico: centro ({br(lem['xc'], 3)}; {br(lem['yc'], 3)}) m, R = {br(lem['R'], 3)} m, entra em "
              f"x = {br(lem['x2'], 2)} m e sai em x = {br(lem['x1'], 2)} m. Círculos válidos: {lem['validos']} de "
              f"{lem['total']}" + ("; o refinamento achou FS menor que a grelha" if lem.get("refinou") else "") + ".")
        ff = forcas_fatias(item)
        doc.tab(["Fatia", "x (m)", "b (m)", "α (°)", "W (kN/m)", "u (kPa)", "c' (kPa)", "φ' (°)", "m_α",
                 "W sen α", "Resistência"],
                [[str(k), br(f["x"], 2), br(f["b"], 3), br(f["alfa"], 1), br(f["W"], 1), br(f["u"], 1),
                  br(lem["fatias"]["c"][k - 1], 1), br(math.degrees(math.atan(lem["fatias"]["tphi"][k - 1])), 1),
                  br(f["ma"], 3), br(f["T"], 1), br(f["S"], 1)] for k, f in enumerate(ff, 1)],
                "Fatias da superfície crítica. W inclui a sobrecarga; Resistência = [c' b + (W − u b) tan φ'] / m_α.")
        sT, sS = sum(f["T"] for f in ff), sum(f["S"] for f in ff)
        doc.eq(rf"FS = \frac{{{_m(br(sS, 1))}}}{{{_m(br(sT, 1))}}} = {_m(br(sS / sT, 3))}")
        doc.p(f"FS de Bishop simplificado = **{br(m['FS'], 3)}** "
              + (f"≥ FS mínimo = {br(fs_min, 2)}: fecha." if m["ok"] else f"< FS mínimo = {br(fs_min, 2)}: não fecha.")
              + (" Avisos: " + "; ".join(lem["avisos"]) + "." if lem.get("avisos") else ""))
        for arq, leg in (figs or [])[1:]:
            if "fatias" in arq:
                doc.img(arq, leg, "elaborada pelo programa")

    doc.h(2, f"{num}.3 Resultado do programa e verificações")
    if not res_prog:
        doc.p("Esta geometria não foi calculada no programa (só triagem).")
    for h in res_prog:
        v, res = h["v"], h["res"]
        doc.p(f"**{h['id']}** ({h.get('variante') or 'principal'}):")
        linhas = [["Fator de segurança", br(v["FS"], 3) if v["FS"] else "—", f"≥ {br(fs_min, 2)}",
                   "ok" if v["FS"] and v["FS"] >= fs_min else "NÃO"]]
        if v.get("u_max_mm") is not None:
            linhas.append(["Deslocamento total máximo na face", f"{br(v['u_max_mm'], 1)} mm",
                           f"≤ {br(p['u_max_mm'], 0)} mm" if p.get("u_max_mm") else "informativo",
                           "ok" if "deslocamento" not in v["motivos"] else "NÃO"])
        if v.get("recalque_mm") is not None:
            linhas.append(["Recalque da crista (u_y para baixo)", f"{br(v['recalque_mm'], 1)} mm", "informativo", "—"])
        if v.get("levantamento_mm"):
            linhas.append(["Levantamento no pé (u_y para cima)", f"{br(v['levantamento_mm'], 1)} mm", "informativo", "—"])
        linhas += res.get("linhas_memoria") or []
        doc.tab(["Verificação", "Valor", "Limite", "Situação"], linhas)
        for a in v.get("avisos") or []:
            doc.p("Aviso: " + a)
        fp = figuras_caso(pasta, programa, h, p, log)
        if fp:
            doc.p(f"Modelo e resultados do caso {h['id']} no {({'plaxis': 'PLAXIS 2D', 'slide': 'Slide', 'geo5': 'GEO5 2024'}).get(programa, programa)}:")
            for arq, leg, fonte in fp:
                doc.img(arq, leg, fonte)
    for arq, leg in (figs or [])[1:]:
        if "fatias" not in arq:
            doc.img(arq, leg, "elaborada pelo programa com os resultados lidos do programa")

    doc.h(2, f"{num}.4 Custo por metro de talude")
    c = m["custo"]
    doc.tab(["Item", "Quantidade", "Unidade", "Preço (R$)", "Subtotal (R$/m)"],
            [[it[0], br(it[1], 2), it[2], br(it[3], 2), br(it[4], 2)] for it in c["itens"]] +
            [["**Total**", "", "", "", f"**{br(c['total'], 2)}**"]])
    q = c["quant"]
    doc.lista([f"Área da seção entre o perfil e a cota da crista, de x = 0 a x = L: {br(q['area_corte'], 2)} m²/m"
               + (" (volume escavado além do pé)." if g["corte"] else " (talude natural: não há escavação)."),
               f"Comprimento do perfil (faces + bermas): {br(q['protecao_m2'], 2)} m → área de proteção por metro.",
               f"Canaletas: uma em cada berma, uma na crista e uma no pé = {br(q['canaletas_m'], 0)} m por metro.",
               f"Ocupação: projeção horizontal L = {br(q['terreno_m2'], 2)} m²/m."])


def gerar(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta, so_triagem, log=print,
          linhas_rank=None, nome_memoria="memoria"):
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    fs_min = der["FS_min"]
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    t = time.localtime()
    doc = DOC.Documento(f"Memória de cálculo: {p['nome']}",
                        f"Estabilidade de talude sem contenção, {rot}",
                        meta={"empresa": p.get("empresa") or "", "autor": p.get("responsavel") or "",
                              "obra": p.get("obra") or "", "local": p.get("cidade") or "",
                              "data": f"{meses[t.tm_mon - 1]} de {t.tm_year}",
                              "natureza": f"Memória de cálculo de estabilidade de talude sem estrutura de contenção: "
                                          f"geometrias estudadas, verificação no {rot} e escolha da geometria. "
                                          f"Gerada em {time.strftime('%d/%m/%Y %H:%M')}."})
    unica = p.get("modo") == E.UNICA
    doc.h(1, "1. Objetivo e método")
    if unica:
        it = por_id[esc["geometria_unica"]]
        doc.p(f"Verificar a estabilidade de um talude {'em corte' if p['origem'] == E.CORTE else 'natural'} de H = "
              f"{br(p['H'])} m sem estrutura de contenção, na geometria montada pelo usuário ({it['descricao']}), "
              f"contra o FS mínimo de {br(fs_min, 2)}. Modo programa sem otimizador (geometria única): sem correção e sem ranking.")
        doc.lista(["Cálculo manual pelo método de Bishop simplificado com busca do círculo crítico (seção 4).",
                   f"{rot}: " + (motor.descricao_metodo if motor else "não usado nesta execução (só cálculo manual).")])
    if not unica:
        doc.p(f"Estudar geometrias para um talude {'em corte' if p['origem'] == E.CORTE else 'natural'} de H = "
              f"{br(p['H'])} m sem estrutura de contenção (só inclinação da face, bermas e drenagem superficial) e "
              f"escolher a mais econômica, a equilibrada e a mais conservadora entre as que atendem ao FS mínimo de "
              f"{br(fs_min, 2)}. Geometrias estudadas: **{total}**; com FS manual ≥ FS mínimo: "
              f"**{sum(1 for x in itens if x['manual']['ok'])}**; calculadas no {rot}: "
              f"**{len({h['id_alt'] for h in analisadas})}**.")
        doc.lista(["Triagem: cada combinação de inclinação da face (n), altura máxima entre bermas e largura das bermas "
                   "é calculada à mão pelo método de Bishop simplificado com busca do círculo crítico (seção 4).",
                   "Seleção: fronteira de Pareto custo × FS; as escolhidas vão para o programa.",
                   f"{rot}: " + (motor.descricao_metodo if motor else "não usado nesta execução (só triagem)."),
                   "As reprovadas voltam corrigidas na rodada seguinte (face mais suave ou bermas mais largas).",
                   "Ranking entre as aprovadas: mais econômica, mais conservadora e equilibrada."])
    if p.get("obs"):
        doc.p("Observações do usuário: " + p["obs"])
    secao_entradas(doc, p, programa)
    secao_adotados(doc, adot, motor, p, der)
    secao_metodo_manual(doc, p)
    if unica:
        doc.h(1, "5. Geometria única")
        doc.p("Modo programa sem otimizador: não há triagem nem otimização; a única geometria é a informada na seção 2.")
    else:
        secao_triagem(doc, p, itens, total, fs_min, figs.get("_geral") or [])
    tabela_analisadas(doc, analisadas, por_id, fs_min, motor, p)
    num = 7
    if unica:
        pass
    elif esc and "melhor_reprovada" not in esc:
        quadro_decisao(doc, num, esc, linhas_rank, por_id, analisadas, rot)
        num += 1
    else:
        doc.h(1, f"{num}. Nenhuma geometria aprovada")
        doc.p("Nenhuma geometria atingiu o FS mínimo. Amplie as listas da seção 2 (faces mais suaves, bermas mais "
              "largas ou mais bermas) ou reveja os parâmetros. A seção seguinte mostra a reprovada de maior margem.")
        num += 1
    mostradas = {}
    for chave in ("geometria_unica", "mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
        if chave not in esc or esc[chave] not in por_id:
            continue
        if esc[chave] in mostradas:
            doc.h(1, f"{num}. {NOMES_ESC[chave]}: {esc[chave]}")
            doc.p(f"É a mesma geometria da seção {mostradas[esc[chave]]}.")
            num += 1
            continue
        mostradas[esc[chave]] = num
        res_prog = [h for h in analisadas if h["id_alt"] == esc[chave]]
        passo_a_passo(doc, num, NOMES_ESC[chave], por_id[esc[chave]], p, fs_min, res_prog, figs.get(chave), pasta,
                      programa, log)
        num += 1
    doc.h(1, f"{num}. Limitações")
    doc.lista(["Os parâmetros do solo e os preços são do usuário; a memória mostra de onde saiu cada número adotado.",
               "Análise em deformação plana, de uma seção representativa, com camadas horizontais e NA da seção 5 "
               "(poropressão hidrostática abaixo da linha freática, sem fluxo nem chuva).",
               "O cálculo manual usa só superfícies circulares (Bishop simplificado); superfícies não circulares ficam "
               "para o programa.",
               "O custo é comparativo (quantidades por metro × preços informados); não substitui o orçamento."]
              + (motor.limitacoes if motor else []))
    doc.referencias(sorted(REFERENCIAS + REF_PROGRAMA.get(programa, []), key=lambda r: r.replace("*", "")))
    return _exportar(doc, pasta / nome_memoria, pasta, log)


def _exportar(doc, pm, pasta, log):
    pm.mkdir(parents=True, exist_ok=True)
    html = DOC.para_html(doc, pm / "memoria_de_calculo.html")
    arqs = {"html": html, "triagem": pasta / "triagem.csv"}
    try:
        tex = DOC.para_latex(doc, pm / "tex", "memoria_de_calculo")
        pdf, _ = DOC.para_pdf(tex, html, log)
        if pdf:
            destino = pm / "memoria_de_calculo.pdf"
            Path(pdf).replace(destino)
            arqs["pdf"] = destino
    except Exception as e:  # noqa: BLE001
        log(f"  PDF falhou: {e}")
    try:
        dx = DOC.para_docx(doc, pm / "memoria_de_calculo.docx", log)
        if dx:
            arqs["docx"] = dx
    except Exception as e:  # noqa: BLE001
        log(f"  Word falhou: {e}")
    return arqs


# ---------------------------------------------------------------------- memória simplificada
GRUPOS_SIMPLES = ("geometria", "solo", "agua", "variar", "criterios", "precos")
PRINTS_PRINCIPAIS = ("slide_tela_resultado_nao_circular", "slide_tela_resultado_circular", "plaxis_output_")


def gerar_simplificada(p, adot, der, itens, total, analisadas, esc, por_id, figs, motor, pasta, log=print,
                       linhas_rank=None):
    """Memória curta para apresentar: entradas, resultados, cálculos principais, gráficos e prints principais."""
    programa = motor.nome if motor else p.get("programa", "")
    rot = motor.rotulo if motor else "programa"
    fs_min = der["FS_min"]
    unica = p.get("modo") == E.UNICA
    t = time.localtime()
    meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
             "novembro", "dezembro"]
    doc = DOC.Documento(f"Memória de cálculo simplificada: {p['nome']}",
                        f"Estabilidade de talude sem contenção, {rot}",
                        meta={"empresa": p.get("empresa") or "", "autor": p.get("responsavel") or "",
                              "obra": p.get("obra") or "", "local": p.get("cidade") or "",
                              "data": f"{meses[t.tm_mon - 1]} de {t.tm_year}",
                              "natureza": "Memória de cálculo simplificada (entradas, resultados, cálculos principais, "
                                          "gráficos e prints principais). O passo a passo completo está na memória completa. Gerada em "
                                          f"{time.strftime('%d/%m/%Y %H:%M')}."})
    # 1. resumo
    doc.h(1, "1. Resumo")
    origem = "em corte" if p["origem"] == E.CORTE else "natural"
    if unica:
        it = por_id[esc["geometria_unica"]]
        h = [x for x in analisadas if x["id_alt"] == it["alt"]["id"] and x.get("principal", True)]
        fs = h[0]["v"]["FS"] if h else it["manual"]["FS"]
        ok = fs is not None and fs >= fs_min
        doc.p(f"Talude {origem} de H = {br(p['H'])} m, geometria montada pelo usuário: {it['descricao']}. FS = "
              f"**{br(fs, 3)}** ({rot if h else 'cálculo manual'}) contra o mínimo de {br(fs_min, 2)}: "
              f"**{'atende' if ok else 'NÃO atende'}**. Custo comparativo: R$ {br(it['manual']['custo']['total'], 0)}/m.")
    else:
        doc.p(f"Talude {origem} de H = {br(p['H'])} m sem contenção. {total} geometrias estudadas à mão; "
              f"{len({h['id_alt'] for h in analisadas})} calculadas no {rot}. FS mínimo = {br(fs_min, 2)} "
              f"({der and next((a['conta'] for a in adot if a['k'] == 'FS_min'), '')}).")
        lin = {l["id_alt"]: l for l in linhas_rank or []}
        rows = []
        for k in ("mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
            if k in esc and esc[k] in por_id:
                i = esc[k]
                fsp = [h["v"]["FS"] for h in analisadas if h["id_alt"] == i and h.get("principal", True) and h["v"]["FS"]]
                rows.append([f"**{NOMES_ESC[k]}**", br(fsp[0], 3) if fsp else "—", br(por_id[i]["manual"]["FS"], 3),
                             br((lin.get(i) or {}).get("custo") or por_id[i]["manual"]["custo"]["total"], 0),
                             por_id[i]["descricao"]])
        doc.tab(["Escolha", f"FS ({rot})", "FS manual", "Custo (R$/m)", "Geometria"], rows,
                "Geometrias escolhidas.")
    # 2. entradas
    doc.h(1, "2. Dados de entrada")
    n = 0
    for gid, titulo, _ in E.GRUPOS:
        if gid not in GRUPOS_SIMPLES:
            continue
        if gid == "solo":
            n += 1
            doc.h(2, f"2.{n} Camadas de solo")
            doc.tab(["Camada", "Espessura (m)", "γ (kN/m³)", "γsat (kN/m³)", "c' (kPa)", "φ' (°)"],
                    [[c["nome"], br(c["espessura"]), br(c["gamma"], 1), br(c["gamma_sat"], 1), br(c["c"], 1),
                      br(c["phi"], 1)] for c in p["camadas"]])
            continue
        campos = [c for c in E.CAMPOS if c["g"] == gid and c["k"] in p and E.visivel_campo(c, p)
                  and c["prog"] in ("ambos", programa)]
        if not campos:
            continue
        n += 1
        doc.h(2, f"2.{n} {titulo.split('. ', 1)[1]}")
        doc.tab(["Item", "Valor", "Unidade"], [[E.so_programa(c["rot"], programa), _valor_campo(c, p[c["k"]]), c["un"]]
                                               for c in campos])
    # 3. resultados
    doc.h(1, "3. Resultados")
    if analisadas:
        doc.tab(["Caso", "Custo (R$/m)", "FS manual", "FS programa", "Situação", "Geometria"],
                [[h["id"], br(h["custo"], 0), br(h.get("FS_manual"), 3), br(h["v"]["FS"], 3) if h["v"]["FS"] else "—",
                  "aprovada" if h["v"]["aprovado"] else "reprovada", (por_id.get(h["id_alt"]) or {}).get("descricao", "")]
                 for h in sorted(analisadas, key=lambda h: h["custo"]) if h.get("principal", True)],
                f"Geometrias calculadas no {rot}, por custo.")
    else:
        doc.tab(["Geometria", "FS manual", "Custo (R$/m)", "Situação"],
                [[x["alt"]["id"], br(x["manual"]["FS"], 3), br(x["manual"]["custo"]["total"], 0),
                  "atende" if x["manual"]["ok"] else "não atende"]
                 for x in sorted(itens, key=lambda x: x["manual"]["custo"]["total"])], "Cálculo manual.")
    for arq, leg in figs.get("_geral") or []:
        doc.img(arq, leg)
    # 4. figuras das escolhidas
    num = 4
    for chave in ("geometria_unica", "mais_economica", "equilibrada", "mais_conservadora", "melhor_reprovada"):
        if chave not in esc or esc[chave] not in por_id:
            continue
        i = esc[chave]
        doc.h(1, f"{num}. {NOMES_ESC[chave]}: {i}")
        _calculos_principais(doc, num, por_id[i], p, fs_min, [h for h in analisadas if h["id_alt"] == i], rot)
        for arq, leg in figs.get(chave) or []:
            if any(k in Path(arq).name for k in ("_secao", "_fatias", "_metodos", "_MC_", "_HS_")):
                doc.img(arq, leg)
        for h in [h for h in analisadas if h["id_alt"] == i]:
            for arq, leg, fonte in figuras_caso(pasta, programa, h, p, log):
                if any(k in Path(arq).name for k in PRINTS_PRINCIPAIS):
                    doc.img(arq, leg, fonte)
        num += 1
    doc.h(1, f"{num}. Observações")
    doc.lista(["Memória simplificada: o passo a passo completo (valores adotados, tabela das fatias, conferências "
               "e composição dos custos) está na memória completa.",
               "Seção plana, camadas horizontais, NA freático sem fluxo; custo comparativo."]
              + (motor.limitacoes if motor else []))
    doc.referencias(sorted(REFERENCIAS[:2] + REF_PROGRAMA.get(programa, [])[:1], key=lambda r: r.replace("*", "")))
    return _exportar(doc, pasta / "memoria_simplificada", pasta, log)


def _m(s):
    """Número com vírgula decimal dentro de uma equação (sem o espaço da vírgula no modo matemático)."""
    return s.replace(",", "{,}")


def _calculos_principais(doc, num, item, p, fs_min, res_prog, rot):
    """Cálculos principais de uma geometria, em poucas linhas (memória simplificada)."""
    alt, g, m = item["alt"], item["geo"], item["manual"]
    pf, lem = g["perfil"], m["lem"]
    doc.p(item["descricao"] + ".")
    linhas = [f"Face: β = arctan(1/n) = arctan(1/{br(alt['n'], 2)}) = {br(pf['beta_face'], 1)}°."]
    if pf["m"] > 1:
        linhas.append(f"Bermas: m = ⌈H / h_máx⌉ = ⌈{br(g['H'])} / {br(alt['hb'])}⌉ = {pf['m']} trechos de "
                      f"{br(pf['h'], 2)} m; L = n·H + (m − 1)·b = {br(alt['n'], 2)} · {br(g['H'])} + {pf['m'] - 1} · "
                      f"{br(pf['b'], 2)} = {br(pf['L'], 2)} m.")
    else:
        linhas.append(f"Sem bermas: L = n · H = {br(pf['L'], 2)} m.")
    doc.lista(linhas)
    if m["FS"]:
        ff = forcas_fatias(item)
        sT, sS = sum(f["T"] for f in ff), sum(f["S"] for f in ff)
        doc.p(f"Bishop simplificado (cálculo manual): círculo crítico com centro ({br(lem['xc'], 2)}; "
              f"{br(lem['yc'], 2)}) m e R = {br(lem['R'], 2)} m, {len(ff)} fatias:")
        doc.eq(rf"FS = \frac{{\sum [c' b + (W - u b) \tan\phi'] / m_\alpha}}{{\sum W \sin\alpha}} = "
               rf"\frac{{{_m(br(sS, 1))}}}{{{_m(br(sT, 1))}}} = {_m(br(sS / sT, 3))}")
    tab = [["FS (cálculo manual, Bishop)", br(m["FS"], 3), f"≥ {br(fs_min, 2)}", "ok" if m["ok"] else "NÃO"]]
    for h in res_prog:
        v = h["v"]
        tab.append([f"FS ({rot}{', ' + h['variante'] if h.get('variante') and h['variante'] != 'Slide' else ''}; "
                    f"{h['res'].get('governa') or 'redução c-φ'})", br(v["FS"], 3) if v["FS"] else "—",
                    f"≥ {br(fs_min, 2)}", "ok" if v["FS"] and v["FS"] >= fs_min else "NÃO"])
        if v.get("u_max_mm") is not None:
            tab.append(["Deslocamento total máximo na face", f"{br(v['u_max_mm'], 1)} mm",
                        f"≤ {br(p['u_max_mm'], 0)} mm" if p.get("u_max_mm") else "informativo", "—"])
        if v.get("recalque_mm") is not None:
            tab.append(["Recalque da crista", f"{br(v['recalque_mm'], 1)} mm", "informativo", "—"])
    tab.append(["Custo comparativo", f"R$ {br(m['custo']['total'], 0)}/m",
                " + ".join(f"{it[0].split(' (')[0].lower()} {br(it[4], 0)}" for it in m["custo"]["itens"] if it[4]), ""])
    doc.tab(["Verificação", "Valor", "Limite / composição", "Situação"], tab)

