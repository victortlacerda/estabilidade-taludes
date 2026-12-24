"""Motor GEO5 2024 do talude: para cada geometria escolhida, roda o GEO5 Slope Stability e normaliza o resultado
(fluxo.py).

O modelo é o mesmo do Slide do app (terreno com bermas, camadas, NA e sobrecarga, contorno da seção 11). Duas
análises de Spencer com a otimização do GEO5:
* superfície circular, partindo do círculo crítico de Bishop do cálculo manual do app;
* superfície poligonal, partindo de 9 pontos desse mesmo círculo (pontas sobre o terreno).
Governa o menor FS. Configuração "Brasil" do GEO5 (FS exigido 1,50).

O GEO5 não tem API: o programa gera o arquivo GEO5 XML, abre o Slope Stability, importa, calcula, exporta o
relatório em texto e salva o arquivo nativo (.gst) para conferir.
"""
from __future__ import annotations

import json
import math
import os
import time
import traceback
from pathlib import Path

from .. import entrada as E
from .. import geometria as G
from . import talude as TL
from .driver import PASTA_PADRAO, Geo5

br = E.br


def pasta_geo5(p):
    return p.get("geo5_pasta") or os.environ.get("GEO5_PASTA") or PASTA_PADRAO


def _y_terreno(ter, x):
    for (x1, y1), (x2, y2) in zip(ter, ter[1:]):
        if x1 - 1e-9 <= x <= x2 + 1e-9 and x2 > x1:
            return y1 + (y2 - y1) * (x - x1) / (x2 - x1)
    return ter[-1][1] if x > ter[-1][0] else ter[0][1]


def _x_cruza(ter, yb):
    """x onde o terreno (que sobe da esquerda para a direita) atinge a cota yb pela primeira vez num trecho em subida."""
    for (x1, y1), (x2, y2) in zip(ter, ter[1:]):
        if y2 > y1 and y1 - 1e-9 <= yb <= y2 + 1e-9:
            return x1 + (x2 - x1) * (yb - y1) / (y2 - y1)
    return None


def modelo_geo5(p, item):
    g = item.get("geo") or G.caso(p, item["alt"])
    xmin, ymin, xmax, _ = g["contorno"]
    X = lambda x: round(x - xmin, 4)            # noqa: E731  GEO5: x a partir da borda esquerda
    Z = lambda y: round(y - ymin, 4)            # noqa: E731  GEO5: z a partir do fundo do modelo
    ter = [(float(x), float(y)) for x, y in g["terreno"]]
    interfaces = [[(X(x), Z(y)) for x, y in ter]]
    y_pe = min(y for _, y in ter)
    atrib = []
    cams = g["camadas"]
    for k, c in enumerate(cams):
        yb = c["y_base"]
        if k < len(cams) - 1:
            if yb < y_pe - 1e-6:
                interfaces.append([(X(xmin), Z(yb)), (X(xmax), Z(yb))])
            else:
                xc = _x_cruza(ter, yb)
                if xc is not None:
                    interfaces.append([(X(xc), Z(yb)), (X(xmax), Z(yb))])
        ym = (c["y_topo"] + max(yb, ymin)) / 2
        atrib.append((X(xmax - 0.05 * (xmax - xmin)), Z(ym), k))
    agua = [(X(x), Z(y)) for x, y in g["nivel_agua"]] if g.get("nivel_agua") else None
    sob = []
    s = g.get("sobrecarga")
    if s and s["q"] > 0:
        sob.append({"x0": X(s["x1"]), "comprimento": s["x2"] - s["x1"], "q": s["q"]})
    lem = item["manual"]["lem"]
    xc, yc, R = lem["xc"], lem["yc"], lem["R"]
    x1, x2 = float(lem["x1"]), float(lem["x2"])
    a = [math.atan2(_y_terreno(ter, x) - yc, x - xc) for x in (x1, x2)]
    if a[0] > a[1]:
        a[0] -= 2 * math.pi
    pol = [(xc + R * math.cos(t), yc + R * math.sin(t)) for t in [a[0] + (a[1] - a[0]) * i / 8 for i in range(9)]]
    pol[0], pol[-1] = (x1, _y_terreno(ter, x1)), (x2, _y_terreno(ter, x2))   # pontas exatamente sobre o terreno
    analises = [{"superficie": "circular", "metodo": "Spencer", "circulo": (X(xc), Z(yc), R)},
                {"superficie": "poligonal", "metodo": "Spencer", "pontos": [(round(X(x), 2), round(Z(y), 2))
                                                                           for x, y in pol]}]
    solos = [{"nome": c["nome"], "gamma": c["gamma"], "gamma_sat": c["gamma_sat"], "c": c["c"], "phi": c["phi"]}
             for c in cams]
    return {"solos": solos, "interfaces": interfaces, "atribuicoes": atrib, "agua": agua, "sobrecargas": sob,
            "tirantes": [], "estacas": [], "analises": analises, "z_fundo": 0.0, "xmin": xmin, "ymin": ymin}


def _ler(arq):
    try:
        return json.loads(Path(arq).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def rodar_talude(modelo, dest, pasta_exe, log):
    xml = dest / "slope_stability.xml"
    TL.gerar_xml(modelo, xml)
    g = Geo5("slope_stability", pasta_exe, log=lambda *a: None).abrir()
    try:
        g.importar_xml(xml)
        g.abrir_analise_talude()
        for k in range(1, len(modelo["analises"]) + 1):
            g.analisar_talude(k)
        txt = g.exportar_relatorio(dest / "slope_stability_relatorio.txt")
        try:
            g.salvar_como(dest / "slope_stability.gst")
        except Exception as e:  # noqa: BLE001
            log(f"    (não salvou o .gst: {e})")
    finally:
        g.fechar()
    return TL.ler_relatorio(Path(txt).read_text(encoding="utf-8-sig"))


class MotorGeo5:
    nome = "geo5"
    rotulo = "GEO5 2024"
    descricao_metodo = ("GEO5 Slope Stability, equilíbrio limite pelo método de Spencer (forças e momentos), com a "
                        "otimização do GEO5 em duas buscas: superfície circular e poligonal, as duas partindo do "
                        "círculo crítico de Bishop do cálculo manual. Governa o menor FS. Configuração \"Brasil\" do "
                        "GEO5. O Slope Stability não calcula deslocamento.")
    limitacoes = ["GEO5 Slope Stability: o equilíbrio limite não calcula deslocamento.",
                  "GEO5 Slope Stability: a otimização parte de uma superfície; com várias camadas fracas o mínimo "
                  "global pode estar longe dela (compare com o cálculo manual e o Slide).",
                  "GEO5: sem API; o programa gera o GEO5 XML e opera a janela do GEO5 (não mexa no GEO5 enquanto roda)."]

    def __init__(self):
        self.progresso = lambda txt: None

    def abrir(self, p, log):
        self.pasta_exe = pasta_geo5(p)
        if not (Path(self.pasta_exe) / "SlopeStability_5_EN.exe").exists():
            raise RuntimeError(f"Não achei o GEO5 Slope Stability em {self.pasta_exe}. Indique a pasta com --geo5.")
        log(f"GEO5 2024 em {self.pasta_exe}")

    def fechar(self):
        pass

    @staticmethod
    def assinatura(x):
        a = x["alt"]
        return (round(a["n"], 4), round(a["hb"], 4), round(a["b"], 4) if x["geo"]["perfil"]["m"] > 1 else 0)

    def premissas(self, p, der):
        return [
            ["Programa", "GEO5 2024 Slope Stability, por arquivo GEO5 XML", "sem API oficial"],
            ["Configuração (Settings)", "\"Brasil\" do GEO5: situação permanente (o relatório do GEO5 compara com 1,50; o app aprova com o FS mínimo da entrada)", "GEO5"],
            ["Método", "Spencer; superfície circular e poligonal com otimização (Optimization)", "padrão"],
            ["Superfície inicial", "círculo crítico de Bishop do cálculo manual do app (a poligonal: 9 pontos dele)",
             "seção 7"],
            ["Materiais", "Mohr-Coulomb; γ acima do NA e γsat abaixo", "seção 3"],
            ["Água", "GWT na mesma linha do NA do app (o GEO5 usa o seu próprio γw)" if p["na_modo"] == "com NA" else
             "sem NA", "seção 5"],
            ["Sobrecarga", f"Strip, permanente, {br(p['q'], 0)} kPa na crista" if p["q"] > 0 else "nenhuma", "seção 2"],
            ["Contorno", f"{br(p['k_frente'])}·H à frente do pé, {br(p['k_tras'])}·H atrás da crista, fundo "
             f"{br(p['k_fundo'])}·H abaixo do pé (o mesmo do Slide)", "seção 11"],
        ]

    def rodar(self, item, p, der, pasta, log):
        ident = item["alt"]["id"]
        dest = Path(pasta) / ident
        dest.mkdir(parents=True, exist_ok=True)
        res = _ler(dest / "resultados.json")
        if res and res.get("status") == "OK":
            log(f"    {ident}: já calculado")
        else:
            res = {"id": ident, "status": "FALHOU"}
            t0 = time.time()
            try:
                modelo = modelo_geo5(p, item)
                res["modelo"] = modelo
                self.progresso(f"{ident}: Slope Stability (Spencer circular e poligonal)")
                res["analises"] = rodar_talude(modelo, dest, self.pasta_exe, log)
                res["status"] = "OK" if any(a.get("FS") for a in res["analises"]) else "FALHOU"
                if res["status"] != "OK":
                    res["erro"] = "o relatório do GEO5 não trouxe FS"
            except Exception as e:  # noqa: BLE001
                res["erro"] = f"{type(e).__name__}: {e}"
                res["traceback"] = traceback.format_exc()[-3000:]
            (dest / "resultados.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str),
                                                  encoding="utf-8")
            log(f"    {ident}: {res['status']} em {time.time() - t0:.0f} s")
            if res["status"] != "OK":
                log("    " + res["erro"][:300])
                return [None]
        an = [a for a in res["analises"] if a.get("FS")]
        g = min(an, key=lambda a: a["FS"])
        m = res["modelo"]
        n = {"id": ident, "variante": "GEO5", "principal": True, "FS": g["FS"], "motivos": [], "avisos": [],
             "governa": f"Spencer, superfície {g['superficie']}"}
        for a in res["analises"]:
            if not a.get("FS"):
                n["avisos"].append(f"GEO5 Slope Stability: Spencer, superfície {a['superficie']}: o GEO5 não achou "
                                   "solução (o FS vem da outra análise)")
        if g.get("pontos"):
            n["superficie"] = [(x + m["xmin"], z + m["ymin"]) for x, z in g["pontos"]]
        n["fs_metodos"] = [[a["superficie"], "Spencer", a["FS"]] for a in an]
        n["linhas_memoria"] = [["Superfície que governa", n["governa"], "", ""]]
        for a in res["analises"]:
            n["linhas_memoria"].append([f"GEO5 Slope Stability: Spencer, superfície {a['superficie']} (otimizada)",
                                        f"FS = {br(a['FS'], 2)}" if a.get("FS") else "sem FS", f"≥ {br(der['FS_min'])}",
                                        ""])
        bm = item.get("manual") or {}
        if bm.get("FS"):
            dif = (bm["FS"] - g["FS"]) / g["FS"] * 100
            n["linhas_memoria"].append(["Cálculo manual (Bishop) × GEO5 (Spencer)", f"{br(bm['FS'], 3)} × {br(g['FS'], 3)}",
                                        f"diferença {br(dif, 1)} %", "conferência"])
        return [n]
