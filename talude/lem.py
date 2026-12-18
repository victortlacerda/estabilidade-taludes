"""Cálculo manual (triagem): Bishop simplificado em superfícies circulares, com busca por grelha de centros.

Para cada centro (xc, yc) da grelha, testa `raios` raios, do círculo que apenas toca o terreno até o que toca o
fundo do modelo, mais o círculo que passa pelo pé. Cada círculo é dividido em `fatias` fatias de mesma largura
entre a saída (à esquerda) e a entrada (à direita). Depois refina em volta do melhor centro (grelha 10 × 10 de
uma célula para cada lado, com o dobro de raios).

Em cada fatia: peso W = b · Σ γ·espessura (γ natural acima do NA e γ saturado abaixo) + sobrecarga q·b;
poropressão na base u = γw · (y_NA − y_base) ≥ 0 (altura vertical, Hu = 1, como o Slide com Water Table);
c' e φ' da camada onde está o meio da base. Bishop simplificado:

    FS = Σ [c'·b + (W − u·b)·tan φ'] / m_α  /  Σ W·sen α,     m_α = cos α + sen α · tan φ' / FS

com α = asen((x − xc) / R) (positivo do lado da crista). Iterado até |ΔFS| < 1e-4. Superfície inválida: m_α ≤ 0,2
em alguma fatia (critério de Whitman e Bailey, 1967), círculo fora do modelo ou mais raso que a profundidade
mínima.
"""
from __future__ import annotations

import math

import numpy as np

MALPHA_MIN = 0.2


def grelha(p, g):
    """(x1, y1, x2, y2, nx, ny) da grelha de centros, em coordenadas do modelo."""
    H, L = g["H"], g["L"]
    if p.get("grelha_modo", "regra do app") == "personalizada":
        n = int(p["grelha_n"])
        return (p["grelha_x1_H"] * H, p["grelha_y1_H"] * H, L + p["grelha_x2_H"] * H, p["grelha_y2_H"] * H, n, n)
    return (-1.5 * H, 0.0, L + 0.5 * H, 2.0 * H, 20, 20)


class Bishop:
    def __init__(self, g, fatias=25, prof_min=1.0):
        self.g = g
        self.nf = int(fatias)
        self.prof_min = prof_min
        t = np.array(g["terreno"], float)
        self.tx, self.ty = t[:, 0], t[:, 1]
        na = g.get("nivel_agua")
        self.na = (np.array([x for x, _ in na]), np.array([y for _, y in na])) if na else None
        self.cams = g["camadas"]
        self.gw = g["gamma_w"]
        xmin, ymin, xmax, _ = g["contorno"]
        self.lim = (xmin, ymin, xmax)
        self.sob = g.get("sobrecarga")
        self.xs = np.linspace(xmin, xmax, 1201)
        self.gs = np.interp(self.xs, self.tx, self.ty)

    def terreno(self, x):
        return np.interp(x, self.tx, self.ty)

    def y_na(self, x):
        if self.na is None:
            return np.full_like(np.asarray(x, float), -1e9)
        return np.interp(x, *self.na)

    # ------------------------------------------------------------------ um círculo
    def limites(self, xc, yc, R):
        """(x_saída, x_entrada) do trecho em que o arco fica abaixo do terreno (o de maior área), ou None."""
        dx = self.xs - xc
        dentro = np.abs(dx) < R
        if not dentro.any():
            return None
        arco = np.where(dentro, yc - np.sqrt(np.maximum(R * R - dx * dx, 0)), np.inf)
        d = self.gs - arco
        pos = d > 1e-9
        if not pos.any():
            return None
        # trechos contíguos com d > 0
        idx = np.flatnonzero(np.diff(np.r_[0, pos.astype(int), 0]))
        melhor, area = None, 0.0
        for a, b in zip(idx[::2], idx[1::2]):
            ar = float(np.sum(d[a:b]))
            if ar > area:
                melhor, area = (a, b - 1), ar
        a, b = melhor
        if a == 0 or b == len(self.xs) - 1:
            return None           # sai pelo contorno lateral
        x1 = self._raiz(xc, yc, R, a - 1, a)
        x2 = self._raiz(xc, yc, R, b, b + 1)
        return x1, x2

    def _raiz(self, xc, yc, R, i, j):
        xa, xb = self.xs[i], self.xs[j]
        f = lambda x: float(self.terreno(x) - (yc - math.sqrt(max(R * R - (x - xc) ** 2, 0.0))))
        fa, fb = f(xa), f(xb)
        if abs(xa - xc) >= R:
            xa = xc - R + 1e-9 if xa < xc else xa
        for _ in range(40):
            xm = 0.5 * (xa + xb)
            fm = f(xm)
            if (fm > 0) == (fb > 0):
                xb, fb = xm, fm
            else:
                xa, fa = xm, fm
        return 0.5 * (xa + xb)

    def fatias(self, xc, yc, R, x1, x2):
        n = self.nf
        b = (x2 - x1) / n
        xm = x1 + (np.arange(n) + 0.5) * b
        yb = yc - np.sqrt(np.maximum(R * R - (xm - xc) ** 2, 0))
        yt = self.terreno(xm)
        ywa = self.y_na(xm)
        W = np.zeros(n)
        c = np.zeros(n)
        tphi = np.zeros(n)
        for cm in self.cams:
            top, bot = cm["y_topo"], cm["y_base"]
            sup = np.minimum(yt, top)
            inf = np.maximum(yb, bot)
            esp = np.clip(sup - inf, 0, None)
            sat = np.clip(np.minimum(sup, ywa) - inf, 0, None)
            sat = np.minimum(sat, esp)
            W += b * (cm["gamma"] * (esp - sat) + cm["gamma_sat"] * sat)
            na_base = (yb <= top + 1e-9) & (yb > bot - 1e-9)
            c = np.where(na_base, cm["c"], c)
            tphi = np.where(na_base, math.tan(math.radians(cm["phi"])), tphi)
        Q = np.zeros(n)
        if self.sob:
            a = np.clip(np.minimum(xm + b / 2, self.sob["x2"]) - np.maximum(xm - b / 2, self.sob["x1"]), 0, None)
            Q = self.sob["q"] * a
        u = self.gw * np.clip(ywa - yb, 0, None)
        alfa = np.arcsin(np.clip((xm - xc) / R, -1, 1))
        return {"b": b, "x": xm, "yb": yb, "yt": yt, "W": W, "Q": Q, "u": u, "c": c, "tphi": tphi, "alfa": alfa}

    def fs(self, f):
        Wt = f["W"] + f["Q"]
        mov = float(np.sum(Wt * np.sin(f["alfa"])))
        if mov <= 1e-6:
            return None
        F = 1.0
        for _ in range(100):
            ma = np.cos(f["alfa"]) + np.sin(f["alfa"]) * f["tphi"] / F
            if np.any(ma <= MALPHA_MIN):
                return None
            res = float(np.sum((f["c"] * f["b"] + (Wt - f["u"] * f["b"]) * f["tphi"]) / ma))
            novo = res / mov
            if novo <= 0:
                return None
            if abs(novo - F) < 1e-4:
                return novo
            F = novo
        return F

    def circulo(self, xc, yc, R, detalhe=False):
        lim = self.limites(xc, yc, R)
        if lim is None:
            return None
        x1, x2 = lim
        if x2 - x1 < 0.3 or yc - R < self.lim[1] - 1e-6:
            return None
        f = self.fatias(xc, yc, R, x1, x2)
        if float(np.max(f["yt"] - f["yb"])) < self.prof_min:
            return None
        F = self.fs(f)
        if F is None:
            return None
        out = {"FS": F, "xc": xc, "yc": yc, "R": R, "x1": x1, "x2": x2}
        if detalhe:
            out["fatias"] = f
        return out

    # ------------------------------------------------------------------ busca
    def raios(self, xc, yc, nr):
        pts = np.column_stack([self.tx, self.ty])
        dmin = min(_dist_seg((xc, yc), pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        rmax = yc - self.lim[1]
        if rmax <= dmin:
            return []
        rs = list(np.linspace(dmin, rmax, nr + 1)[1:])
        rs.append(math.hypot(xc - self.g["perfil"]["pts"][0][0], yc - self.g["perfil"]["pts"][0][1]))
        return [r for r in rs if dmin < r <= rmax + 1e-9]

    def buscar(self, gr, nr):
        x1, y1, x2, y2, nx, ny = gr
        melhor, validos, total = None, 0, 0
        for xc in np.linspace(x1, x2, nx + 1):
            for yc in np.linspace(y1, y2, ny + 1):
                for R in self.raios(xc, yc, nr):
                    total += 1
                    r = self.circulo(float(xc), float(yc), float(R))
                    if r:
                        validos += 1
                        if melhor is None or r["FS"] < melhor["FS"]:
                            melhor = r
        return melhor, validos, total


def _dist_seg(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(ax + t * dx - p[0], ay + t * dy - p[1])


def analisar(p, g):
    """FS mínimo de Bishop simplificado da geometria g (grelha + refinamento). Devolve o resultado com a superfície
    crítica, as fatias, contadores e avisos."""
    bp = Bishop(g, p["fatias"], p["prof_min"])
    gr = grelha(p, g)
    melhor, val, tot = bp.buscar(gr, int(p["raios"]))
    avisos = []
    if melhor is None:
        return {"FS": None, "avisos": ["nenhuma superfície circular válida na grelha"], "validos": val, "total": tot,
                "grelha": gr}
    x1, y1, x2, y2, nx, ny = gr
    dx, dy = (x2 - x1) / nx, (y2 - y1) / ny
    borda = (abs(melhor["xc"] - x1) < 1e-6 or abs(melhor["xc"] - x2) < 1e-6 or abs(melhor["yc"] - y1) < 1e-6
             or abs(melhor["yc"] - y2) < 1e-6)
    fino = (melhor["xc"] - dx, melhor["yc"] - dy, melhor["xc"] + dx, melhor["yc"] + dy, 10, 10)
    m2, v2, t2 = bp.buscar(fino, 2 * int(p["raios"]))
    refinou = m2 is not None and m2["FS"] < melhor["FS"]
    if refinou:
        melhor = m2
    if borda:
        avisos.append("centro crítico na borda da grelha: amplie a grelha (seção 8)")
    xmin, ymin, xmax, _ = g["contorno"]
    if melhor["yc"] - melhor["R"] < ymin + 0.02 * g["H"]:
        avisos.append("o círculo crítico chega ao fundo do modelo: aprofunde o contorno (seção 11)")
    det = bp.circulo(melhor["xc"], melhor["yc"], melhor["R"], detalhe=True)
    f = det["fatias"]
    arco = [(float(x), float(melhor["yc"] - math.sqrt(max(melhor["R"] ** 2 - (x - melhor["xc"]) ** 2, 0))))
            for x in np.linspace(det["x1"], det["x2"], 41)]
    return {"FS": det["FS"], "xc": det["xc"], "yc": det["yc"], "R": det["R"], "x1": det["x1"], "x2": det["x2"],
            "superficie": arco, "validos": val + v2, "total": tot + t2, "grelha": gr, "grelha_fina": fino,
            "refinou": refinou, "avisos": avisos,
            "fatias": {k: (v.tolist() if hasattr(v, "tolist") else v) for k, v in f.items()}}
