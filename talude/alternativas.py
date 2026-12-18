"""Alternativas de talude: combinação das listas (n, hb, b), triagem pelo cálculo manual (Bishop simplificado),
seleção para o programa (fronteira de Pareto custo × FS), correção das reprovadas e ranking."""
from __future__ import annotations

import csv
import math

from . import geometria as G
from . import lem
from .entrada import br


def ident(alt):
    def f(v):
        return f"{v:g}".replace(".", "p")
    return f"n{f(alt['n'])}_hb{f(alt['hb'])}_b{f(alt['b'])}"


def avaliar(p, alt, fs_min):
    """Cálculo manual de uma geometria: Bishop simplificado com busca, custo e margem."""
    g = G.caso(p, alt)
    r = lem.analisar(p, g)
    c = G.custo(p, g)
    fs = r["FS"]
    man = {"FS": fs, "custo": c, "lem": r, "robustez": (fs or 0) / fs_min, "ok": bool(fs and fs >= fs_min),
           "motivos": [] if fs and fs >= fs_min else ["FS manual abaixo do mínimo" if fs else "sem superfície válida"],
           "avisos": r.get("avisos", [])}
    item = {"alt": dict(alt, id=ident(alt)), "geo": g, "manual": man}
    item["descricao"] = G.descrever(item["alt"], g)
    return item


def combinacoes(p, grade):
    """Todas as combinações distintas: sem bermas (1 trecho) a largura b não importa."""
    vistas, out = set(), []
    for n in grade["n"]:
        for hb in grade["hb"]:
            m, _ = G.trechos(p["H"], hb)
            for b in (grade["b"] if m > 1 else [0.0]):
                chave = (n, m, b)
                if chave in vistas:
                    continue
                vistas.add(chave)
                out.append({"n": n, "hb": hb if m > 1 else 0.0, "b": b})
    return out


def triagem(p, grade, fs_min, log=print, avanco=None):
    import time
    combs = combinacoes(p, grade)
    itens, t0 = [], time.time()
    for k, alt in enumerate(combs, 1):
        it = avaliar(p, alt, fs_min)
        itens.append(it)
        m = it["manual"]
        log(f"  {it['alt']['id']}: FS (Bishop) = {br(m['FS'], 3) if m['FS'] else '—'} | custo R$ {br(m['custo']['total'], 0)}/m"
            f" | {'fecha' if m['ok'] else 'não fecha'}")
        if avanco:
            avanco(k, len(combs), time.time() - t0)
    return itens, len(combs)


def pareto(itens):
    ordem = sorted(itens, key=lambda x: (x["manual"]["custo"]["total"], -x["manual"]["robustez"]))
    front, melhor = [], -1e9
    for x in ordem:
        if x["manual"]["robustez"] > melhor + 1e-9:
            front.append(x)
            melhor = x["manual"]["robustez"]
    return front


def selecionar(itens, n_max, ja=(), assinatura=None, faixa=0.9):
    """Escolhe até n_max geometrias para o programa: pontos da fronteira de Pareto (custo × FS) entre as que têm
    FS manual ≥ faixa · FS_min (o programa pode dar um pouco mais), começando pela mais barata e pela mais segura."""
    cand = [x for x in itens if x["alt"]["id"] not in ja and x["manual"]["robustez"] >= faixa]
    if not cand:
        cand = [x for x in itens if x["alt"]["id"] not in ja]
    if not cand:
        return []
    assinatura = assinatura or (lambda x: x["alt"]["id"])
    vistas = {assinatura(x) for x in itens if x["alt"]["id"] in ja}
    escolhidos = {}

    def pega(x):
        if x is None or x["alt"]["id"] in escolhidos or len(escolhidos) >= n_max:
            return
        s = assinatura(x)
        if s in vistas:
            return
        vistas.add(s)
        escolhidos[x["alt"]["id"]] = x

    front = pareto(cand)
    pega(front[0])
    pega(front[-1])
    # a mais barata que fecha no cálculo manual
    ok = sorted((x for x in cand if x["manual"]["ok"]), key=lambda x: x["manual"]["custo"]["total"])
    pega(ok[0] if ok else None)
    # com e sem bermas: pelo menos uma de cada família, se houver
    for fam in (True, False):
        f = pareto([x for x in cand if (x["geo"]["perfil"]["m"] > 1) == fam])
        if f:
            pega(min(f, key=lambda x: x["manual"]["custo"]["total"] / max(x["manual"]["robustez"], 1e-6)))
    resto = n_max - len(escolhidos)
    if resto >= len(front):
        for x in front:
            pega(x)
    elif resto > 0 and len(front) > 2:
        passo = max(len(front) / (resto + 1), 1)
        for k in range(1, resto + 1):
            pega(front[min(int(round(k * passo)), len(front) - 1)])
    for x in sorted(cand, key=lambda x: x["manual"]["custo"]["total"]):
        pega(x)
    return list(escolhidos.values())


def corrigir(p, item, FS, fs_min):
    """Reprovada no programa com FS < FS_min: r = FS_min / FS.
    (1) suaviza a face: n' = n · r arredondado para cima no passo de n (pelo menos um passo a mais);
    (2) com bermas, alarga as bermas até a projeção L' = L · r (mesma inclinação da face)."""
    if not FS or FS >= fs_min:
        return []
    r = fs_min / FS
    a, pf = item["alt"], item["geo"]["perfil"]
    passo = p["passo_n"]
    n2 = max(math.ceil(a["n"] * r / passo - 1e-9) * passo, a["n"] + passo)
    out = [avaliar(p, {"n": round(n2, 4), "hb": a["hb"], "b": a["b"]}, fs_min)]
    if pf["m"] > 1:
        L2 = pf["L"] * r
        b2 = (L2 - a["n"] * p["H"]) / (pf["m"] - 1)
        b2 = math.ceil(b2 * 2 - 1e-9) / 2          # múltiplo de 0,5 m
        if b2 > a["b"]:
            out.append(avaliar(p, {"n": a["n"], "hb": a["hb"], "b": b2}, fs_min))
    for x in out:
        x["corrigida_de"] = a["id"]
        x["razao"] = r
    return out


# ---------------------------------------------------------------------- ranking
def _aprovadas_distintas(linhas):
    vistas = {}
    for x in sorted((x for x in linhas if x.get("aprovado")), key=lambda x: (-(x["margem_min"] or 0), x["custo"])):
        vistas.setdefault(x.get("assinatura") or x["id_alt"], x)
    return list(vistas.values())


def _nota(ap):
    c0, c1 = min(x["custo"] for x in ap), max(x["custo"] for x in ap)
    m0, m1 = min(x["margem_min"] or 0 for x in ap), max(x["margem_min"] or 0 for x in ap)

    def nota(x):
        dc = (x["custo"] - c0) / (c1 - c0) if c1 > c0 else 0
        dm = (m1 - (x["margem_min"] or 0)) / (m1 - m0) if m1 > m0 else 0
        return math.hypot(dc, dm)
    return nota


def ranking(linhas):
    """Três escolhas diferentes entre as aprovadas: mais econômica (menor custo), mais conservadora (maior
    margem FS/FS_min, fora a econômica) e equilibrada (mais perto do ponto ideal custo × margem)."""
    ap = _aprovadas_distintas(linhas)
    if not ap:
        return {}
    nota = _nota(ap)
    econ = min(ap, key=lambda x: x["custo"])
    out = {"mais_economica": econ}
    resto = [x for x in ap if x is not econ]
    if resto:
        out["mais_conservadora"] = max(resto, key=lambda x: (x["margem_min"] or 0, -x["custo"]))
        resto = [x for x in resto if x is not out["mais_conservadora"]]
    if resto:
        out["equilibrada"] = min(resto, key=nota)
    return {k: v["id_alt"] for k, v in out.items()}


def gravar_csv(caminho, linhas, campos):
    with open(caminho, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=campos, delimiter=";", extrasaction="ignore")
        w.writeheader()
        for x in linhas:
            w.writerow({k: (f"{v:.3f}".replace(".", ",") if isinstance(v, float) else v) for k, v in x.items()})


def linha_triagem(item):
    a, m, pf = item["alt"], item["manual"], item["geo"]["perfil"]
    return {"id": a["id"], "n": a["n"], "hb": a["hb"], "b": pf["b"], "trechos": pf["m"], "L": pf["L"],
            "beta_face": pf["beta_face"], "beta_medio": pf["beta_medio"], "FS_bishop": m["FS"],
            "custo": m["custo"]["total"], "fecha": "sim" if m["ok"] else "não", "descricao": item["descricao"]}


CAMPOS_TRIAGEM = ["id", "n", "hb", "b", "trechos", "L", "beta_face", "beta_medio", "FS_bishop", "custo", "fecha",
                  "descricao"]
