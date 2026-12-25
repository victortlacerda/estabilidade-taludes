// Interface do talude sem contenção: formulário a partir do esquema do servidor, croquis ao vivo e execução.
"use strict";
let ESQ = null, PROG = "", grupoAtivo = "", timer = null, nLog = 0, poll = null;
const $ = (s) => document.querySelector(s);
const el = (tag, attrs = {}, ...filhos) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== undefined && v !== null) e.setAttribute(k, v);
  }
  for (const f of filhos) if (f !== null && f !== undefined) e.append(f.nodeType ? f : document.createTextNode(f));
  return e;
};
const num = (v, d = 0) => { const x = parseFloat(String(v).replace(",", ".")); return isFinite(x) ? x : d; };
const br = (x, n = 2) => (x === null || x === undefined || x === "") ? "—" :
  Number(x).toLocaleString("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n });
const lista = (v) => String(v).includes(";") ? String(v).split(";").map((s) => s.trim()).filter(Boolean)
  : String(v).replace(/,/g, " ").split(/\s+/).filter(Boolean);
const listaNum = (v) => lista(v).map((s) => parseFloat(s.replace(",", "."))).filter((x) => isFinite(x));

async function api(url, corpo) {
  const r = await fetch(url, corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo) });
  return r.json();
}

// ------------------------------------------------------------------ formulário
// lista com opções conhecidas: caixas de marcar (+ "outros valores" digitados, quando a lista aceita números livres)
function campoMulti(c, valor) {
  const itens = lista(Array.isArray(valor) ? valor.join(", ") : valor ?? "");
  const mesmo = (a, b) => String(a).toLowerCase() === String(b).toLowerCase()
    || (isFinite(num(a, NaN)) && num(a, NaN) === num(b, NaN));
  const oculto = el("input", { id: "f_" + c.k, type: "hidden", value: itens.join(", ") });
  const caixas = c.opcoes.map((o) => {
    const cb = el("input", { type: "checkbox", value: o });
    cb.checked = itens.some((v) => mesmo(v, o));
    return cb;
  });
  const extras = itens.filter((v) => !c.opcoes.some((o) => mesmo(v, o)));
  const outros = c.livre ? el("input", { type: "text", class: "outros", placeholder: "outros valores",
    value: extras.join(", ") }) : null;
  const atualizar = () => {
    oculto.value = [...caixas.filter((x) => x.checked).map((x) => x.value), ...(outros ? lista(outros.value) : [])].join(", ");
    agendar();
  };
  caixas.forEach((x) => x.addEventListener("change", atualizar));
  if (outros) outros.addEventListener("input", atualizar);
  const grupo = el("div", { class: "multi" }, ...caixas.map((x) => el("label", { class: "marca" }, x, " " + x.value)),
    outros, oculto);
  grupo.addEventListener("focusin", () => { grupoAtivo = c.g; desenhar(); });
  return el("div", { class: "campo largo" }, el("label", {}, c.rot), grupo, el("span", { class: "un" }, c.un || ""),
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function campoHTML(c, valor) {
  if (c.tipo === "lista" && c.opcoes) return campoMulti(c, valor);
  let inp;
  if (c.tipo === "opcao") {
    inp = el("select", { id: "f_" + c.k });
    for (const o of c.opcoes) inp.append(el("option", { value: o }, (c.rotulos && c.rotulos[o]) || o));
    inp.value = valor;
  } else {
    inp = el("input", { id: "f_" + c.k, type: c.k.includes("senha") ? "password" : "text", value: valor ?? "" });
  }
  inp.addEventListener("input", agendar);
  inp.addEventListener("change", agendar);
  inp.addEventListener("focus", () => { grupoAtivo = c.g; desenhar(); });
  const largo = ["txt", "lista"].includes(c.tipo) && String(valor ?? "").length > 18;
  return el("div", { class: "campo" + (largo ? " largo" : ""), "data-k": c.k },
    el("label", { for: "f_" + c.k }, c.rot), inp, el("span", { class: "un" }, c.un || ""),
    c.ajuda ? el("div", { class: "ajuda" }, c.ajuda) : null);
}

function tabelaCamadas(cams) {
  const cols = ESQ.camada_colunas;
  const t = el("table", { class: "tab", id: "tab-camadas" });
  t.append(el("tr", {}, ...cols.map((c) => el("th", {}, c.rot + (c.un ? ` (${c.un})` : ""))), el("th", {}, "Remover")));
  for (const cm of cams) t.append(linhaCamada(cm));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault();
    const ult = coletarCamadas().slice(-1)[0] || {};
    t.append(linhaCamada({ ...ult, nome: "Nova camada", espessura: 3 })); agendar(); } }, "+ camada");
  return el("div", { class: "tabela-camadas" }, t, el("p", {}, add,
    " A última camada continua até o fundo do modelo. E em branco: estimado pelo N_SPT conforme o tipo de solo."));
}

function linhaCamada(cm) {
  const tr = el("tr", { class: "camada" });
  for (const c of ESQ.camada_colunas) {
    let inp;
    if (c.k === "tipo") {
      inp = el("select", { "data-k": c.k });
      for (const o of ESQ.tipos_solo) inp.append(el("option", { value: o }, o));
      inp.value = cm.tipo || "silte";
    } else inp = el("input", { "data-k": c.k, value: cm[c.k] ?? "", size: c.k === "nome" ? 18 : 5,
                               title: cm[c.k] ?? "" });
    inp.addEventListener("input", agendar);
    inp.addEventListener("focus", () => { grupoAtivo = "solo"; desenhar(); });
    tr.append(el("td", {}, inp));
  }
  tr.append(el("td", {}, el("button", { class: "sec peq", title: "remover", onclick: (e) => { e.preventDefault();
    if (document.querySelectorAll("tr.camada").length > 1) { tr.remove(); agendar(); } } }, "×")));
  return tr;
}

// planilha .xlsx escolhida pelo usuário, em base64, para o servidor ler
const base64 = (arq) => new Promise((ok, falha) => { const l = new FileReader(); l.onload = () => ok(l.result.split(",")[1] || ""); l.onerror = () => falha(l.error); l.readAsDataURL(arq); });

function tabelaSondagem(son) {
  const t = el("table", { class: "tab", id: "tab-sondagem" });
  t.append(el("tr", {}, el("th", {}, "Profundidade (m)"), el("th", {}, "N_SPT"), el("th", {}, "Remover")));
  const linha = (s) => {
    const tr = el("tr", { class: "spt" }, el("td", {}, el("input", { "data-k": "prof", value: s.prof ?? "" })),
      el("td", {}, el("input", { "data-k": "N", value: s.N ?? "" })));
    tr.append(el("td", {}, el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); tr.remove(); agendar(); } }, "×")));
    tr.querySelectorAll("input").forEach((i) => i.addEventListener("input", agendar));
    return tr;
  };
  for (const s of son) t.append(linha(s));
  const add = el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); t.append(linha({})); } }, "+ ensaio");
  const aviso = el("p", { class: "dica", id: "aviso-planilha", role: "status" });
  const usar = (s) => {
    if (t.querySelector("tr.spt") && !confirm("Trocar a sondagem que está na tela pela da planilha?")) return;
    t.querySelectorAll("tr.spt").forEach((tr) => tr.remove());
    s.pontos.forEach((p) => t.append(linha({ prof: String(p.prof).replace(".", ","), N: String(p.N).replace(".", ",") })));
    aviso.className = "ok"; aviso.textContent = `Sondagem ${s.nome} importada: ${s.pontos.length} valores de N_SPT.` +
      ([...document.querySelectorAll("tr.camada [data-k=NSPT]")].some((i) => i.value.trim()) ? " Nas camadas com N_SPT médio preenchido (seção 3), o E é estimado por esse N, não pela sondagem." : ""); agendar();
  };
  const arq = el("input", { type: "file", id: "arq-planilha", accept: ".xlsx", hidden: "", onchange: async () => {
    if (!arq.files[0]) return;
    let r; try { r = await api("/api/ler_spt", { arquivo: await base64(arq.files[0]) }); } catch (e) { r = { erro: "Sem resposta do programa. A janela preta ainda está aberta?" }; }
    arq.value = "";
    if (r.erro) { aviso.className = "nok"; aviso.textContent = r.erro; return; }
    if (r.ensaios.length === 1) return usar(r.ensaios[0]);
    aviso.className = "dica"; aviso.textContent = "A planilha tem mais de uma sondagem. Qual usar? ";
    r.ensaios.forEach((s) => aviso.append(el("button", { class: "sec peq", onclick: (e) => { e.preventDefault(); usar(s); } }, s.nome), " "));
  } });
  const planilha = el("p", {}, el("a", { class: "botao-link", href: "/api/planilha_padrao_SPT.xlsx", download: "" }, "Baixar planilha padrão (.xlsx)"), " ",
    el("button", { class: "sec peq", id: "importar-planilha", onclick: (e) => { e.preventDefault(); arq.click(); } }, "Importar planilha (.xlsx)"), arq);
  return el("div", {}, planilha, aviso, t, el("p", {}, add, " Uma linha por metro de sondagem (N dos 30 cm finais). Deixe vazio para usar o N de cada camada."));
}

let abaAtiva = "modelo";
const MODOS_UI = [
  ["triagem", "1. Só triagem", "Cálculo manual (Bishop simplificado) de todas as combinações de geometria. Não abre o programa."],
  ["unica", "2. Programa sem otimizador", "Você monta uma geometria e o PROG calcula só ela. Sem correção nem ranking."],
  ["otimizador", "3. Programa com otimizador", "Triagem de todas as combinações; as melhores vão ao PROG, as reprovadas voltam corrigidas e sai o ranking."],
];
function modoAtual() {
  const v = ($("#f_modo") || {}).value;
  return Object.keys(ESQ.modos).find((k) => ESQ.modos[k] === v) || "otimizador";
}
function nomeProg() { return ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG; }
function escolherModo(k) {
  const s = $("#f_modo");
  s.value = ESQ.modos[k];
  s.dispatchEvent(new Event("change"));
}
function mostrarAba(aba) {
  const modo = modoAtual(), unica = modo === "unica";
  if (aba === "otimizador" && unica) aba = "modelo";
  abaAtiva = aba;
  document.querySelectorAll(".modos button").forEach((b) => b.classList.toggle("ativa", b.dataset.modo === modo));
  document.querySelectorAll(".abas button").forEach((b) => {
    b.classList.toggle("ativa", b.dataset.aba === aba);
    if (b.dataset.aba === "otimizador") {
      b.disabled = unica;
      b.textContent = modo === "otimizador" ? "Geometrias e otimizador" : "Geometrias da triagem";
      b.title = unica ? "No modo programa sem otimizador a geometria é montada na aba Modelo (seção 2)." : "";
    }
  });
  document.querySelectorAll("#formulario .grupo").forEach((d) => { d.hidden = d.dataset.aba !== aba; });
  const campoModo = document.querySelector('.campo[data-k="modo"]');
  if (campoModo) campoModo.hidden = true;     // escolhido nos botões de modo acima das abas
  const prog = nomeProg();
  $("#txt-calc").textContent = {
    triagem: "Só triagem: calcula à mão (Bishop simplificado com busca do círculo crítico) todas as geometrias da aba " +
      "Geometrias da triagem e gera a memória, sem abrir o programa (cerca de 4 s por geometria).",
    unica: `Programa sem otimizador: calcula à mão e no ${prog} a geometria montada na seção 2 e gera a memória com o ` +
      "resultado (FS de cada método, superfície crítica, prints" + (PROG === "plaxis" ? ", deslocamentos e recalques" : "") +
      "). Nada é corrigido.",
    otimizador: `Programa com otimizador: faz a triagem, leva as melhores geometrias ao ${prog}, corrige as reprovadas ` +
      "nas rodadas seguintes e gera a memória com o ranking (mais econômica, equilibrada, mais conservadora).",
  }[modo];
  $("#bt-rodar").textContent = { triagem: "Calcular (só triagem)", unica: `Rodar no ${prog} (geometria única)`,
    otimizador: `Rodar no ${prog} com otimizador` }[modo];
  $("#bloco-plaxis").style.visibility = modo === "triagem" ? "hidden" : "";
  if (aba === "otimizador") grupoAtivo = "variar";
  desenhar();
}

function montarFormulario(proj) {
  const f = $("#formulario");
  f.innerHTML = "";
  const modos = el("div", { class: "modos" }, ...MODOS_UI.map(([k, tit, txt]) =>
    el("button", { class: "modo", "data-modo": k, onclick: (e) => { e.preventDefault(); escolherModo(k); } },
      el("b", {}, tit), el("span", {}, txt.replace("PROG", nomeProg())))));
  const abas = el("div", { class: "abas" },
    el("button", { class: "aba", "data-aba": "modelo", onclick: (e) => { e.preventDefault(); mostrarAba("modelo"); } }, "Modelo"),
    el("button", { class: "aba", "data-aba": "otimizador", onclick: (e) => { e.preventDefault(); mostrarAba("otimizador"); } },
      "Geometrias e otimizador"));
  f.append(abas);
  $("#modos-calc").innerHTML = ""; $("#modos-calc").append(modos);
  const cc = $("#campos-calc"); cc.innerHTML = "";     // modo e memória: na seção Calcular, acima do botão
  for (const c of ESQ.campos.filter((c) => c.g === "calcular")) cc.append(campoHTML(c, proj[c.k] ?? c.padrao));
  ESQ.grupos.forEach((g, i) => {
    const corpo = el("div", { class: "corpo" }, el("p", { class: "texto-grupo" }, g.texto));
    if (g.id === "solo") corpo.append(tabelaCamadas(proj.camadas || []));
    else if (g.id === "sondagem") corpo.append(tabelaSondagem(proj.sondagem || []));
    for (const c of ESQ.campos.filter((c) => c.g === g.id)) corpo.append(campoHTML(c, proj[c.k] ?? c.padrao));
    const det = el("details", { class: "grupo", "data-g": g.id, "data-aba": g.aba || "modelo" }, el("summary", {}, g.titulo), corpo);
    if (i < 11) det.open = true;
    det.addEventListener("toggle", () => { if (det.open) { grupoAtivo = g.id; desenhar(); } });
    f.append(det);
  });
  condicionais();
  mostrarAba(abaAtiva);
}

function coletarCamadas() {
  return [...document.querySelectorAll("tr.camada")].map((tr) => {
    const o = {};
    tr.querySelectorAll("[data-k]").forEach((i) => { o[i.dataset.k] = i.value; });
    return o;
  });
}

function coletar() {
  const p = { programa: PROG };
  for (const c of ESQ.campos) { const i = $("#f_" + c.k); if (i) p[c.k] = i.value; }
  p.camadas = coletarCamadas();
  p.sondagem = [...document.querySelectorAll("tr.spt")].map((tr) => ({
    prof: tr.querySelector("[data-k=prof]").value, N: tr.querySelector("[data-k=N]").value })).filter((s) => s.prof !== "");
  return p;
}

// campos que só valem com certa opção (ex.: cordoalha × barra) somem quando não se aplicam
function condicionais() {
  // em cadeia: um campo some quando o campo de que ele depende tem outro valor OU está escondido
  // (ex.: 'sem viga' esconde 'viga como apoio' e, com ele, o vão da mola)
  for (let passo = 0; passo < 4; passo++) {
    for (const c of ESQ.campos) {
      if (!c.se && !c.se_pos) continue;
      const ok = Object.entries(c.se || {}).every(([k, vs]) => {
        const i = $("#f_" + k); if (!i) return true;
        const dono = document.querySelector(`.campo[data-k="${k}"]`);
        return vs.includes(i.value) && !(dono && dono.hidden);
      });
      let okPos = true;
      if (c.se_pos) { const i = $("#f_" + c.se_pos); okPos = !i || num(i.value, 0) > 0; }
      const d = document.querySelector(`.campo[data-k="${c.k}"]`);
      if (d) d.hidden = !(ok && okPos);
    }
  }
}

function agendar() {
  condicionais();
  if ($(".modos")) mostrarAba(abaAtiva);
  clearTimeout(timer);
  timer = setTimeout(async () => {
    desenhar();
    const r = await api("/api/derivados", coletar());
    $("#erros").innerHTML = "";
    for (const e of r.erros || []) $("#erros").append(el("div", { class: "e" }, "• " + e));
    const d = $("#derivados");
    d.innerHTML = "";
    for (const a of r.adotados || []) {
      const v = typeof a.valor === "number" ? br(a.valor, Math.abs(a.valor) >= 1000 ? 0 : 3) : a.valor;
      d.append(el("div", { class: "d" }, el("b", {}, a.rot + ": "), `${v} ${a.un || ""}`, el("div", { class: "conta" }, a.conta)));
    }
  }, 350);
}

// ------------------------------------------------------------------ croquis
const CORES = ["#f3e9d2", "#e6d5b8", "#cdbb9a", "#b8a682", "#a3926c", "#8f7f5c"];
const AZUL = "#1566d1", VERM = "#d62828", VERDE = "#2e9e5b", REALCE = "#ffb300";

// perfil com o 1.º valor de cada lista (n, h_máx entre bermas, b), igual a talude/geometria.py
function exemplo(p) {
  const unica = p.modo === ESQ.modos.unica;
  const H = num(p.H, 10), n = unica ? num(p.n_unico, 1.5) : listaNum(p.v_n)[0] || 1.5;
  const hb = unica ? num(p.hb_unico, 0) : listaNum(p.v_hb)[0] || 0, b0 = unica ? num(p.b_unico, 2) : listaNum(p.v_b)[0] || 2;
  const m = hb > 0 ? Math.max(1, Math.ceil(H / hb - 1e-9)) : 1, h = H / m, b = m > 1 ? b0 : 0;
  const pts = [[0, -H]]; let x = 0, y = -H;
  for (let i = 0; i < m; i++) { x += n * h; y += h; pts.push([x, y]); if (i < m - 1) { x += b; pts.push([x, y]); } }
  return { H, n, hb, b, m, h, L: x, pts, cams: coletarCamadas() };
}

function desenhar() {
  if (!ESQ) return;
  const p = coletar();
  const ex = exemplo(p);
  const cr = taludeSVG(p, ex);
  Cotas.desenhar($("#croqui-corte"), cr.svg, cr.cotas);
  desenhar3D(p, ex);
  const txt = {
    geometria: "Em destaque: altura H, origem do talude e a faixa da sobrecarga.",
    agua: "Em destaque: NA (horizontal na plataforma do pé, reta até a crista, horizontal atrás).",
    solo: "Camadas na ordem da tabela, a partir da cota da crista; a última vai até o fundo.",
    variar: "O otimizador testa todas as combinações das listas.",
    manual: "Retângulo tracejado: grelha de centros do cálculo manual" + (PROG === "slide" ? " (e do Slide)." : "."),
    contorno: "Retângulo: contorno do modelo (frente, trás e fundo em múltiplos de H).",
  };
  $("#legenda-croqui").textContent = (txt[grupoAtivo] || "") +
    (p.modo === ESQ.modos.unica ? " Geometria" : " Exemplo (1.º valor de cada lista da aba Geometrias)") + `: face 1V:${br(ex.n, 2)}H, ${ex.m} trecho(s)` + (ex.m > 1 ? ` de ${br(ex.h, 2)} m com bermas de ${br(ex.b, 1)} m` : "") +
    `; L = ${br(ex.L, 2)} m.`;
}

function taludeSVG(p, ex) {
  const H = ex.H, L = ex.L;
  const kf = num(p.k_frente, 2), kt = num(p.k_tras, 2), kb = num(p.k_fundo, 1);
  const xmin = -kf * H, xmax = L + kt * H, ymin = -(H + kb * H);
  const grFull = p.grelha_modo === "personalizada";
  const gx1 = grFull ? num(p.grelha_x1_H, -1.5) * H : -1.5 * H, gx2 = L + (grFull ? num(p.grelha_x2_H, 0.5) : 0.5) * H;
  const gy1 = (grFull ? num(p.grelha_y1_H, 0) : 0) * H, gy2 = (grFull ? num(p.grelha_y2_H, 2) : 2) * H;
  const ymax = Math.max(gy2, 0.15 * H) + 0.5;
  const W = 480, esc = W / (xmax - xmin), Hpx = (ymax - ymin) * esc;
  const X = (x) => (x - xmin) * esc, Y = (y) => (ymax - y) * esc;
  let s = `<svg viewBox="0 0 ${W} ${Hpx}" width="100%" xmlns="http://www.w3.org/2000/svg" font-family="Times New Roman" font-size="11">`;
  const terreno = [[xmin, -H], ...ex.pts, [xmax, 0]];
  // camadas recortadas pelo terreno (clipPath)
  s += `<defs><clipPath id="solo"><polygon points="${[[xmin, ymin], ...terreno, [xmax, ymin]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}"/></clipPath></defs>`;
  let z = 0;
  ex.cams.forEach((c, i) => {
    const e = num(c.espessura, 1), yt = -z, yb = i === ex.cams.length - 1 ? ymin : Math.max(-(z + e), ymin);
    if (yt > ymin) {
      s += `<rect clip-path="url(#solo)" x="${X(xmin)}" y="${Y(yt)}" width="${X(xmax) - X(xmin)}" height="${Y(yb) - Y(yt)}" fill="${CORES[i % CORES.length]}" stroke="#8a7a5a" stroke-width="0.4"/>`;
      s += `<text x="${X(xmax) - 3}" y="${Y(Math.min(yt, 0)) + 12}" text-anchor="end" font-size="9.5" fill="${grupoAtivo === "solo" ? "#b26b00" : "#333"}">${c.nome || ""}</text>`;
    }
    z += e;
  });
  const corT = grupoAtivo === "variar" || grupoAtivo === "geometria" ? REALCE : "#111";
  s += `<polyline points="${terreno.map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corT}" stroke-width="2"/>`;
  // NA
  if (p.na_modo === "com NA") {
    const ype = -(H + num(p.zw_pe, 0)), ycr = -num(p.zw_crista, 0);
    const corA = grupoAtivo === "agua" ? REALCE : AZUL;
    s += `<polyline points="${[[xmin, ype], [0, ype], [L, ycr], [xmax, ycr]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corA}" stroke-width="1.4" stroke-dasharray="6 3"/>`;
    s += `<text x="${X(xmax) - 30}" y="${Y(ycr) - 4}" fill="${AZUL}">NA</text>`;
  }
  // sobrecarga
  const q = num(p.q, 0);
  if (q > 0) {
    const x1 = L + num(p.q_x1, 0), x2 = Math.min(L + num(p.q_x2, 0), xmax), cor = grupoAtivo === "geometria" ? REALCE : VERM;
    for (let k = 0; k <= 6; k++) { const xx = x1 + (x2 - x1) * k / 6;
      s += `<line x1="${X(xx)}" y1="${Y(0) - 16}" x2="${X(xx)}" y2="${Y(0) - 2}" stroke="${cor}" stroke-width="1.2" marker-end="url(#seta)"/>`; }
  }
  // grelha de centros
  const corG = grupoAtivo === "manual" ? REALCE : "#9467bd";
  s += `<rect x="${X(gx1)}" y="${Y(gy2)}" width="${X(gx2) - X(gx1)}" height="${Y(gy1) - Y(gy2)}" fill="none" stroke="${corG}" stroke-dasharray="4 3" stroke-width="1"/>`;
  s += `<text x="${X(gx1) + 3}" y="${Y(gy2) + 12}" fill="${corG}" font-size="9.5">grelha de centros</text>`;
  // contorno e cotas
  const corC = grupoAtivo === "contorno" ? REALCE : "#555";
  s += `<polyline points="${[[xmin, -H], [xmin, ymin], [xmax, ymin], [xmax, 0]].map(([x, y]) => X(x) + "," + Y(y)).join(" ")}" fill="none" stroke="${corC}" stroke-width="${grupoAtivo === "contorno" ? 2 : 0.8}"/>`;
  // cotas editáveis (cotas.js): cada caixinha muda o campo do formulário
  const cotas = [], unica = p.modo === ESQ.modos.unica;
  const xH = X(0) - 22;
  s += Cotas.linha(xH, Y(0), xH, Y(-H), [[xH, Y(0), X(L) - 2, Y(0)]]);
  cotas.push({ campo: "H", x: xH - 3, y: Y(-H / 2), rot: "H =", un: "m", alinha: "dir" });
  if (unica) cotas.push({ campo: "hb_unico", x: xH - 3, y: Y(-H / 2) + 19, rot: "h_máx =", un: "m", alinha: "dir" });
  const f0 = ex.pts[0], f1 = ex.pts[1];
  const xf = X((f0[0] + f1[0]) / 2) + 10, yf = Y((f0[1] + f1[1]) / 2) + 6;     // à direita da 1.ª face, no solo
  if (unica) cotas.push({ campo: "n_unico", x: xf, y: yf, rot: "1V :", un: "H", alinha: "esq" });
  else cotas.push({ texto: `1V : ${br(ex.n, 2)}H`, x: xf, y: yf, alinha: "esq" });
  if (ex.m > 1) {
    const b0 = ex.pts[1], b1 = ex.pts[2], yb = Y(b0[1]) - 12;
    s += Cotas.linha(X(b0[0]), yb, X(b1[0]), yb);
    if (unica) cotas.push({ campo: "b_unico", x: (X(b0[0]) + X(b1[0])) / 2, y: yb - 9, rot: "b =", un: "m" });
    else cotas.push({ texto: `b = ${br(ex.b, 1)} m`, x: (X(b0[0]) + X(b1[0])) / 2, y: yb - 9 });
  }
  const yL = Y(-H) + 14;
  s += Cotas.linha(X(0), yL, X(L), yL);
  cotas.push({ texto: `L = ${br(L, 2)} m`, x: X(L / 2), y: yL + 9 });
  // sobrecarga: valor e faixa (distâncias da borda da crista)
  cotas.push({ campo: "q", x: q > 0 ? X((L + num(p.q_x1, 0) + Math.min(L + num(p.q_x2, 0), xmax)) / 2) : X(L) + 40, y: Y(0) - 26,
    rot: "q =", un: "kPa" });
  if (q > 0) {
    const x1 = L + num(p.q_x1, 0), x2 = Math.min(L + num(p.q_x2, 0), xmax);
    const ya = Y(0) - 44, yb2 = Y(0) - 62;
    s += Cotas.linha(X(L), ya, X(x1), ya, [[X(L), Y(0), X(L), yb2]]) + Cotas.linha(X(L), yb2, X(x2), yb2);
    cotas.push({ campo: "q_x1", x: X(x1) + 4, y: ya, rot: "início", un: "m", alinha: "esq" });
    cotas.push({ campo: "q_x2", x: X(x2) + 4, y: yb2, rot: "fim", un: "m", alinha: q_x2Dir(X(x2), W) });
  }
  // NA: profundidades atrás da crista e na plataforma do pé
  if (p.na_modo === "com NA") {
    const ype = -(H + num(p.zw_pe, 0)), ycr = -num(p.zw_crista, 0);
    const xa = X(xmax) - 70, xp = X(xmin) + 26;
    s += Cotas.linha(xa, Y(0), xa, Y(ycr)) + Cotas.linha(xp, Y(-H), xp, Y(ype));
    cotas.push({ campo: "zw_crista", x: xa - 4, y: Y(ycr / 2), rot: "z_w =", un: "m", alinha: "dir" });
    cotas.push({ campo: "zw_pe", x: xp + 4, y: Y((ype - H) / 2) + 4, rot: "z_w,pé =", un: "m", alinha: "esq" });
  }
  // contorno do modelo, em múltiplos de H
  const yc = Y(ymin) - 12;
  s += Cotas.linha(X(xmin), yc, X(0), yc) + Cotas.linha(X(L), yc, X(xmax), yc);
  cotas.push({ campo: "k_frente", x: X(xmin / 2), y: yc - 9, rot: "frente", un: "× H" });
  cotas.push({ campo: "k_tras", x: X(L + (xmax - L) / 2), y: yc - 9, rot: "trás", un: "× H" });
  const xk = X(xmax) - 12;
  s += Cotas.linha(xk, Y(-H), xk, Y(ymin));
  cotas.push({ campo: "k_fundo", x: xk - 4, y: Y((-H + ymin) / 2), rot: "fundo", un: "× H", alinha: "dir" });
  s += `<text x="${X(0) + 4}" y="${Y(ymin) - 28}" font-size="9.5">${p.origem && p.origem.startsWith("corte") ? "talude em corte" : "talude natural"}</text>`;
  s += `<defs><marker id="seta" viewBox="0 0 6 6" refX="3" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L6,0 L3,6 z" fill="${VERM}"/></marker></defs>`;
  return { svg: s + "</svg>", cotas };
}
const q_x2Dir = (x, W) => (x > W - 60 ? "dir" : "esq");

// vista 3D do talude (vista3d.js): o corte extrudado, com camadas, bermas e NA
function desenhar3D(p, ex) {
  const H = ex.H, L = ex.L, xmin = -0.5 * H, xmax = L + 0.8 * H, fundo = -1.4 * H;
  const terreno = [[xmin, -H], ...ex.pts, [xmax, 0]];
  let z = 0;
  const camadas = ex.cams.map((c, k) => {
    const e = num(c.espessura, 1), o = { yTopo: k ? -z : 1, yBase: k === ex.cams.length - 1 ? fundo : -(z + e),
      cor: CORES[k % CORES.length] };
    z += e; return o;
  });
  const linhas = [];
  if (p.na_modo === "com NA") {
    const ype = -(H + num(p.zw_pe, 0)), ycr = -num(p.zw_crista, 0);
    linhas.push({ pts: [[xmin, ype], [0, ype], [L, ycr], [xmax, ycr]], cor: AZUL, tracejado: true });
  }
  Vista3D.desenhar($("#croqui-3d"), { terreno, fundo, camadas, elementos: [], espacamento: 0.4 * H, colunas: 5, linhas,
    cotas: `H = ${br(H, 1)} m · face 1V:${br(ex.n, 2)}H · ${ex.m} trecho(s)` + (ex.m > 1 ? ` com bermas de ${br(ex.b, 1)} m` : "") +
      (linhas.length ? " · NA tracejado" : "") });
}

// ------------------------------------------------------------------ execução
async function rodar(soTriagem, alternativas, separadas) {
  const proj = coletar();
  if (PROG === "plaxis") proj.plaxis_senha = $("#senha-plaxis").value;
  const r = await api("/api/rodar", { projeto: proj, so_triagem: soTriagem, alternativas: alternativas || "", separadas: !!separadas });
  if (!r.ok) { alert("Não foi possível iniciar:\n- " + (r.erros || []).join("\n- ")); return; }
  $("#andamento").hidden = false; $("#resultado").hidden = true; $("#log").textContent = ""; nLog = 0; pidServidor = null;
  $("#p-aviso").className = "dica";
  $("#bt-rodar").disabled = true;
  clearInterval(poll);
  poll = setInterval(acompanhar, 1000);
}

function hms(s) {
  if (s === null || s === undefined) return "—";
  s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), ss = s % 60;
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : m ? `${m} min ${String(ss).padStart(2, "0")} s` : `${ss} s`;
}

let pidServidor = null, falhas = 0;
function painel(r) {
  const p = r.progresso || {};
  $("#etapa").textContent = r.etapa || p.etapa || "";
  $("#tempo").textContent = hms(r.segundos);
  $("#p-alt").textContent = p.n ? `rodada ${p.rodada} de no máximo ${p.rodadas} · ${p.k} de ${p.n} · ${p.alt}` : "—";
  $("#p-detalhe").textContent = p.detalhe || "—";
  $("#p-media").textContent = p.seg_caso ? hms(p.seg_caso) : "medindo na 1.ª alternativa";
  const tot = (p.casos_feitos || 0) + (p.restantes_max || 0);
  const pct = !r.rodando ? 100 : tot ? Math.min(98, 5 + 90 * (p.casos_feitos || 0) / tot) : 3;
  $("#p-barra").style.width = pct + "%";
  if (p.eta_s && r.rodando) {
    const fim = new Date(Date.now() + p.eta_s * 1000);
    $("#p-eta").textContent = "até " + hms(p.eta_s);
    $("#p-fim").textContent = "até " + fim.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  } else { $("#p-eta").textContent = r.rodando ? "—" : "0 s"; $("#p-fim").textContent = r.rodando ? "—" : "concluído"; }
}

async function acompanhar() {
  let r;
  try { r = await api("/api/status?desde=" + nLog); falhas = 0; }
  catch (e) {
    if (++falhas >= 5) {
      clearInterval(poll);
      $("#p-aviso").className = "erro";
      $("#p-aviso").textContent = "A janela do programa foi fechada (o cálculo parou). Abra o programa de novo e clique em Rodar: " +
        "ele retoma do caso onde parou. O registro completo fica em resultados/<projeto>/execucao.log.";
      $("#bt-rodar").disabled = false;
    }
    return;
  }
  if (pidServidor === null) pidServidor = r.pid;
  if (r.pid !== pidServidor || (!r.rodando && !r.etapa && nLog > 0)) {
    clearInterval(poll);
    $("#p-aviso").className = "erro";
    $("#p-aviso").textContent = "O programa que estava calculando foi fechado e esta página agora fala com outro. " +
      "Clique em Rodar de novo: os casos já calculados não são refeitos. Registro em resultados/<projeto>/execucao.log.";
    $("#bt-rodar").disabled = false;
    return;
  }
  nLog = r.n;
  if (r.log.length) { const lg = $("#log"); lg.textContent += r.log.join("\n") + "\n"; lg.scrollTop = lg.scrollHeight; }
  painel(r);
  if (!r.rodando) {
    clearInterval(poll);
    $("#bt-rodar").disabled = false;
    if (r.resumo) mostrarResultado(r.resumo);
    carregarCalculadas();
  }
}

async function carregarCalculadas() {
  const lista = $("#lista-calculadas"); if (!lista) return;
  let r;
  try { r = await api("/api/calculadas", coletar()); } catch (e) { return; }
  const alts = r.alternativas || [];
  const marcadas = new Set([...lista.querySelectorAll("input:checked")].map((i) => i.value));
  lista.innerHTML = "";
  $("#sum-calculadas").textContent = alts.length
    ? `Alternativas já calculadas no programa (${alts.length}): clique para marcar`
    : "Nenhuma alternativa calculada no programa ainda para este projeto (nome do projeto e programa)";
  const grupos = [["Escolhas do ranking", (a) => a.papel], ["Aprovadas (da mais barata para a mais cara)", (a) => !a.papel && a.aprovada],
                  ["Reprovadas (da maior margem para a menor)", (a) => !a.papel && !a.aprovada]];
  for (const [tit, f] of grupos) {
    const gs = alts.filter(f); if (!gs.length) continue;
    lista.append(el("div", { class: "grupo-tit" }, tit));
    for (const a of gs) {
      const cb = el("input", { type: "checkbox", value: a.id }); cb.checked = marcadas.has(a.id);
      const info = [a.papel ? a.papel.toUpperCase() : "", a.custo ? `R$ ${br(a.custo, 0)}/m` : "", a.FS ? `FS ${br(a.FS, 3)}` : "",
        a.aprovada ? "aprovada" : "reprovada: " + a.motivos.join(", ")].filter(Boolean).join(" · ");
      lista.append(el("label", { class: "item-calc" }, cb, el("span", {}, el("b", {}, a.id), " ", el("span", { class: "dica" }, info)),
        a.descricao ? el("div", { class: "dica desc" }, a.descricao) : ""));
    }
  }
}

function mostrarResultado(rs) {
  const d = $("#resultado"); d.hidden = false; d.innerHTML = "";
  d.append(el("h2", {}, "Resultado"));
  d.append(el("p", {}, `${rs.combinacoes} geometrias; ${rs.fecham} com FS manual ≥ FS mínimo; ` +
    `${rs.analisadas.length} caso(s) na tabela abaixo. Tempo: ${rs.segundos} s.`));
  const links = el("p", { class: "links" });
  const nomes = { html: "Memória (HTML)", pdf: "Memória (PDF)", docx: "Memória (Word)", triagem: "Triagem (CSV)" };
  for (const [k, v] of Object.entries(rs.arquivos || {})) {
    const simples = k.endsWith("simplificada") || String(v).includes("memoria_simplificada");
    const base = nomes[k.split(" ")[0]] || k;
    links.append(el("a", { href: "/" + v, target: "_blank" }, simples && base.startsWith("Memória") ? base.replace("Memória", "Memória simplificada") : base));
  }
  links.append(el("button", { class: "sec peq", onclick: () => api("/api/abrir_pasta", { pasta: rs.pasta }) }, "Abrir a pasta"));
  d.append(links);
  const esc = el("div", { class: "escolhas" });
  const tit = rs.escolhas.geometria_unica ? { geometria_unica: "Geometria analisada" }
    : { mais_economica: "Mais econômica", equilibrada: "Equilibrada", mais_conservadora: "Mais conservadora" };
  for (const k of Object.keys(tit)) {
    const e = rs.escolhas[k];
    esc.append(el("div", { class: "cartao" }, el("h3", {}, tit[k]), e ? el("div", {}, el("b", {}, e.id), el("div", {}, e.descricao))
      : el("div", { class: "nok" }, "nenhuma aprovada")));
  }
  d.append(esc);
  const t = el("table", { class: "tab" });
  t.append(el("tr", {}, ...["Caso", "Variante", "Custo (R$/m)", "FS manual", "FS programa", "Governa", "|u| face (mm)", "Situação", "Descrição"].map((x) => el("th", {}, x))));
  for (const a of rs.analisadas) {
    const sit = a.aprovado === null ? "triagem" : a.aprovado ? "aprovada" : "reprovada: " + a.motivos.join(", ");
    const cod = a.id;
    t.append(el("tr", {}, el("td", {}, cod), el("td", {}, a.variante || ""), el("td", {}, br(a.custo, 0)),
      el("td", {}, br(a.FS_manual, 3)), el("td", {}, a.variante === "triagem" ? "—" : br(a.FS, 3)), el("td", {}, a.governa || ""),
      el("td", {}, br(a.u_max_mm, 1)), el("td", { class: a.aprovado ? "ok" : a.aprovado === false ? "nok" : "" }, sit),
      el("td", {}, a.descricao)));
  }
  d.append(t);
}

// ------------------------------------------------------------------ início
async function iniciar() {
  ESQ = await api("/api/esquema");
  PROG = ESQ.programa;
  document.body.classList.add(PROG);
  const nome = ({ plaxis: "PLAXIS 2D", slide: "Slide", geo5: "GEO5 2024" })[PROG] || PROG;
  $("#titulo").textContent = `Talude sem contenção · ${nome}`;
  document.title = `Talude sem contenção · ${nome}`;
  $("#rodape-prog").textContent = `programa do ${nome}`;
  montarFormulario(ESQ.padrao);
  const sel = $("#lista-projetos");
  for (const n of await api("/api/projetos")) sel.append(el("option", { value: n }, n));
  sel.addEventListener("change", async () => {
    if (!sel.value) return;
    const p = await api("/api/carregar?nome=" + encodeURIComponent(sel.value));
    if (p.erro) { alert(p.erro); return; }
    montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
  });
  $("#bt-arquivo").addEventListener("click", () => $("#arq-projeto").click());
  $("#arq-projeto").addEventListener("change", async (ev) => {
    const f = ev.target.files[0];
    if (!f) return;
    try {
      const p = JSON.parse(await f.text());
      if (!p || typeof p !== "object" || Array.isArray(p)) throw new Error("o arquivo não é um projeto");
      delete p.plaxis_senha;
      montarFormulario({ ...ESQ.padrao, ...p }); agendar(); carregarCalculadas();
      sel.value = "";
      alert(`Projeto "${p.nome || f.name}" carregado de ${f.name}. Para ele aparecer na lista, clique em Salvar projeto.`);
    } catch (e) { alert("Não consegui ler " + f.name + ": " + e.message); }
    ev.target.value = "";
  });
  $("#bt-salvar").addEventListener("click", async () => {
    const r = await api("/api/salvar", coletar());
    alert(r.ok ? `Projeto salvo em ${r.arquivo}` : "Não foi possível salvar.");
  });
  $("#bt-rodar").addEventListener("click", () => rodar(modoAtual() === "triagem"));
  $("#bt-abrir-plaxis").addEventListener("click", async () => {
    const r = await api("/api/abrir_plaxis", { exe: $("#f_plaxis_exe").value, porta: $("#f_plaxis_porta").value,
      senha: $("#senha-plaxis").value });
    alert(r.ok ? "PLAXIS aberto. Clique em Continue no aviso de licença e depois em Rodar no PLAXIS 2D." : r.erro);
  });
  agendar();
  const st = await api("/api/status");
  if (st.rodando) { $("#andamento").hidden = false; poll = setInterval(acompanhar, 1000); }
  else if (st.resumo) mostrarResultado(st.resumo);
}
iniciar();
