"use strict";
// Todo texto vindo de fora (títulos de torrent, respostas da IA) entra por textContent: nunca vira HTML.
const el = (t, a = {}, ...f) => {
  const e = document.createElement(t);
  for (const [k, v] of Object.entries(a)) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else if (k === "class") e.className = v; else if (k in e && k !== "list") e[k] = v; else e.setAttribute(k, v);
  }
  e.append(...f.flat().filter(x => x != null && x !== false)); return e;
};
const tela = document.getElementById("tela"), aviso = document.getElementById("aviso");
let tAviso;
const avisar = t => { aviso.textContent = t; aviso.hidden = false; clearTimeout(tAviso); tAviso = setTimeout(() => { aviso.hidden = true; }, 7000); };
async function api(rota, corpo, metodo) {
  const r = await fetch("/api/" + rota, corpo !== undefined || metodo ? { method: metodo || "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo ?? {}) } : {});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : `Erro ${r.status}`);
  return d;
}
const acao = (rotulo, f, cls, espera) => el("button", { type: "button", class: cls, onclick: async ev => {
  const b = ev.currentTarget; b.disabled = true; b.textContent = espera || rotulo;
  try { await f(); } catch (e) { avisar(e.message); } finally { b.disabled = false; b.textContent = rotulo; }
} }, rotulo);
const quando = s => new Date(s * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const gb = b => b ? (b / 1e9).toLocaleString("pt-BR", { maximumFractionDigits: 1 }) + " GB" : "–";
const CERT = { sim: ["sim", "sim"], provavel: ["provável", "talvez"], nao: ["não", "nao"], "?": ["não informado", "f"] };
const cert = v => el("span", { class: CERT[v]?.[1] }, CERT[v]?.[0] ?? "–");
const ORIG = { rss: "novo release (RSS)", busca: "busca automática", interativa: "busca interativa", incerta: "busca (origem não identificada)", simulacao: "teste seu", reavaliacao: "reavaliação" };
const FONTE = { ia: "decidido pela IA", cache: "IA (cache)", direta: "decisão direta", regras: "só restrições", "reserva-regras": "reserva: regras", "reserva-tradicional": "reserva: tradicional", espera: "esperando a IA" };
const CAMPO = { audio_pt: "Áudio em português", legenda_pt: "Legenda em português", audio_ou_legenda_pt: "Algum português (áudio ou legenda)", resolucao_minima: "Resolução mínima", resolucao_maxima: "Resolução máxima", tamanho_maximo_gb: "Tamanho máximo (GB)", seeders_minimo: "Mínimo de seeders", proibir_termo: "Proibir termo", exigir_termo: "Exigir termo", proibir_indexador: "Proibir indexador", proibir_codec: "Proibir codec", proibir_fonte: "Proibir fonte" };
const PESO = { audio_pt: "Áudio PT", dual_audio: "Dual áudio", legenda_pt: "Legenda PT", r2160: "4K", r1440: "1440p", r1080: "1080p", r720: "720p", hevc: "HEVC", av1: "AV1", h264: "H.264", remux: "Remux", bluray: "BluRay", webdl: "WEB-DL", webrip: "WEBRip", hdr: "HDR", sem_censura: "Sem censura", arquivo_menor: "Arquivo menor", seeders: "Mais seeders" };

function verPolitica(p) {
  return el("div", {}, el("p", {}, p.resumo),
    el("h2", {}, "Restrições obrigatórias"),
    el("ul", {}, p.obrigatorias.map(r => el("li", {}, `${CAMPO[r.campo]}${["sim"].includes(r.valor) ? "" : ": " + r.valor} `, el("span", { class: r.acao === "perguntar" ? "talvez" : "nao" }, r.acao === "perguntar" ? "senão, pede sua aprovação" : "senão, recusa"), el("span", { class: "f p" }, ` “${r.trecho}”`)))),
    p.descartadas?.length ? el("p", { class: "p talvez" }, `Regras NÃO aplicadas (sem base literal no seu texto, ou que não sei conferir): ${p.descartadas.map(r => `${r.campo} ${r.valor ?? ""}`).join(", ")}.`) : null,
    p.dispensadas?.length ? el("p", { class: "p talvez" }, `Proibições gerais que este texto dispensa: ${p.dispensadas.join("; ")}.`) : null,
    p.pendente ? el("p", { class: "p talvez" }, "Aguardando a IA reinterpretar após mudança na preferência geral; até lá, valem todas as proibições.") : null,
    el("h2", {}, "Peso das preferências (0 a 10)"),
    el("div", { class: "pesos" }, Object.entries(p.pesos).sort((a, b) => b[1] - a[1]).map(([k, v]) => el("div", {}, el("span", {}, PESO[k]), el("b", {}, v)))),
    el("p", { class: "p f" }, p.upgrade.permitir ? `Troca o arquivo existente quando o ganho é de pelo menos ${p.upgrade.ganho_minimo} pontos.` : "Não troca arquivos existentes."));
}

const telas = {
  async conversa() {
    const lista = el("div", { class: "conversa", "aria-live": "polite" });
    const TIPO = { preferencia: "Preferência", saber: "Reputação", licao: "Lição", submodo: "Modo de decisão", reserva: "Quando a IA cair" };
    const falar = m => {
      const f = el("div", { class: "fala " + m.papel }, m.texto);
      (m.acoes || []).forEach((a, n) => {
        const fim = el("div", { class: "barra" });
        const fechar = e => fim.replaceChildren(el("span", { class: e === "aplicada" ? "sim" : "f" }, e === "aplicada" ? "Aplicada" : "Descartada"));
        if (a.estado) fechar(a.estado);
        else fim.append(acao("Aplicar", async () => { const r = await api(`chat/${m.id}/${n}`, { aplicar: true }); fechar(r.estado); if (r.politica) f.append(el("details", { class: "proposta" }, el("summary", {}, "Como a IA interpretou"), verPolitica(r.politica))); }, "pri", "Interpretando…"),
          acao("Descartar", async () => fechar((await api(`chat/${m.id}/${n}`, { aplicar: false })).estado)));
        f.append(el("div", { class: "proposta" }, el("b", {}, [TIPO[a.tipo], a.nome].filter(Boolean).join(": ")), el("p", {}, a.texto), a.sai?.length ? el("p", { class: "p talvez" }, "Muda ou sai do texto atual: " + a.sai.map(x => `“${x}”`).join(" ")) : null, fim));
      });
      lista.append(f); return f;
    };
    const hist = await api("chat");
    if (hist.length) hist.forEach(falar);
    else lista.append(el("div", {}, el("h1", {}, "Diga como você quer seus downloads"), el("p", { class: "f" }, "Escreva do seu jeito. Eu proponho a mudança e você confirma."),
      ["Prefiro conteúdo dublado em português brasileiro, idealmente dual áudio. Priorize 1080p ou 4K quando a diferença de qualidade justificar o armazenamento adicional. Prefira HEVC, mas não sacrifique qualidade excessivamente. Aceite versões legendadas temporariamente e substitua quando surgir uma versão dublada melhor.",
        "Nos animes, sem português só com minha aprovação.", "Por que o último release foi escolhido?"].map(t => el("p", {}, el("button", { type: "button", onclick: () => { cx.value = t; cx.focus(); } }, t.length > 70 ? t.slice(0, 68) + "…" : t)))));
    const cx = el("textarea", { rows: 2, id: "msg", "aria-label": "Mensagem", placeholder: "Ex.: em Landman, aceito legendado" });
    const enviar = acao("Enviar", async () => {
      const t = cx.value.trim(); if (!t) return;
      falar({ papel: "pessoa", texto: t }); cx.value = "";
      const esp = falar({ papel: "curador", texto: "Pensando…" }); esp.scrollIntoView({ block: "end" });
      try { const r = await api("chat", { texto: t }); esp.remove(); falar(r).scrollIntoView({ block: "end" }); } catch (e) { esp.remove(); cx.value = t; throw e; }
    }, "pri", "Pensando…");
    cx.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); if (!enviar.disabled) enviar.click(); } });
    return [lista, el("div", { class: "compor" }, cx, enviar)];
  },

  async preferencias() {
    const [prefs, obras] = await Promise.all([api("preferencias"), api("obras")]);
    const sel = el("select", { id: "esc" }, [["global", "Tudo"], ["tipo:anime", "Animes"], ["tipo:serie", "Séries"], ["tipo:filme", "Filmes"]].map(([v, t]) => el("option", { value: v }, t)),
      obras.length ? el("optgroup", { label: "Obra específica" }, obras.map(o => el("option", { value: o.escopo }, o.titulo))) : null);
    const temp = el("select", { id: "temp" }), lt = el("label", { htmlFor: "temp" }, "Temporada"), txt = el("textarea", { id: "txt", rows: 6 }), saida = el("div", { "aria-live": "polite" });
    const escopo = () => temp.value && !temp.hidden ? sel.value.replace("obra:", "temporada:") + ":" + temp.value : sel.value;
    const carregar = () => { txt.value = prefs.find(p => p.escopo === escopo())?.texto || ""; saida.replaceChildren(); };
    const trocar = () => {
      const o = obras.find(o => o.escopo === sel.value); temp.hidden = lt.hidden = !o?.temporadas.length;
      temp.replaceChildren(el("option", { value: "" }, "Todas"), ...(o?.temporadas || []).filter(Boolean).map(t => el("option", { value: t }, "Temporada " + t))); carregar();
    };
    sel.addEventListener("change", trocar); temp.addEventListener("change", carregar);
    const nome = () => sel.selectedOptions[0].textContent + (temp.value && !temp.hidden ? `, temporada ${temp.value}` : "");
    const editar = p => { const q = p.escopo.split(":"); sel.value = q[0] === "temporada" ? `obra:${q[1]}:${q[2]}` : p.escopo; trocar(); if (q[0] === "temporada") temp.value = q[3]; carregar(); txt.focus(); };
    trocar();
    return [el("h1", {}, "Preferências"), el("p", { class: "f" }, "A regra mais específica vale sobre a mais geral: temporada, obra, tipo, tudo."),
      el("div", { class: "bloco" }, el("label", { htmlFor: "esc" }, "Vale para"), sel, lt, temp, el("label", { htmlFor: "txt" }, "O que você quer, com suas palavras"), txt,
        el("div", { class: "barra" }, acao("Ver como a IA entende", async () => saida.replaceChildren(verPolitica(await api("preferencias/interpretar", { escopo: escopo(), texto: txt.value }))), "", "Interpretando…"),
          acao("Salvar", async () => { await api("preferencias", { escopo: escopo(), nome: nome(), texto: txt.value }); avisar("Preferência salva"); abrir(); }, "pri", "Interpretando…")), saida),
      el("h2", {}, "Em vigor"), prefs.length ? el("div", { class: "lista" }, prefs.map(p => el("div", {}, el("div", { class: "topo" }, el("strong", {}, p.nome), el("span", {}, acao("Editar", async () => editar(p)), " ", acao("Apagar", async () => { if (confirm(`Apagar a preferência de “${p.nome}”?`)) { await api("preferencias/" + encodeURIComponent(p.escopo), undefined, "DELETE"); abrir(); } }))),
        el("p", {}, p.texto), el("details", {}, el("summary", {}, "Como a IA interpretou"), verPolitica(p.politica))))) : el("p", { class: "f" }, "Nenhuma ainda. Enquanto isso vale o padrão: português, 1080p, nada de CAM.")];
  },

  async decisoes(id) {
    if (id) return decisao(id);
    const lista = el("div", { class: "lista" }), q = el("input", { type: "search", placeholder: "Buscar por título", "aria-label": "Buscar por título" });
    const f = el("select", { "aria-label": "Filtro" }, [["", "Todas"], ["reais", "Valeram"], ["simuladas", "Simuladas"], ["divergentes", "IA diferente do Sonarr/Radarr"], ["recusas", "Nada aceito"]].map(([v, t]) => el("option", { value: v }, t)));
    const buscar = async (antes) => {
      const r = await api(`decisoes?q=${encodeURIComponent(q.value)}&filtro=${f.value}` + (antes ? `&antes=${antes}` : ""));
      if (!antes) lista.replaceChildren();
      lista.append(...r.map(d => el("a", { class: "linha", href: "#decisoes/" + d.id }, el("div", { class: "topo" }, el("strong", {}, d.nome), el("span", { class: "f p" }, quando(d.ts))),
        el("div", { class: "tit" }, d.vencedor || "Nenhum release aceito"), el("div", { class: "p f" }, [d.simulada ? "simulação" : null, ORIG[d.origem], FONTE[d.fonte], d.resumo].filter(Boolean).join(" · ")))));
      if (!lista.children.length) lista.append(el("p", { class: "f" }, "Nada por aqui ainda. As decisões aparecem quando o Sonarr ou o Radarr consulta o Curador."));
      mais.hidden = r.length < 50; ult = r.at(-1)?.ts;
    };
    let ult, t; const mais = acao("Mostrar mais", () => buscar(ult));
    q.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => buscar(), 250); }); f.addEventListener("change", () => buscar());
    const c = await api("comparacao"); await buscar();
    return [el("h1", {}, "Decisões"), c.total ? el("div", { class: "num" }, [[c.total, "comparadas com o motor original"], [c.iguais, "mesma escolha"], [c.diferentes, "escolha diferente"], [c.ia_nada, "a IA não aceitaria nada"]].map(([n, t]) => el("div", {}, el("b", {}, n), el("span", { class: "f p" }, t)))) : null,
      el("div", { class: "barra" }, q, f), lista, mais];
  },

  async aprovacoes() {
    const r = await api("aprovacoes");
    const EST = { aprovado: "aprovado", negado: "negado", substituido: "outro foi aprovado", superado: "apareceu um que cumpre suas regras" };
    return [el("h1", {}, "Aprovações"), el("p", { class: "f" }, "Releases que quebram uma restrição que você pediu para decidir caso a caso. Aprovar envia ao Sonarr ou Radarr."),
      r.length ? el("div", { class: "lista" }, r.map(a => el("div", {}, el("div", { class: "topo" }, el("strong", {}, a.nome), el("span", { class: "f p" }, quando(a.ts))), el("div", { class: "tit" }, a.titulo),
        el("p", { class: "p" }, el("span", { class: "talvez" }, a.motivo), ` · ${a.fatos.resolucao || "?"}p · ${gb(a.fatos.tamanho)} · ${a.fatos.seeders ?? "?"} seeders · ${a.fatos.indexador}`),
        a.estado === "pendente" ? el("div", { class: "barra" }, acao("Aprovar e baixar", async () => { avisar((await api("aprovacoes/" + a.id, { aprovar: true })).retorno); abrir(); }, "pri", "Enviando…"), acao("Negar", async () => { await api("aprovacoes/" + a.id, { aprovar: false }); abrir(); }))
          : el("p", { class: "p f" }, [EST[a.estado], a.retorno].filter(Boolean).join(" · "))))) : el("p", { class: "f" }, "Nada esperando você.")];
  },

  async aprendizado() {
    const [l, s] = await Promise.all([api("licoes"), api("saber")]);
    const nome = el("input", { id: "gn", placeholder: "Ex.: WF" }), tipo = el("select", { "aria-label": "Tipo" }, el("option", { value: "grupo" }, "Grupo"), el("option", { value: "indexador" }, "Indexador")),
      val = el("select", { "aria-label": "O que ele entrega" }, ["legenda pt", "audio pt", "dual pt", "sem pt"].map((v, i) => el("option", { value: v }, ["Sempre legenda em português", "Sempre dublado em português", "DUAL dele inclui português", "Nunca tem português"][i])));
    const pct = v => v == null ? "–" : Math.round(v * 100) + "%";
    return [el("h1", {}, "Aprendizado"), el("p", { class: "f" }, "O que o Curador aprendeu com suas escolhas e com os arquivos da sua biblioteca. Desligue o que estiver errado."),
      el("h2", {}, "Lições"), l.length ? el("div", { class: "lista" }, l.map(x => { const c = el("input", { type: "checkbox", checked: !!x.ativa, onchange: async () => { try { await api("licoes/" + x.id, { ativa: c.checked }); } catch (e) { avisar(e.message); } } });
        return el("div", { class: "topo" }, el("label", { class: "l" }, c, el("span", {}, x.texto, el("span", { class: "f p" }, ` · ${x.origem} · ${x.escopo}`))), acao("Apagar", async () => { await api("licoes/" + x.id, undefined, "DELETE"); abrir(); })); }))
        : el("p", { class: "f" }, "Nenhuma ainda. Baixar outro release pela busca interativa do Sonarr/Radarr, ou corrigir uma decisão aqui, vira lição."),
      el("h2", {}, "Reputação de grupos e indexadores"), el("div", { class: "barra" }, tipo, nome, val, acao("Adicionar", async () => { await api("saber", { tipo: tipo.value, nome: nome.value, valor: val.value }); abrir(); })),
      el("div", { class: "rolar" }, el("table", {}, el("thead", {}, el("tr", {}, ["Nome", "Áudio PT", "Legenda PT", "PT no DUAL", "Origem"].map(t => el("th", { scope: "col" }, t)))),
        el("tbody", {}, s.map(r => el("tr", {}, el("td", {}, r.nome + (r.tipo === "indexador" ? " (indexador)" : "")), el("td", {}, pct(r.dados.audio_pt)), el("td", {}, pct(r.dados.legenda_pt)), el("td", {}, pct(r.dados.dual_pt)), el("td", { class: "f" }, r.origem === "biblioteca" ? `biblioteca, ${r.dados.n} arquivos` : r.origem))))))];
  },

  async ajustes() {
    const [e, obras] = await Promise.all([api("estado"), api("obras")]), o = e.opcoes;
    const opc = (k, v) => api("opcoes", { [k]: v }).then(() => avisar("Salvo")).catch(x => avisar(x.message));
    const sel = (id, k, ops) => el("select", { id, onchange: ev => opc(k, ev.target.value) }, ops.map(([v, t]) => el("option", { value: v, selected: o[k] === v }, t)));
    const num = (id, k, min, max) => el("input", { id, type: "number", min, max, value: o[k], onchange: ev => opc(k, +ev.target.value) });
    const blocoApp = ([k, a]) => {
      const n = k === "sonarr" ? "Sonarr" : "Radarr";
      if (!a.ok) return el("div", { class: "bloco" }, el("strong", {}, n), el("p", { class: "nao" }, a.erro));
      const ps = el("select", { id: "pt" + k, onchange: ev => api("perfil-tradicional", { app: k, perfil: +ev.target.value }).then(() => avisar("Salvo")).catch(x => avisar(x.message)) }, el("option", { value: "", disabled: true, selected: !a.tradicional }, "Escolha"), a.perfis.map(p => el("option", { value: p.id, selected: p.id === a.tradicional }, p.nome)));
      const mudar = (modo, obras, msg) => async () => { if (confirm(msg)) { avisar(`${(await api("modo", { app: k, modo, obras })).mudou} obra(s) alterada(s)`); abrir(); } };
      return el("div", { class: "bloco" }, el("div", { class: "topo" }, el("strong", {}, n), el("span", { class: "f p" }, `${a.curador} de ${a.total} obras com o Curador`)),
        a.perfil ? el("div", { class: "barra" }, acao("Curador em todas", mudar("curador", "todas", `Passar todas as obras do ${n} para o Curador? O perfil atual de cada uma fica guardado.`)), acao("Tradicional em todas", mudar("tradicional", "todas", `Devolver todas as obras do ${n} ao perfil de antes?`)))
          : el("p", {}, "Falta criar o perfil do Curador no " + n + ". Os seus perfis não são alterados. ", acao("Criar perfil", async () => { await api("instalar", { app: k }); abrir(); }, "pri", "Criando…")),
        el("label", { htmlFor: "pt" + k }, "Perfil tradicional de referência"), ps);
    };
    const filtro = el("input", { type: "search", placeholder: "Filtrar obras", "aria-label": "Filtrar obras" }), lo = el("div", { class: "lista" });
    const mostrar = () => lo.replaceChildren(...obras.filter(x => x.titulo.toLowerCase().includes(filtro.value.toLowerCase())).slice(0, 40).map(x => {
      const t = el("input", { type: "number", min: 0, value: x.temporadas.at(-1) ?? "", "aria-label": "Temporada", style: "width:5rem" }), ep = el("input", { type: "number", min: 1, placeholder: "ep.", "aria-label": "Episódio, opcional", style: "width:5rem" });
      return el("div", {}, el("div", { class: "topo" }, el("strong", {}, x.titulo), el("span", { class: "p " + (x.curador ? "sim" : "f") }, x.curador ? "Curador" : "Tradicional")),
        el("div", { class: "barra" }, acao(x.curador ? "Voltar ao tradicional" : "Usar o Curador", async () => { await api("modo", { app: x.app, modo: x.curador ? "tradicional" : "curador", obras: [x.id] }); x.curador = !x.curador; mostrar(); }),
          x.app === "sonarr" ? [t, ep] : null, acao("Testar sem baixar", async () => { const r = await api("simular", { app: x.app, obra: x.id, temporada: t.value === "" ? null : +t.value, episodio: ep.value === "" ? null : +ep.value });
            if (r.decisoes.length) location.hash = "decisoes/" + r.decisoes[0]; else avisar(`Nenhum release desta obra entre ${r.encontrados} encontrados`); }, "", "Pesquisando…")));
    }));
    filtro.addEventListener("input", mostrar); mostrar();
    return [el("h1", {}, "Ajustes"), Object.entries(e.apps).map(blocoApp), el("div", { class: "bloco" },
      el("label", { htmlFor: "sm" }, "Nas obras com o Curador"), sel("sm", "submodo", [["ia", "IA decide tudo"], ["hibrido", "Híbrido: o perfil tradicional filtra e a IA escolhe"]]),
      el("label", { htmlFor: "rs" }, "Se a IA não responder"), sel("rs", "reserva", [["regras", "Usar os pesos da sua preferência"], ["tradicional", "Usar o perfil tradicional"], ["esperar", "Não baixar até ela voltar"]]),
      el("label", { class: "l" }, el("input", { type: "checkbox", checked: o.simular, onchange: ev => opc("simular", ev.target.checked) }), "Simular a IA nas obras em modo tradicional, para comparar"),
      el("details", {}, el("summary", {}, "Consumo da IA"), el("label", { htmlFor: "pz" }, "Prazo por consulta (segundos, até 55)"), num("pz", "prazo_s", 5, 55), el("label", { htmlFor: "mc" }, "Máximo de finalistas enviados à IA"), num("mc", "max_candidatos", 2, 12),
        el("label", { htmlFor: "md" }, "Dispensar a IA quando a vantagem passar de (pontos)"), num("md", "margem_direta", 5, 100))),
      el("h2", {}, "Situação"), el("p", {}, `IA ${e.ia.modelos.join(", ")}: ${e.ia.chamadas} chamadas, ${e.ia.falhas} falhas, ${Math.round(e.ia.segundos)} s de uso desde que o Curador iniciou.`), e.ia.erro ? el("p", { class: "nao" }, "Último erro: " + e.ia.erro) : null,
      el("ul", {}, e.indexadores.map(i => el("li", {}, `${i.nome}: ${i.saude}` + (i.pausa_s ? `, em pausa por ${Math.ceil(i.pausa_s / 60)} min` : "")))),
      el("h2", {}, "Obras"), filtro, lo];
  },
};

async function decisao(id) {
  const d = await api("decisoes/" + id), nota = el("input", { placeholder: "Por quê? (opcional)", "aria-label": "Motivo da correção" });
  const EST = { aceito: ["aceito", "sim"], recusado: ["recusado", "nao"], perguntar: ["pede aprovação", "talvez"], esperando: ["esperando a IA", "talvez"] };
  const fat = (f, x = {}) => [el("td", {}, cert(f.audio_pt), f.prova_audio ? el("div", { class: "f" }, f.prova_audio) : null), el("td", {}, cert(f.legenda_pt), f.prova_legenda ? el("div", { class: "f" }, f.prova_legenda) : null),
    el("td", {}, [f.resolucao ? f.resolucao + "p" : "?", f.fonte, f.codec, f.hdr].filter(Boolean).join(" ")), el("td", {}, gb(f.tamanho)), el("td", {}, x.semSeeds ? "–" : f.seeders ?? "?")];
  return [el("p", {}, el("a", { href: "#decisoes" }, "Todas as decisões")), el("h1", {}, d.nome), el("p", { class: "f" }, [quando(d.ts), d.simulada ? "simulação, nada foi baixado" : null, ORIG[d.origem], FONTE[d.fonte], "modo " + d.modo].filter(Boolean).join(" · ")),
    el("p", {}, el("b", {}, d.vencedor ? "Por quê: " : "Nada foi aceito: "), d.resumo), d.grab ? el("p", {}, el("b", {}, "Baixado de fato: "), el("span", { class: "tit" }, d.grab)) : null,
    el("div", { class: "rolar" }, el("table", {}, el("thead", {}, el("tr", {}, ["Release", "Áudio PT", "Legenda PT", "Vídeo", "Tamanho", "Seeders", "Nota", "Motor tradicional", ""].map(t => el("th", { scope: "col" }, t)))), el("tbody", {},
      d.atual ? el("tr", {}, el("td", { class: "larga" }, el("b", {}, "Arquivo atual"), el("div", { class: "tit" }, d.atual.titulo)), fat(d.atual.fatos, { semSeeds: true }), el("td", {}, Math.round(d.atual.base)), el("td"), el("td")) : null,
      d.candidatos.map(c => el("tr", { class: c.titulo === d.vencedor ? "venc" : "" }, el("td", { class: "larga" }, el("div", { class: "tit" }, c.titulo), c.canonico ? el("div", { class: "p f" }, "corrigido para: " + c.canonico) : null, el("div", { class: "p" }, el("span", { class: EST[c.estado]?.[1] }, EST[c.estado]?.[0]), c.motivo ? ": " + c.motivo : "")),
        fat(c.fatos), el("td", {}, c.nota == null ? "–" : Math.round(c.nota)), el("td", {}, d.tradicional === c.ref ? el("b", {}, "escolheria este") : null, el("div", { class: "f" }, c.trad ? c.trad.motivo : "sem perfil de referência")),
        el("td", {}, c.titulo !== d.vencedor ? acao("Eu escolheria este", async () => { avisar("Aprendi: " + (await api(`decisoes/${id}/feedback`, { escolhido: c.ref, nota: nota.value })).licao); }) : null)))))),
    el("div", { class: "barra" }, nota)];
}

const ROT = { conversa: "Conversa", preferencias: "Preferências", decisoes: "Decisões", aprovacoes: "Aprovações", aprendizado: "Aprendizado", ajustes: "Ajustes" };
let vez = 0;
async function abrir() {
  const [aba, id] = (location.hash.slice(1) || "conversa").split("/"), k = telas[aba] ? aba : "conversa", minha = ++vez;
  document.getElementById("nav").replaceChildren(...Object.entries(ROT).map(([r, t]) => el("a", { href: "#" + r, "aria-current": r === k ? "page" : null, id: "n-" + r }, t)));
  document.title = ROT[k] + " · Curador";
  const espera = setTimeout(() => tela.replaceChildren(el("p", { class: "f" }, "Carregando…")), 300);
  try { const c = await telas[k](id); if (minha === vez) tela.replaceChildren(...c.flat().filter(Boolean)); } catch (e) { if (minha === vez) tela.replaceChildren(el("h1", {}, "Não foi possível carregar"), el("p", {}, e.message), acao("Tentar de novo", abrir)); } finally { clearTimeout(espera); }
  if (k === "conversa") window.scrollTo(0, document.body.scrollHeight); else window.scrollTo(0, 0);
  situar();
}
async function situar() {
  try {
    const e = await api("estado"), l = document.getElementById("luz");
    l.textContent = e.ia.em_pausa ? "IA sem resposta" : Object.values(e.apps).some(a => !a.ok) ? "Sonarr/Radarr fora do ar" : "Tudo no ar"; l.className = l.textContent === "Tudo no ar" ? "" : "nao";
    const n = document.getElementById("n-aprovacoes"); if (n && e.pendentes && !n.querySelector("b")) n.append(el("b", {}, e.pendentes));
  } catch { /* a própria tela já mostra o erro */ }
}
addEventListener("hashchange", abrir); setInterval(situar, 60000); abrir();
