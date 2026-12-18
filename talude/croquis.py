"""Croquis e gráficos do talude (PNG com matplotlib, estilo de estilo_fig.py).

Por geometria escolhida:
  - seção em escala: camadas, NA, sobrecarga, perfil com bermas, círculo crítico do cálculo manual e a
    superfície que governa no programa (Slide) ou do PLAXIS;
  - forças nas fatias da superfície crítica do Bishop: peso W, força que instabiliza W·sen α e resistência
    mobilizável (c'·b + (W − u·b)·tan φ')/mα, ao longo de x;
  - poropressão u e tensão normal efetiva na base das fatias;
  - FS por método e por busca no Slide (barras);
  - PLAXIS: deslocamento total ao longo da face, recalque da crista por fase e curva ΣMsf × deslocamento.
Gerais (todas as geometrias):
  - FS × n (inclinação da face), FS × h_máx entre bermas e FS × b (largura da berma): triagem e programa;
  - custo × FS com a fronteira de Pareto e o FS mínimo.
"""
from __future__ import annotations

import math
from pathlib import Path

from . import estilo_fig as EF
from .entrada import br


def _salvar(fig, arq):
    fig.tight_layout()
    fig.savefig(arq, dpi=170)
    import matplotlib.pyplot as plt
    plt.close(fig)
    return str(arq)


# ---------------------------------------------------------------------- seção
def secao(p, item, res, arq, titulo=""):
    plt = EF.plt()
    from matplotlib.patches import Polygon as Poly
    g = item["geo"]
    xmin, ymin, xmax, ymax = g["contorno"]
    H = g["H"]
    # janela: um pouco além da superfície crítica
    x0, x1 = max(xmin, -1.2 * H), min(xmax, g["L"] + 1.5 * H)
    y0 = max(ymin, -2.0 * H)
    fig, ax = plt.subplots(figsize=(8.5, 4.8))
    from . import geometria as G
    for r in G.regioes(g):
        k = int(r["material"][1:]) - 1
        ax.add_patch(Poly(r["pts"], closed=True, facecolor=EF.CORES_CAMADAS[k % len(EF.CORES_CAMADAS)],
                          edgecolor=EF.CINZA, lw=0.4))
    for c in g["camadas"]:
        ax.text(x1 - 0.3, min(c["y_topo"], 0) - 0.4 if c["y_topo"] < 0 else -0.4, c["nome"], ha="right", va="top", fontsize=7)
    tx, ty = zip(*g["terreno"])
    ax.plot(tx, ty, color=EF.PRETO, lw=1.2)
    if g["nivel_agua"]:
        nx, ny = zip(*g["nivel_agua"])
        ax.plot(nx, ny, color=EF.AZUL, lw=1.2, ls="--", label="NA")
    sob = g["sobrecarga"]
    if sob:
        for xq in [sob["x1"] + (sob["x2"] - sob["x1"]) * i / 6 for i in range(7)]:
            if xq <= x1:
                ax.annotate("", xy=(xq, 0), xytext=(xq, 0.08 * H), arrowprops=dict(arrowstyle="->", color=EF.VERMELHO, lw=0.8))
        ax.text(min((sob["x1"] + sob["x2"]) / 2, x1 - 1), 0.1 * H, f"q = {br(sob['q'], 0)} kPa", ha="center",
                fontsize=8, color=EF.VERMELHO)
    m = item["manual"]["lem"]
    if m.get("superficie"):
        sx, sy = zip(*m["superficie"])
        ax.plot(sx, sy, color=EF.VERDE, lw=1.4, label=f"Bishop (cálculo manual): FS = {br(m['FS'], 3)}")
        ax.plot([m["xc"]], [m["yc"]], "+", color=EF.VERDE)
    for k, h in enumerate(res or []):
        s = h["res"].get("superficie")
        if s:
            sx, sy = zip(*s)
            ax.plot(sx, sy, color=EF.CORES[(k + 1) % len(EF.CORES)], lw=1.6,
                    label=f"{h.get('variante') or 'programa'}: {h['res'].get('governa', '')} FS = {br(h['v']['FS'], 3)}")
    pf = g["perfil"]
    ax.annotate("", xy=(-0.4, -H), xytext=(-0.4, 0), arrowprops=dict(arrowstyle="<->", lw=0.6))
    ax.text(-0.6, -H / 2, f"H = {br(H, 1)} m", rotation=90, ha="right", va="center", fontsize=8)
    if pf["m"] > 1:
        bx, by, bx2 = pf["bermas"][0]
        ax.text((bx + bx2) / 2, by + 0.15, f"b = {br(pf['b'], 1)} m", ha="center", fontsize=7)
    xa, ya = pf["pts"][0]
    xb, yb = pf["pts"][1]
    ax.text((xa + xb) / 2 + 0.3, (ya + yb) / 2, f"1V:{br(pf['n'], 2)}H", fontsize=8, rotation=pf["beta_face"] * 0.8)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, 0.25 * H)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.grid(True)
    ax.legend(loc="lower right", fontsize=7)
    ax.set_title(titulo, fontsize=9)
    return _salvar(fig, arq)


# ---------------------------------------------------------------------- fatias
def forcas_fatias(item):
    """Forças por fatia (por metro) na superfície crítica do Bishop simplificado."""
    m = item["manual"]["lem"]
    f, FS = m["fatias"], m["FS"]
    out = []
    for i in range(len(f["x"])):
        b = f["b"][i] if isinstance(f["b"], list) else f["b"]
        W, Q, u, c, tp, a = (f[k][i] for k in ("W", "Q", "u", "c", "tphi", "alfa"))
        ma = math.cos(a) + math.sin(a) * tp / FS
        S = (c * b + (W + Q - u * b) * tp) / ma
        N_ef = (W + Q - u * b - c * b * math.tan(a) / FS) / ma   # normal efetiva na base (equilíbrio vertical da fatia)
        lb = b / math.cos(a)
        out.append({"x": f["x"][i], "b": b, "W": W + Q, "T": (W + Q) * math.sin(a), "S": S, "u": u, "alfa": math.degrees(a),
                    "sigma_ef": N_ef / lb, "N_ef": N_ef, "ma": ma})
    return out


def grafico_fatias(item, arq):
    plt = EF.plt()
    ff = forcas_fatias(item)
    x = [f["x"] for f in ff]
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 6.2), sharex=True)
    w = min(f["b"] for f in ff) * 0.8
    a1.bar(x, [f["W"] for f in ff], width=w, color=EF.CINZA_CL, edgecolor=EF.CINZA, label="peso W (+ sobrecarga)")
    a1.plot(x, [f["T"] for f in ff], color=EF.VERMELHO, marker="o", ms=3, label="força que instabiliza W·sen α")
    a1.plot(x, [f["S"] for f in ff], color=EF.VERDE, marker="s", ms=3, label="resistência (c'b + (W − ub) tan φ')/mα")
    a1.axhline(0, color=EF.PRETO, lw=0.6)
    a1.set_ylabel("força por fatia (kN/m)")
    a1.legend(fontsize=7)
    a1.grid(True)
    FS = item["manual"]["FS"]
    a1.set_title(f"Forças nas fatias da superfície crítica (Bishop simplificado, FS = {br(FS, 3)}): "
                 f"Σ resistência / Σ instabilizante = {br(sum(f['S'] for f in ff), 0)} / {br(sum(f['T'] for f in ff), 0)}",
                 fontsize=8)
    a2.plot(x, [f["u"] for f in ff], color=EF.AZUL, marker="v", ms=3, label="poropressão u")
    a2.plot(x, [f["sigma_ef"] for f in ff], color=EF.CORES[3], marker="^", ms=3, label="tensão normal efetiva σ'")
    a2.set_ylabel("kPa")
    a2.set_xlabel("x da fatia (m)")
    a2.grid(True)
    ax3 = a2.twinx()
    ax3.plot(x, [f["alfa"] for f in ff], color=EF.CINZA, ls=":", label="inclinação da base α")
    ax3.set_ylabel("α (°)")
    h1, l1 = a2.get_legend_handles_labels()
    h2, l2 = ax3.get_legend_handles_labels()
    a2.legend(h1 + h2, l1 + l2, fontsize=7)
    return _salvar(fig, arq)


# ---------------------------------------------------------------------- programa
def grafico_metodos(h, arq):
    """FS por método e por busca (Slide)."""
    plt = EF.plt()
    linhas = [l for l in h["res"].get("fs_metodos", [])]
    if not linhas:
        return None
    buscas = sorted({l[0] for l in linhas})
    metodos = list(dict.fromkeys(l[1] for l in linhas))
    fig, ax = plt.subplots(figsize=(8, 3.8))
    larg = 0.8 / len(buscas)
    for k, bu in enumerate(buscas):
        d = {l[1]: l[2] for l in linhas if l[0] == bu}
        xs = [i + k * larg for i, m in enumerate(metodos) if m in d]
        ax.bar(xs, [d[m] for m in metodos if m in d], width=larg, label=f"busca {bu}", color=EF.CORES[k])
    ax.axhline(h["fs_min"], color=EF.VERMELHO, ls="--", lw=1, label=f"FS mínimo = {br(h['fs_min'], 2)}")
    ax.set_xticks([i + larg * (len(buscas) - 1) / 2 for i in range(len(metodos))])
    ax.set_xticklabels(metodos, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("FS")
    lo = min(l[2] for l in linhas)
    ax.set_ylim(max(0, min(lo, h["fs_min"]) - 0.2), None)
    ax.grid(True, axis="y")
    ax.legend(fontsize=7)
    ax.set_title("FS por método de equilíbrio limite (Slide)", fontsize=9)
    return _salvar(fig, arq)


def graficos_plaxis(h, arq_base):
    plt = EF.plt()
    out = []
    r = h["res"]
    c = r.get("curva")
    if c:
        fig, ax = plt.subplots(figsize=(4.5, 4.5))
        ax.plot(c["utot_mm"], c["y"], color=EF.CORES[0], marker="o", ms=2)
        ax.set_xlabel("|u| total na face (mm)")
        ax.set_ylabel("cota y (m)")
        ax.grid(True)
        ax.set_title(f"Deslocamento da face na geometria final ({h.get('variante')})", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_face.png"), "Deslocamento total ao longo da face (PLAXIS 2D)."))
    fases = r.get("fases_crista") or []
    if fases:
        fig, ax = plt.subplots(figsize=(7, 3.5))
        for k, (nome, xs, uy) in enumerate(fases):
            ax.plot(xs, [-u * 1000 for u in uy], color=EF.CORES[k % len(EF.CORES)], ls=EF.LINHAS[k % 6], label=nome)
        ax.set_xlabel("x (m), a partir do pé")
        ax.set_ylabel("recalque (mm, + para baixo)")
        ax.grid(True)
        ax.legend(fontsize=7)
        ax.set_title("Recalque do terreno atrás da crista, por fase", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_recalque.png"), "Recalque da superfície atrás da crista (PLAXIS 2D)."))
    cm = r.get("curva_msf")
    if cm and cm.get("msf"):
        fig, ax = plt.subplots(figsize=(5.5, 3.5))
        ax.plot(cm["u_mm"], cm["msf"], color=EF.CORES[1], marker=".")
        ax.axhline(h["fs_min"], color=EF.VERMELHO, ls="--", lw=1, label="FS mínimo")
        ax.set_xlabel("|u| no ponto de controle (mm)")
        ax.set_ylabel("ΣMsf")
        ax.grid(True)
        ax.legend(fontsize=7)
        ax.set_title("Curva ΣMsf × deslocamento (Safety)", fontsize=8)
        out.append((_salvar(fig, f"{arq_base}_msf.png"), "Curva ΣMsf × deslocamento da fase Safety (PLAXIS 2D)."))
    return out


def figuras_alternativa(p, fs_min, item, res, pasta, prefixo="alt"):
    pasta = Path(pasta)
    out = []
    pr = [h for h in res if h.get("principal", True)] or res
    a = secao(p, item, pr, pasta / f"{prefixo}_secao.png", item["descricao"])
    out.append((a, "Seção do talude em escala: camadas, NA, sobrecarga e superfícies críticas."))
    if item["manual"]["lem"].get("fatias"):
        out.append((grafico_fatias(item, pasta / f"{prefixo}_fatias.png"),
                    "Forças, poropressão e tensão normal efetiva nas fatias da superfície crítica (cálculo manual)."))
    for h in res:
        h = dict(h, fs_min=fs_min)
        if h["res"].get("fs_metodos"):
            arq = grafico_metodos(h, pasta / f"{prefixo}_{h['variante']}_metodos.png")
            if arq:
                out.append((arq, "FS por método e por busca no Slide."))
        if h["res"].get("curva") or h["res"].get("curva_msf") or h["res"].get("fases_crista"):
            out += graficos_plaxis(h, str(pasta / f"{prefixo}_{h['variante']}"))
    return out


# ---------------------------------------------------------------------- gerais
def graficos_gerais(p, fs_min, itens, analisadas, por_id, pasta):
    plt = EF.plt()
    pasta = Path(pasta)
    out = []
    prog = {}
    for h in analisadas:
        if h.get("principal", True) and h["v"]["FS"]:
            prog[h["id_alt"]] = h["v"]["FS"]
    todos = {x["alt"]["id"]: x for x in itens}
    todos.update({k: v for k, v in por_id.items()})
    lista = list(todos.values())
    # FS × parâmetro variado
    for chave, rot, un in (("n", "n (face 1V:nH)", ""), ("hb", "altura máxima entre bermas h_máx", " (m)"),
                           ("b", "largura da berma b", " (m)")):
        vals = sorted({x["alt"][chave] for x in lista})
        if len(vals) < 2:
            continue
        outras = [k for k in ("n", "hb", "b") if k != chave]
        grupos = {}
        for x in lista:
            if chave == "b" and x["geo"]["perfil"]["m"] == 1:
                continue
            grupos.setdefault(tuple(x["alt"][k] for k in outras), []).append(x)
        fig, ax = plt.subplots(figsize=(6.5, 4))
        k = 0
        for gk, xs in sorted(grupos.items()):
            xs = sorted(xs, key=lambda x: x["alt"][chave])
            if len(xs) < 2:
                continue
            nome = ", ".join(f"{o} = {br(v, 2)}" for o, v in zip(outras, gk))
            cor = EF.CORES[k % len(EF.CORES)]
            ax.plot([x["alt"][chave] for x in xs], [x["manual"]["FS"] for x in xs], color=cor, ls="--",
                    marker=EF.MARCAS[k % 6], ms=4, mfc="white", label=f"manual: {nome}")
            pp = [(x["alt"][chave], prog[x["alt"]["id"]]) for x in xs if x["alt"]["id"] in prog]
            if pp:
                ax.plot(*zip(*pp), color=cor, ls="-", marker=EF.MARCAS[k % 6], ms=5, label=f"programa: {nome}")
            k += 1
        if k == 0:
            plt.close(fig)
            continue
        ax.axhline(fs_min, color=EF.VERMELHO, lw=1, ls=":", label=f"FS mínimo = {br(fs_min, 2)}")
        ax.set_xlabel(rot + un)
        ax.set_ylabel("FS")
        ax.grid(True)
        ax.legend(fontsize=6, ncol=2)
        ax.set_title(f"Variação do FS com {rot}", fontsize=9)
        out.append((_salvar(fig, pasta / f"geral_FS_x_{chave}.png"),
                    f"Variação do FS com {rot}: tracejado = cálculo manual (Bishop); cheio = programa."))
    # custo × FS
    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    from .alternativas import pareto
    ax.scatter([x["manual"]["custo"]["total"] for x in lista], [x["manual"]["FS"] or 0 for x in lista], s=14,
               color=EF.CINZA, label="triagem (Bishop)")
    fr = pareto(lista)
    ax.plot([x["manual"]["custo"]["total"] for x in fr], [x["manual"]["FS"] for x in fr], color=EF.CINZA_ESC, lw=0.8,
            label="fronteira de Pareto (triagem)")
    pp = [(todos[i]["manual"]["custo"]["total"], fs) for i, fs in prog.items() if i in todos]
    if pp:
        ax.scatter(*zip(*pp), s=30, marker="s", color=EF.CORES[0], label="programa")
    ax.axhline(fs_min, color=EF.VERMELHO, lw=1, ls=":", label="FS mínimo")
    ax.set_xlabel("custo (R$/m de talude)")
    ax.set_ylabel("FS")
    ax.grid(True)
    ax.legend(fontsize=7)
    ax.set_title("Custo × FS de todas as geometrias", fontsize=9)
    out.append((_salvar(fig, pasta / "geral_custo_x_FS.png"), "Custo × FS de todas as geometrias."))
    return out
