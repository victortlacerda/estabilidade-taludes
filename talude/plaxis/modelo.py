"""Monta, calcula e salva o talude no PLAXIS 2D a partir de um caso (montar_caso).

Comandos herdados do app da cortina atirantada (validados no PLAXIS 2D 2024.2 real): projeto, unidades, contorno,
soilmat MC, polygon, waterlevel, mesh, gotostages, phase, Safety, SumMsf, save, ativação dos clusters na fase
inicial. [não testado] no PLAXIS real, para o talude: HS, Gravity loading na fase inicial, desativação dos
clusters de escavação, lineload. Cada comando tenta as grafias conhecidas e grava no log qual funcionou.

Talude em corte: fase inicial K0 procedure no terreno ainda horizontal (cota da crista), escavação em etapas
(uma por trecho entre bermas, de cima para baixo) e Safety. Talude natural (sem escavação): fase inicial
Gravity loading (K0 procedure não vale com superfície inclinada), sobrecarga e Safety.
"""
from __future__ import annotations

import json
import os
import time

from .. import geometria as G
from .api import ErroPlaxis, achar, ativar, definir, desativar, nome_de, opcional, tentar, valor


def montar_caso(p, item, der, modelo_solo, ident):
    g = item.get("geo") or G.caso(p, item["alt"])
    pf = g["perfil"]
    cams = []
    for c in g["camadas"]:
        d = der["camadas"][c["i"]]
        cams.append(dict(c, E=d["E"], psi=d["psi"], nu=p["camadas"][c["i"]]["nu"]))
    # etapas de escavação (corte): uma por trecho, do topo para baixo; a cota de cada etapa é a do pé do trecho
    cortes = [round(-(k + 1) * pf["h"], 6) for k in range(pf["m"] - 1)] if g["corte"] else []
    return {"id": ident, "descricao": item.get("descricao", ""), "modelo_solo": modelo_solo, "H": g["H"],
            "L": g["L"], "contorno": g["contorno"], "terreno": g["terreno"], "perfil": pf["pts"], "camadas": cams,
            "nivel_agua": g["nivel_agua"], "sobrecarga": g["sobrecarga"], "gamma_w": g["gamma_w"],
            "corte": g["corte"], "cortes_y": cortes,
            "HS": {"fator_Eoed": p["hs_fator_Eoed"], "fator_Eur": p["hs_fator_Eur"], "m": p["hs_m"],
                   "pref": p["hs_pref"], "nu_ur": p["hs_nu_ur"]}}


def regioes(caso):
    g = {"contorno": caso["contorno"], "terreno": caso["terreno"], "camadas": caso["camadas"]}
    return G.regioes(g, caso["cortes_y"], incluir_escavado=caso["corte"])


PASSOS_GUARDADOS_FASE = 5      # passos guardados nas fases de carga e escavação
PASSOS_GUARDADOS_SAFETY = 40   # na Safety: pontos da curva ΣMsf (antes 250, ~435 MB por caso)


class TaludePlaxis:
    def __init__(self, s_i, g_i, malha=0.05, max_passos=1000):
        self.s_i, self.g_i = s_i, g_i
        self.malha, self.max_passos = malha, max_passos
        self.log = []
        self.nomes = {}

    def _solo(self, m, modelo, HSp):
        g, log = self.g_i, self.log
        hs = modelo == "HS"
        mat = g.soilmat()
        definir(log, mat, "Identification", f"{m['chave']}_{'HS' if hs else 'MC'}")
        if hs:
            tentar(log, "SoilModel HS", lambda: mat.setproperties("SoilModel", 3),
                   lambda: mat.setproperties("SoilModel", "Hardening soil"))
        else:
            tentar(log, "SoilModel MC", lambda: mat.setproperties("SoilModel", 2))
        definir(log, mat, "DrainageType", "Drained")
        definir(log, mat, "gammaUnsat", m["gamma"])
        definir(log, mat, "gammaSat", m["gamma_sat"])
        if hs:
            e50 = m["E"]
            definir(log, mat, "E50ref", e50, ("E50Ref",))
            definir(log, mat, "EoedRef", e50 * HSp["fator_Eoed"], ("Eoedref", "EOedRef"))
            definir(log, mat, "EurRef", e50 * HSp["fator_Eur"], ("Eurref", "EURRef"))
            definir(log, mat, "powerm", HSp["m"], ("m", "Powerm"))
            opcional(log, "nuUR", lambda: definir(log, mat, "nuUR", HSp["nu_ur"], ("nu_ur", "NuUR")))
            opcional(log, "pRef", lambda: definir(log, mat, "pRef", HSp["pref"], ("Pref", "pref")))
        else:
            definir(log, mat, "ERef", m["E"], ("Eref",))
            definir(log, mat, "nu", m["nu"])
        definir(log, mat, "cRef", max(m["c"], 0.1), ("cref",))
        definir(log, mat, "phi", m["phi"])
        definir(log, mat, "psi", m["psi"])
        return mat

    def construir(self, caso):
        g, log = self.g_i, self.log
        self.s_i.new()
        tentar(log, "plane strain / 15 nós",
               lambda: g.setproperties("ModelType", "Plane strain", "ElementType", "15-Noded"),
               lambda: (setattr(g.Project, "ModelType", "Plane strain"), setattr(g.Project, "ElementType", "15-Noded")))
        tentar(log, "unidades", lambda: g.setproperties("UnitForce", "kN", "UnitLength", "m", "UnitTime", "day",
                                                        "WaterWeight", caso["gamma_w"]))
        opcional(log, "título", lambda: g.setproperties("Title", caso["id"]))
        xmin, ymin, xmax, ymax = caso["contorno"]
        g.SoilContour.initializerectangular(xmin, ymin, xmax, ymax)
        mats = {c["chave"]: self._solo(c, caso["modelo_solo"], caso["HS"]) for c in caso["camadas"]}

        g.gotostructures()
        self.solos_esc = {}
        for r in regioes(caso):
            solo = achar(g.polygon(*r["pts"]), "Soil")
            tentar(log, "atribuir material", lambda s=solo, n=r["material"]: s.setproperties("Material", mats[n]),
                   lambda s=solo, n=r["material"]: g.setmaterial(s, mats[n]))
            if r["escavado"]:
                self.solos_esc.setdefault(r["etapa"], []).append(solo)
        self.nomes["solos_escavacao"] = {k: [nome_de(s) for s in v] for k, v in sorted(self.solos_esc.items())}

        sc = caso.get("sobrecarga")
        self.carga = None
        if sc and sc["q"]:
            self.carga = achar(g.lineload((sc["x1"], ymax), (sc["x2"], ymax)), "LineLoad")
            tentar(log, "qy da sobrecarga", lambda: definir(log, self.carga, "qy_start", -sc["q"], ("qy_start_ref", "qy")))
            self.nomes["sobrecarga"] = nome_de(self.carga)

        wl = None
        if caso.get("nivel_agua"):
            g.gotoflow()
            wl = g.waterlevel(*caso["nivel_agua"])
            if isinstance(wl, (list, tuple)):
                wl = wl[0]

        g.gotomesh()
        tentar(log, "gerar malha", lambda: g.mesh(self.malha), lambda: g.mesh())

        g.gotostages()
        fi = g.InitialPhase
        if caso["corte"]:
            definir(log, fi, "DeformCalcType", "K0 procedure", ("CalculationType",))
        else:
            tentar(log, "fase inicial Gravity loading [não testado]",
                   lambda: definir(log, fi, "DeformCalcType", "Gravity loading", ("CalculationType",)),
                   lambda: definir(log, fi, "DeformCalcType", "Gravity", ("CalculationType",)))

        def _ativar_solos():   # validado no 2024.2: clusters criados por script nascem inativos
            solos = list(g.Soils)
            if not solos:
                raise ErroPlaxis("g.Soils vazio")
            for s_ in solos:
                g.activate(s_, fi)
            return len(solos)
        self.nomes["solos_ativados"] = tentar(log, "ativar solos na fase inicial", _ativar_solos,
                                              lambda: g.activate(g.Soils, fi))
        if wl is not None:
            tentar(log, "NA global",
                   lambda: g.Water.GlobalWaterLevel.__setitem__(fi, wl),
                   lambda: g.setglobalwaterlevel(wl, fi),
                   lambda: g.makeglobal(wl),
                   lambda: setattr(g.Water, "GlobalWaterLevel", wl))
        fases = []

        def nova(anterior, ident, reset=False):
            f = g.phase(anterior)
            opcional(log, f"nome {ident}", lambda: definir(log, f, "Identification", ident))
            opcional(log, "iter manual", lambda: f.Deform.setproperties("UseDefaultIterationParams", False))
            opcional(log, "max passos", lambda: f.Deform.setproperties("MaxSteps", self.max_passos))
            # disco: cada passo guardado ocupa ~1,2 MB; nas fases de carga/escavação só o fim interessa
            opcional(log, "passos guardados", lambda: f.setproperties("MaxStepsStored", PASSOS_GUARDADOS_FASE),
                     lambda: setattr(f, "MaxStepsStored", PASSOS_GUARDADOS_FASE))
            if reset:
                opcional(log, "zerar deslocamentos", lambda: f.Deform.setproperties("ResetDisplacementsToZero", True))
            fases.append((ident, f))
            return f

        f, n = fi, 1
        if self.carga is not None:
            f = nova(f, f"F{n:02d}_sobrecarga", reset=True)
            n += 1
            ativar(log, g, self.carga, f, "sobrecarga")
        if caso["corte"]:
            ys = [0.0] + caso["cortes_y"] + [-caso["H"]]
            for k in sorted(self.solos_esc):
                f = nova(f, f"F{n:02d}_escavacao_{abs(ys[k + 1]):.1f}m", reset=(n == 1))
                n += 1
                for s_ in self.solos_esc[k]:
                    desativar(log, g, s_, f, f"cluster de escavação {k + 1}")
        if not fases:      # natural sem sobrecarga: a Safety parte direto da fase inicial
            pass
        fs = nova(f, f"F{n:02d}_safety", reset=True)
        definir(log, fs, "DeformCalcType", "Safety", ("CalculationType",))
        opcional(log, "passos safety", lambda: fs.Deform.setproperties("MaxSteps", self.max_passos))
        opcional(log, "passos guardados safety", lambda: fs.setproperties("MaxStepsStored", PASSOS_GUARDADOS_SAFETY),
                 lambda: setattr(fs, "MaxStepsStored", PASSOS_GUARDADOS_SAFETY))
        self.fases = fases
        self.nomes["fases"] = [i for i, _ in fases]
        return fases

    def calcular(self):
        t0 = time.time()
        tentar(self.log, "calcular", lambda: self.g_i.calculate())
        res = []
        for ident, f in self.fases:
            r = {"fase": ident, "resultado": str(valor(getattr(f, "CalculationResult", None)))}
            try:
                r["LogInfo"] = str(valor(f.LogInfo))
            except Exception:  # noqa: BLE001
                pass
            if ident.endswith("safety"):
                r["SumMsf"] = opcional(self.log, "SumMsf", lambda f=f: float(valor(f.Reached.SumMsf)))
            res.append(r)
        return res, round(time.time() - t0, 1)


def rodar_caso(s_i, g_i, caso, pasta_resultados, malha=0.05):
    pasta = os.path.join(pasta_resultados, caso["id"])
    os.makedirs(pasta, exist_ok=True)
    proj = os.path.abspath(os.path.join(pasta, caso["id"] + ".p2dx"))
    m = TaludePlaxis(s_i, g_i, malha=malha)
    info = {"id": caso["id"], "caso": caso, "projeto": proj, "inicio": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        m.construir(caso)
        tentar(m.log, "salvar", lambda: g_i.save(proj), lambda: s_i.save(proj))
        info["fases_calc"], info["t_calc_s"] = m.calcular()
        tentar(m.log, "salvar resultados", lambda: g_i.save(proj), lambda: s_i.save(proj))
        fs = [r.get("SumMsf") for r in info["fases_calc"] if r.get("SumMsf")]
        info["FS"] = fs[-1] if fs else None
        ruins = [r for r in info["fases_calc"] if r["resultado"] not in ("1", "OK", "True")]
        info["ok"] = not ruins
        if ruins:
            r0 = ruins[0]
            info["erro"] = (f"fase {r0['fase']} não calculou (resultado {r0['resultado']}, LogInfo {r0.get('LogInfo')}); "
                            f"{len(ruins)} fase(s) sem resultado")
    except Exception as e:  # noqa: BLE001
        info["ok"] = False
        info["erro"] = f"{type(e).__name__}: {e}"[:2000]
    info["nomes"] = m.nomes
    info["log_api"] = m.log
    with open(os.path.join(pasta, "modelo_info.json"), "w", encoding="utf-8") as fh:
        json.dump(info, fh, ensure_ascii=False, indent=1, default=str)
    return info
