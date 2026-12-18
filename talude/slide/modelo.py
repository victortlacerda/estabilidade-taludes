"""Monta o modelo do Slide 6.0 (.slim) de uma geometria de talude (sem suportes).

Geometria, células, NA, cargas, métodos e busca: módulo 03 do slide2-automacao (planilha_para_slim.py, v0.4,
validado no Slide). Cálculo pelo aslidew.exe (calcular_lote.py). Cada valor gravado é lido de volta e conferido
(registro.py). Mesmo formato já validado no Slide 6.0 real pelo app da cortina atirantada.
"""
from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

from .. import geometria as G
from .. import lem
from .registro import ErroModelo, Registro

AQUI = Path(__file__).resolve().parent
BASE_SLIM = AQUI / "vazio.slim"


def _carregar(nome, arquivo):
    if nome in sys.modules:
        return sys.modules[nome]
    spec = importlib.util.spec_from_file_location(nome, AQUI / arquivo)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[nome] = mod
    spec.loader.exec_module(mod)
    return mod


P = _carregar("s2_planilha_talude", "planilha_para_slim.py")
C = _carregar("s2_lote_talude", "calcular_lote.py")

CORES = ["#BCDEBB", "#FFCE9D", "#C0C0C0", "#C6D9F1", "#F2DCDB", "#E4DFEC", "#DDD9C3", "#FDE9D9"]
METODOS = ["bishop", "janbu", "janbu_corrigido", "spencer", "gle", "fellenius", "corps1", "corps2", "lowe"]
METODOS_PEDIDOS = ["spencer", "gle/morgenstern-price", "bishop simplified", "janbu simplified", "janbu corrected"]
METODOS_RIGOROSOS = ["spencer", "gle/morgenstern-price"]
BUSCAS = {
    "circular": {"tipo": "circular", "metodo": "grid", "bloco": "grid search"},
    "nao_circular": {"tipo": "nao_circular", "metodo": "path", "otimizar": True, "bloco": "path search"},
}


def montar_caso(p, item, ident):
    g = item.get("geo") or G.caso(p, item["alt"])
    cams = [dict(c, slot=k + 1, cor=CORES[k % len(CORES)]) for k, c in enumerate(g["camadas"])]
    return {"id": ident, "descricao": item.get("descricao", ""), "H": g["H"], "L": g["L"], "contorno": g["contorno"],
            "terreno": g["terreno"], "perfil": g["perfil"], "camadas": cams, "nivel_agua": g["nivel_agua"],
            "sobrecarga": g["sobrecarga"], "gamma_w": g["gamma_w"], "prof_min": p["prof_min"], "fatias": int(p["fatias"]),
            "raios": int(p["raios"]), "grelha": lem.grelha(p, g)}


def regioes(caso):
    g = {"contorno": caso["contorno"], "terreno": caso["terreno"], "camadas": caso["camadas"]}
    return [{"material": r["material"], "aneis": {0: r["pts"]}} for r in G.regioes(g)]


def materiais(caso):
    return {c["chave"]: {"slot": c["slot"], "c": c["c"], "phi": c["phi"], "gamma": c["gamma"],
                         "gamma_sat": c["gamma_sat"], "cor": c["cor"], "nome": c["nome"]} for c in caso["camadas"]}


def _na_indices(geo, pontos, caso, reg):
    idx = []
    for p in pontos:
        k = P.chave(p)
        if k in geo["vertices"]:
            idx.append(geo["vertices"].index(k) + 1)
        else:
            geo["vertices"].append(k)
            idx.append(len(geo["vertices"]))
    xs = [geo["vertices"][i - 1][0] for i in (idx[0], idx[-1])]
    if abs(xs[0] - caso["contorno"][0]) > 1e-6 or abs(xs[1] - caso["contorno"][2]) > 1e-6:
        reg.erro("o NA não começa e termina nas bordas do modelo")
    return idx


def _cargas(geo, sob):
    if not sob:
        return [], []
    ter = geo["terreno_pts"]
    cortes = [sob["x1"]] + sorted(x for x, y in ter if abs(y) < 1e-9 and sob["x1"] + 1e-9 < x < sob["x2"] - 1e-9)
    cortes.append(sob["x2"])
    forcas = [{"tipo": 0, "x1": a, "y1": 0.0, "x2": b, "y2": 0.0, "ang": 270.0, "q": sob["q"]} for a, b in zip(cortes, cortes[1:])]
    return forcas, [{"ini": 0, "fim": len(forcas) - 1, "q": sob["q"]}]


def _sat(sli, mats, reg):
    """Saturated Unit Weight (peso abaixo do NA) em cada material: 'uwbwt: γsat' logo depois de 'uw:' (token lido pelo
    aslidew.exe do Slide 6.0; conferido variando γsat e vendo o FS mudar)."""
    def troca(m):
        k = int(m.group(1))
        mt = next((x for x in mats.values() if x["slot"] == k), None)
        if not mt:
            return m.group(0)
        linha = re.sub(r"\s*uwbwt: \S+", "", m.group(0))
        return linha.replace(f"uw: {P.fmt(mt['gamma'])}", f"uw: {P.fmt(mt['gamma'])} uwbwt: {P.fmt(mt['gamma_sat'])}", 1)
    return re.sub(r"(?m)^  soil(\d+) = type:.*$", troca, sli)


def gerar(caso, busca_nome, destino, reg: Registro | None = None, sat=True):
    reg = reg or Registro(caso["id"])
    busca = BUSCAS[busca_nome]
    regs = regioes(caso)
    if caso["nivel_agua"]:
        for p in (caso["nivel_agua"][0], caso["nivel_agua"][-1]):
            P.inserir_ponto_nos_aneis(regs, p)
    mats = materiais(caso)
    sec = {"regioes": {k: r for k, r in enumerate(regs, 1)}, "na": [], "cargas": [], "cota_real": None}
    geo = reg.tentar("geometria (slide2-automacao montar_secao)",
                     lambda: P.montar_secao(sec, {k: dict(v) for k, v in mats.items()}, "right to left"))
    for a in geo["avisos"]:
        reg.aviso(a)
    geo["na"] = _na_indices(geo, caso["nivel_agua"], caso, reg) if caso["nivel_agua"] else []
    geo["forcas"], geo["grupos"] = _cargas(geo, caso["sobrecarga"])
    g = caso["grelha"]
    geo["grelha"] = (g[0], g[1], g[2], g[3], int(g[4]), int(g[5])) if busca["metodo"] == "grid" else None
    base_sli = C.membros(BASE_SLIM)[".sli"]
    sli = reg.tentar("gerar_sli (slide2-automacao)",
                     lambda: P.gerar_sli(base_sli, geo, mats, METODOS, {"tipo": busca["tipo"], "metodo": busca["metodo"]}))
    # γw, fatias e raios
    sli = reg.definir(sli, "Unit Weight of Water (gammaw)", r"(?m)(^\s*gammaw: )\S+()", P.fmt(caso["gamma_w"]),
                      ler=lambda t: re.search(r"(?m)^\s*gammaw: (\S+)", t).group(1))
    for bl in ("noncircular analysis", "circular analysis"):
        sli = reg.definir(sli, f"{bl}: slices", rf"(?m)(^{bl}:\n  slices: )\d+()", str(caso["fatias"]),
                          ler=lambda t, bl=bl: re.search(rf"(?m)^{bl}:\n  slices: (\d+)", t).group(1))
    sli = reg.definir(sli, "grid search: rinc (Radius Increment)", r"(?m)(^grid search:\n  rinc: )\d+()",
                      str(caso["raios"]), ler=lambda t: re.search(r"(?m)^grid search:\n  rinc: (\d+)", t).group(1))
    if sat:
        sli = _sat(sli, mats, reg)
    # profundidade mínima (Minimum Depth) no bloco da busca
    bloco = busca["bloco"]
    if caso["prof_min"] > 0:
        sli, n = re.subn(rf"(?m)^({re.escape(bloco)}:\n  [^\n]*\n)",
                         lambda m: m.group(1) + f"  depth: {P.fmt(caso['prof_min'])}\n", sli, count=1)
        if n != 1:
            raise ErroModelo(f"bloco '{bloco}' não encontrado para a profundidade mínima")
        lido = re.search(rf"(?m)^{re.escape(bloco)}:\n(?:  .*\n)*?  depth: (\S+)", sli)
        reg.conferir(f"{bloco}: Minimum Depth (m)", caso["prof_min"], float(lido.group(1)) if lido else None)
    if busca.get("otimizar"):
        sli = reg.definir(sli, "path search: optimize", r"(?m)(^path search:\n(?:  .*\n)*?  optimize: )\d+(\n)", 1,
                          ler=lambda t: int(re.search(r"(?m)^path search:\n(?:  .*\n)*?  optimize: (\d+)", t).group(1)))
    # leitura de volta
    modelo = C.ler_modelo(sli)
    reg.conferir("direção", "right to left", modelo["direcao"])
    reg.conferir("busca: mode", 0 if busca["tipo"] == "circular" else 1, modelo["modo"])
    codigo = dict((k, c) for k, _, c in P.BUSCAS[busca["tipo"]])[busca["metodo"]]
    reg.conferir("busca: código", codigo, modelo["busca"])
    if geo["grelha"]:
        gl = geo["grelha"]
        reg.conferir("grelha de centros", (min(gl[0], gl[2]), min(gl[1], gl[3]), max(gl[0], gl[2]), max(gl[1], gl[3]),
                                           gl[4], gl[5]), modelo["grelhas"][0] if modelo["grelhas"] else None)
    mask = sum(v for k, _, v in P.METODOS if k in METODOS)
    reg.conferir("métodos (máscara)", mask, int(C._campo(sli, "methods")))
    for k, m in mats.items():
        lin = re.search(rf"(?m)^  soil{m['slot']} = .*$", sli).group(0)
        lido = {c: float(re.search(rf"\b{c}:\s*(\S+)", lin).group(1)) for c in ("c", "phi", "uw")}
        reg.conferir(f"material {m['nome']}", {"c": m["c"], "phi": m["phi"], "uw": m["gamma"]}, lido)
        if sat:
            uwb = re.search(r"\buwbwt:\s*(\S+)", lin)
            reg.conferir(f"material {m['nome']}: Saturated Unit Weight", m["gamma_sat"], float(uwb.group(1)) if uwb else None)
    lidos = {P.chave(q) for q in modelo["terreno"]}
    reg.conferir("terreno: pontos do perfil presentes no Slope", [True] * len(caso["terreno"]),
                 [P.chave(q) in lidos for q in caso["terreno"]])
    if caso["nivel_agua"]:
        reg.conferir("NA (nº de pontos)", len(caso["nivel_agua"]), len(modelo["na"]))
    if caso["sobrecarga"]:
        q_lido = [float(x) for x in re.findall(r"(?m)^\s*\d+ type: 0 .*? load: (\S+)", C._bloco(sli, "forces"))]
        reg.conferir("sobrecarga (kPa por trecho)", [caso["sobrecarga"]["q"]] * len(geo["forcas"]), q_lido)
    if reg.info["erros"]:
        raise ErroModelo("leitura de volta não confere: " + "; ".join(reg.info["erros"][:5]))
    P.gravar_slim(BASE_SLIM, Path(destino), sli)
    reg.info["aplicado"]["arquivo"] = str(destino)
    return reg
