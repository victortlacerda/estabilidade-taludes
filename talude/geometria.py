"""Geometria de uma alternativa de talude: perfil (faces e bermas), terreno, NA, camadas, contorno do modelo,
regiões (para o Slide e o PLAXIS) e quantidades para o custo.

Convenções (iguais às de entrada.py): pé em (0, −H), crista em (L, 0), plataforma do pé em y = −H para x < 0,
terreno de cima em y = 0 para x > L. Camadas horizontais com profundidade z a partir da cota da crista.
"""
from __future__ import annotations

import math

from .entrada import CORTE, br


def trechos(H, hb):
    """Número de trechos m e altura de cada um h = H / m (hb = 0: um trecho só, sem bermas)."""
    m = 1 if hb <= 0 else max(1, math.ceil(H / hb - 1e-9))
    return m, H / m


def perfil(H, n, hb, b):
    """Pontos do perfil do pé à crista. Cada trecho sobe h com projeção n·h; entre trechos, berma horizontal b."""
    m, h = trechos(H, hb)
    if m == 1:
        b = 0.0
    pts = [(0.0, -H)]
    x, y = 0.0, -H
    bermas = []
    for i in range(m):
        x, y = x + n * h, y + h
        pts.append((round(x, 6), round(y, 6)))
        if i < m - 1:
            bermas.append((round(x, 6), round(y, 6), round(x + b, 6)))
            x += b
            pts.append((round(x, 6), round(y, 6)))
    L = x
    return {"pts": pts, "m": m, "h": h, "n": n, "b": b, "L": L, "bermas": bermas,
            "beta_face": math.degrees(math.atan(1 / n)), "beta_medio": math.degrees(math.atan(H / L)) if L > 0 else 90.0}


def caso(p, alt):
    """Tudo o que o cálculo manual, o Slide e o PLAXIS precisam de uma geometria."""
    H = p["H"]
    pf = perfil(H, alt["n"], alt["hb"], alt["b"])
    L = pf["L"]
    xmin = round(-p["k_frente"] * H, 3)
    xmax = round(L + p["k_tras"] * H, 3)
    ymin = round(-(H + p["k_fundo"] * H), 3)
    terreno = [(xmin, -H)] + pf["pts"] + [(xmax, 0.0)]
    cams, z = [], 0.0
    for i, cm in enumerate(p["camadas"]):
        cams.append({"chave": f"C{i + 1}", "i": i, "nome": cm["nome"], "y_topo": -z, "y_base": -(z + cm["espessura"]),
                     "c": cm["c"], "phi": cm["phi"], "gamma": cm["gamma"], "gamma_sat": cm["gamma_sat"]})
        z += cm["espessura"]
    cams = [c for c in cams if c["y_topo"] > ymin + 1e-6]
    cams[-1]["y_base"] = ymin
    na = nivel_agua(p, terreno, L) if p.get("na_modo") == "com NA" else None
    if na and max(y for _, y in na) < ymin + 1e-6:
        na = None
    sob = None
    if p["q"] > 0 and L + p["q_x1"] < xmax - 1e-6:
        sob = {"x1": round(L + p["q_x1"], 6), "x2": round(min(L + p["q_x2"], xmax), 6), "q": p["q"]}
    return {"H": H, "perfil": pf, "L": L, "contorno": (xmin, ymin, xmax, 0.0), "terreno": terreno,
            "camadas": cams, "nivel_agua": na, "sobrecarga": sob, "gamma_w": p["gamma_w"],
            "corte": p.get("origem") == CORTE}


def _y_em(pol, x):
    for (x0, y0), (x1, y1) in zip(pol, pol[1:]):
        if x0 - 1e-9 <= x <= x1 + 1e-9:
            return y0 if x1 - x0 < 1e-12 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return pol[0][1] if x < pol[0][0] else pol[-1][1]


def nivel_agua(p, terreno, L):
    """NA: horizontal na plataforma (−H − z_pé) até o pé, reta até a crista (−z_crista), horizontal atrás.
    Onde a reta ficaria acima do terreno, o NA segue o terreno. Devolve a polilinha (x crescente)."""
    H = p["H"]
    xmin, xmax = terreno[0][0], terreno[-1][0]
    reta = [(xmin, -(H + p["zw_pe"])), (0.0, -(H + p["zw_pe"])), (L, -p["zw_crista"]), (xmax, -p["zw_crista"])]
    xs = sorted({round(x, 9) for x, _ in reta + terreno if xmin - 1e-9 <= x <= xmax + 1e-9})
    pts = []
    for xa, xb in zip(xs, xs[1:]):
        da = _y_em(reta, xa) - _y_em(terreno, xa)
        db = _y_em(reta, xb) - _y_em(terreno, xb)
        pts.append((xa, min(_y_em(reta, xa), _y_em(terreno, xa))))
        if da * db < -1e-12:       # cruza o terreno dentro do intervalo
            t = da / (da - db)
            xi = xa + t * (xb - xa)
            pts.append((xi, _y_em(terreno, xi)))
    pts.append((xs[-1], min(_y_em(reta, xs[-1]), _y_em(terreno, xs[-1]))))
    limpo = [pts[0]]
    for q in pts[1:]:      # tira pontos colineares e repetidos
        if abs(q[0] - limpo[-1][0]) < 1e-6:
            continue
        if len(limpo) >= 2:
            (x0, y0), (x1, y1) = limpo[-2], limpo[-1]
            if abs((y1 - y0) * (q[0] - x1) - (q[1] - y1) * (x1 - x0)) < 1e-9:
                limpo[-1] = q
                continue
        limpo.append(q)
    return [(round(x, 6), round(y, 6)) for x, y in limpo]


def quantidades(p, g):
    """Quantidades por metro de talude para o custo."""
    pf, H = g["perfil"], g["H"]
    pts = pf["pts"]
    # área escavada além do pé: entre o perfil e a cota da crista, de x = 0 a x = L
    poly = pts + [(0.0, 0.0)]
    area = abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2
    comp = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))
    return {"corte_m3": area if g["corte"] else 0.0, "area_corte": area, "protecao_m2": comp,
            "canaletas_m": float(pf["m"] - 1 + 2), "terreno_m2": pf["L"]}


def custo(p, g):
    q = quantidades(p, g)
    itens = []
    if g["corte"]:
        itens.append(["Escavação além do pé", q["corte_m3"], "m³/m", p["pr_escavacao_m3"]])
    itens += [["Proteção superficial (faces e bermas)", q["protecao_m2"], "m²/m", p["pr_protecao_m2"]],
              [f"Canaletas ({g['perfil']['m'] - 1} berma(s) + crista + pé)", q["canaletas_m"], "m/m", p["pr_canaleta_m"]],
              ["Ocupação de terreno (projeção horizontal)", q["terreno_m2"], "m²/m", p["pr_terreno_m2"]]]
    for it in itens:
        it.append(it[1] * it[3])
    return {"itens": itens, "total": sum(it[4] for it in itens), "quant": q}


def descrever(alt, g):
    pf = g["perfil"]
    txt = (f"1V:{br(alt['n'], 2)}H ({br(pf['beta_face'], 1)}°)"
           + (f", {pf['m']} trechos de {br(pf['h'], 2)} m com {pf['m'] - 1} berma(s) de {br(pf['b'], 1)} m"
              if pf["m"] > 1 else ", sem bermas")
           + f"; inclinação média {br(pf['beta_medio'], 1)}°, projeção L = {br(pf['L'], 2)} m")
    return txt


def regioes(g, cortes_y=(), incluir_escavado=False):
    """Polígonos sem sobreposição do domínio, cortados nas camadas (e nas cotas cortes_y, para as etapas de
    escavação do PLAXIS). Cada um: {material, pts, escavado (bool), etapa (índice da faixa escavada ou None)}.
    incluir_escavado=False: só o solo que fica (geometria final, Slide e PLAXIS 'natural')."""
    from shapely.geometry import LineString, Polygon, box
    from shapely.ops import polygonize, unary_union
    xmin, ymin, xmax, ymax = g["contorno"]
    solo = Polygon([(xmin, ymin)] + g["terreno"] + [(xmax, ymin)])
    dom = box(xmin, ymin, xmax, ymax) if incluir_escavado else solo
    linhas = [LineString(list(dom.exterior.coords))]
    linhas += [LineString([(xmin, c["y_base"]), (xmax, c["y_base"])]) for c in g["camadas"][:-1]]
    if incluir_escavado:
        linhas.append(LineString(g["terreno"]))
        linhas += [LineString([(xmin, y), (xmax, y)]) for y in cortes_y]
    saida = []
    for pol in polygonize(unary_union(linhas)):
        if pol.area < 1e-9 or not dom.buffer(1e-7).contains(pol):
            continue
        pt = pol.representative_point()
        mat = next((c["chave"] for c in g["camadas"] if pt.y > c["y_base"]), g["camadas"][-1]["chave"])
        esc = not solo.buffer(1e-7).contains(pol)
        etapa = None
        if esc:
            ys = sorted([ymax] + list(cortes_y), reverse=True)
            etapa = next((k for k in range(len(ys)) if pt.y > (ys[k + 1] if k + 1 < len(ys) else -1e9)), 0)
        pts = [(round(x, 9), round(y, 9)) for x, y in pol.exterior.coords[:-1]]
        saida.append({"material": mat, "pts": pts, "escavado": esc, "etapa": etapa})
    area = sum(Polygon(r["pts"]).area for r in saida)
    if abs(area - dom.area) > 1e-6 * dom.area:
        raise RuntimeError(f"as regiões não cobrem o domínio ({area:.4f} x {dom.area:.4f})")
    return saida
