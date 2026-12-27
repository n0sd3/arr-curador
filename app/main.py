import asyncio, contextlib, hmac, json, logging, os, time, tomllib
from base64 import b64decode

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse

from . import chat, leitor, politica, torznab
from .arr import PERFIL, Arr
from .banco import Banco
from .llm import LLM, IAIndisponivel
from .motor import Motor
from .tarefas import Tarefas

logging.basicConfig(level=os.environ.get("CURADOR_LOG", "INFO"), format="%(asctime)s %(name)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # o httpx registra URLs, e elas levam chaves
log = logging.getLogger("curador")


def _env(v):
    if isinstance(v, dict): return {k: _env(x) for k, x in v.items()}
    if isinstance(v, list): return [_env(x) for x in v]
    if isinstance(v, str) and v.startswith("env:"):
        if not os.environ.get(v[4:]): raise SystemExit(f"variável {v[4:]} não definida")
        return os.environ[v[4:]]
    return v


CFG = _env(tomllib.load(open(os.environ.get("CURADOR_CONFIG", "/config/curador.toml"), "rb")))
SENHA, CHAVE = CFG["acesso"]["senha"], CFG["acesso"]["chave_torznab"]
if len(SENHA) < 8 or len(CHAVE) < 16: raise SystemExit("defina senha (8+) e chave_torznab (16+)")
db = Banco()
llm = LLM(CFG.get("llm", []))
arrs = {k: Arr(k, CFG[k]["url"], CFG[k]["chave"]) for k in ("sonarr", "radarr") if k in CFG}
motor = Motor(db, llm, arrs)
gw = torznab.Gateway(CFG.get("indexador", []), db)
tarefas = Tarefas(motor)


def semear():
    if db.cfg("semeado"): return
    for tipo, d in json.load(open(os.path.join(os.path.dirname(__file__), "conhecimento.json"))).items():
        for n, v in d.items(): db.x("insert or ignore into saber values(?,?,?,'inicial')", tipo, n, json.dumps(v))
    db.gravar("semeado", True)


async def laco(nome, f, seg, espera=15):
    await asyncio.sleep(espera)
    while True:
        try: await f()
        except Exception: log.exception("tarefa %s", nome)  # noqa: BLE001
        await asyncio.sleep(seg)


async def _faxina(): db.faxina(CFG.get("historico_dias", 90))


@contextlib.asynccontextmanager
async def vida(_):
    semear()
    ts = [asyncio.create_task(laco(*x)) for x in (("historico", tarefas.historico, CFG.get("historico_s", 180)), ("reenvio", tarefas.reenviar, CFG.get("reenvio_s", 120)),
                                                  ("reputacao", tarefas.reputacao, 86400, 60), ("faxina", _faxina, 86400, 90), ("políticas", recompilar, 300, 30))]
    yield
    for t in ts: t.cancel()


app = FastAPI(lifespan=vida, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def porta(req: Request, prox):
    if (cam := req.scope["path"]) == "/saude" or cam.startswith("/torznab/"): return await prox(req)  # o gateway confere a própria chave
    ok = False
    try:
        tipo, v = req.headers.get("authorization", "").split(" ", 1)
        ok = tipo.lower() == "basic" and hmac.compare_digest(b64decode(v).decode().split(":", 1)[1].encode(), SENHA.encode())
    except (ValueError, IndexError): pass
    if not ok: return Response("Senha necessária", 401, headers={"WWW-Authenticate": 'Basic realm="Curador", charset="UTF-8"'})
    # JSON obrigatório em escrita: outro site não consegue enviá-lo sem preflight (CSRF)
    if req.method not in ("GET", "HEAD") and not req.headers.get("content-type", "").startswith("application/json"): return Response("use application/json", 415)
    r = await prox(req)
    r.headers.update({"Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})
    return r


@app.exception_handler(IAIndisponivel)
async def _ia(_, e): return JSONResponse({"detail": f"IA indisponível: {e}"}, 503)


@app.exception_handler(RuntimeError)
async def _rt(_, e): return JSONResponse({"detail": str(e)[:400]}, 502)


@app.get("/saude")
def saude(): return {"ok": True}


# ---------------------------------------------------------------- gateway
@app.get("/torznab/{alvo}/{quais}/api")
async def api_torznab(alvo: str, quais: str, req: Request):
    p, t0 = dict(req.query_params), time.time()
    xml = lambda b: Response(b, media_type="application/rss+xml")
    if not hmac.compare_digest(p.pop("apikey", "").encode(), CHAVE.encode()): return xml(torznab.erro(100, "Incorrect user credentials"))
    if alvo not in arrs: return xml(torznab.erro(201, "app desconhecido"))
    try:
        if p.get("t") == "caps": return xml(await gw.caps(alvo, quais))
        rss = not any(p.get(k) for k in ("q", "season", "ep", "tvdbid", "imdbid", "tmdbid", "rid", "tvmazeid"))
        if rss and gw.escolher(alvo, quais, False) and not gw.escolher(alvo, quais, False, True): return xml(torznab.aviso_manual())
        try: origem = "rss" if rss else "busca" if await arrs[alvo].busca_automatica_ativa() else "interativa"
        except Exception: origem = "incerta"  # noqa: BLE001 - indexador só manual fica fora e nada é reenviado depois
        itens = await gw.buscar(alvo, quais, p, automatico=origem != "interativa", obra_anime=await motor.busca_de_anime(alvo, p))
        if pista := await motor.obra_buscada(alvo, p):
            for i in itens: i["pista"] = pista
    except torznab.ErroIndexador as e: return xml(torznab.erro(900, str(e)))
    try:
        async with asyncio.timeout(max(5, 80 - (time.time() - t0))): await motor.processar(alvo, origem, itens)  # o *arr desiste em 100 s e perderia tudo
    except Exception:  # noqa: BLE001 - motor quebrado ou lento: devolve sem marca; o perfil do Curador (mínimo 1) não baixa nada às cegas
        log.exception("motor falhou; repassando sem veredito")
        for i in itens:
            i["saida"] = i.get("saida") or leitor.intacto(i["titulo"])
            if alvo == "sonarr" and i["sem_anime"] and not i.get("ident"): i["omitir"] = True
    return xml(torznab.montar(itens))


# ---------------------------------------------------------------- interface
@app.get("/")
def inicio(): return FileResponse(os.path.join(os.path.dirname(__file__), "static/index.html"))


@app.get("/static/{arq}")
def estatico(arq: str):
    if arq not in ("app.js", "app.css"): raise HTTPException(404)
    return FileResponse(os.path.join(os.path.dirname(__file__), "static", arq))


@app.get("/api/estado")
async def estado():
    apps = {}
    for k, a in arrs.items():
        try:
            pf = await a.perfis()
            pid = next((p["id"] for p in pf if p["name"] == PERFIL), None)
            obras = await a.obras()
            apps[k] = {"ok": True, "perfil": pid, "total": len(obras), "curador": sum(o["qualityProfileId"] == pid for o in obras) if pid else 0,
                       "perfis": [{"id": p["id"], "nome": p["name"]} for p in pf if p["name"] != PERFIL], "tradicional": motor.opcao("perfil_tradicional").get(k)}
        except Exception as e: apps[k] = {"ok": False, "erro": str(e)[:200]}  # noqa: BLE001
    return {"apps": apps, "ia": {**llm.uso, "erro": llm.ultimo_erro, "modelos": [p["modelo"] for p in llm.provs], "em_pausa": time.time() < llm.pausa_ate},
            "indexadores": [{"nome": i["nome"], "saude": gw.saude.get(n, "sem uso ainda"), "pausa_s": max(0, int(gw.pausa.get(n, 0) - time.time()))} for n, i in gw.idx.items()],
            "opcoes": {k: motor.opcao(k) for k in ("submodo", "reserva", "simular", "prazo_s", "max_candidatos", "margem_direta")},
            "pendentes": db.um("select count(*) n from aprovacoes where estado='pendente'")["n"]}


@app.post("/api/opcoes")
async def opcoes(req: Request):
    d = await req.json()
    regras = {"submodo": lambda v: v in ("ia", "hibrido"), "reserva": lambda v: v in ("regras", "tradicional", "esperar"), "simular": lambda v: isinstance(v, bool),
              "prazo_s": lambda v: type(v) is int and 5 <= v <= 55, "vigia_s": lambda v: type(v) is int and 30 <= v <= 86400, "max_candidatos": lambda v: type(v) is int and 2 <= v <= 12, "margem_direta": lambda v: type(v) is int and 5 <= v <= 100}
    for k, v in d.items():
        if k not in regras or not regras[k](v): raise HTTPException(422, f"valor inválido para {k}")
    for k, v in d.items(): db.gravar(k, v)
    return {"ok": True}


@app.post("/api/reler")
async def reler():
    """Descarta a memória curta (obras, perfis, arquivos, buscas) para enxergar na hora o que mudou no *arr."""
    for a in arrs.values(): a.esquecer()
    gw.mem.clear()
    return {"ok": True}


@app.post("/api/instalar")
async def instalar(req: Request):
    d = await req.json()
    if d.get("app") not in arrs: raise HTTPException(422, "app inválido")
    return {"perfil": await arrs[d["app"]].instalar_perfil()}


@app.post("/api/modo")
async def modo(req: Request):
    """Alterna obras entre o perfil do Curador (IA/híbrido) e o perfil anterior (tradicional)."""
    d = await req.json()
    a = arrs.get(d.get("app"))
    if not a or d.get("modo") not in ("curador", "tradicional"): raise HTTPException(422, "app ou modo inválido")
    a.esquecer()
    pid = next((p["id"] for p in await a.perfis() if p["name"] == PERFIL), None)
    if not pid: raise HTTPException(409, "instale o perfil do Curador primeiro")
    alvo = [o for o in await a.obras() if d.get("obras") == "todas" or o["id"] in (d.get("obras") or [])]
    if d["modo"] == "curador":
        if not db.um("select 1 from prefs where escopo='global'"): raise HTTPException(409, "escreva primeiro a preferência geral: sem ela o Curador aceitaria qualquer idioma")
        muda = [o for o in alvo if o["qualityProfileId"] != pid]
        for o in muda: db.x("insert or replace into perfis_antigos values(?,?,?)", a.app, o["id"], o["qualityProfileId"])
        await a.trocar_perfil([o["id"] for o in muda], pid)
        return {"mudou": len(muda)}
    antigos = {r["obra"]: r["perfil"] for r in db.x("select * from perfis_antigos where app=?", a.app)}
    existentes = {p["id"] for p in await a.perfis()}
    por = {}
    for o in alvo:
        if o["qualityProfileId"] != pid: continue
        v = antigos.get(o["id"]) or motor.opcao("perfil_tradicional").get(a.app) or d.get("perfil")
        if v not in existentes: raise HTTPException(409, f"sem perfil anterior conhecido para {o['title']}; escolha o perfil tradicional")
        por.setdefault(v, []).append(o["id"])
    for v, ids in por.items(): await a.trocar_perfil(ids, v)
    return {"mudou": sum(map(len, por.values()))}


@app.post("/api/perfil-tradicional")
async def perfil_trad(req: Request):
    d = await req.json()
    if d.get("app") not in arrs or type(d.get("perfil")) is not int: raise HTTPException(422, "dados inválidos")
    db.gravar("perfil_tradicional", {**motor.opcao("perfil_tradicional"), d["app"]: d["perfil"]})
    return {"ok": True}


@app.get("/api/obras")
async def obras(q: str = ""):
    saida, n = [], leitor.normal(q)
    for k, a in arrs.items():
        try: pid = next((p["id"] for p in await a.perfis() if p["name"] == PERFIL), None); lista = await a.obras()
        except Exception: continue  # noqa: BLE001
        for o in lista:
            if n in leitor.normal(o["title"]):
                saida.append({"app": k, "id": o["id"], "titulo": o["title"], "ano": o.get("year"), "tipo": motor.escopos(k, o)[1][5:], "curador": o["qualityProfileId"] == pid,
                              "escopo": motor.escopos(k, o)[2], "temporadas": [s["seasonNumber"] for s in o.get("seasons", [])]})
    return sorted(saida, key=lambda o: o["titulo"])


# --- preferências
async def carregar(escopo):
    """Quem é anime vem da lista de obras do *arr."""
    p = escopo.split(":")
    if p[0] in ("obra", "temporada") and p[1] in arrs: await arrs[p[1]].obras()


def acima_de(escopo):
    p = escopo.split(":")
    acima = ["global"] if escopo != "global" else []
    if p[0] in ("obra", "temporada"):
        acima.append(motor.tipo_da_obra(p[1], p[2]))
    if p[0] == "temporada": acima.append(f"obra:{p[1]}:{p[2]}")
    return [r for e in acima if (r := db.um("select * from prefs where escopo=?", e))]


async def compilar(escopo, texto):
    pol = await politica.compilar(llm, texto_efetivo(escopo, texto))
    tem = {r["campo"] for r in pol["obrigatorias"]}
    gerais = [x for r in acima_de(escopo) for x in json.loads(r["politica"])["obrigatorias"]]
    pol["dispensadas"] = sorted({f"{x['campo'].replace('_', ' ')}: {x['valor']}" for x in gerais if x["campo"] not in tem})  # a pessoa confere se era isso mesmo
    return pol


def texto_efetivo(escopo, texto):
    blocos = [r["texto"] for r in acima_de(escopo)]
    if not blocos: return texto
    return "\n\n".join(["[GERAL]\n" + "\n".join(blocos), "[ESPECÍFICO: em conflito com o geral, vale este, inclusive zerando pesos que ele dispensa]\n" + texto])


def _escopo_ok(e):
    p = e.split(":")
    return e in ("global", "tipo:anime", "tipo:serie", "tipo:filme") or p[0] == "obra" and len(p) == 3 and p[1] in arrs and p[2].isdigit() \
        or p[0] == "temporada" and len(p) == 4 and p[1] == "sonarr" and p[2].isdigit() and p[3].isdigit()


@app.get("/api/preferencias")
def ver_prefs(): return [{**r, "politica": json.loads(r["politica"])} for r in db.x("select * from prefs order by escopo<>'global', escopo")]


@app.post("/api/preferencias/interpretar")
async def interpretar(req: Request):
    d = await req.json()
    if not _escopo_ok(d.get("escopo", "")) or not 3 <= len(d.get("texto", "").strip()) <= 3000: raise HTTPException(422, "escopo ou texto inválido")
    await carregar(d["escopo"])
    txt = texto_efetivo(d["escopo"], d["texto"].strip())
    k = "politica:" + str(hash_(txt))
    pol = db.lembrar(k) or await compilar(d["escopo"], d["texto"].strip())
    db.guardar(k, pol, 86400)
    return pol


def hash_(t):
    from .motor import assinar
    return assinar(t, politica.SISTEMA)


@app.post("/api/preferencias")
async def gravar_pref(req: Request):
    d = await req.json()
    pol = await interpretar(req)
    db.x("insert or replace into prefs values(?,?,?,?,?)", d["escopo"], str(d.get("nome") or d["escopo"])[:200], d["texto"].strip(), json.dumps(pol, ensure_ascii=False), time.time())
    herdar(d["escopo"])
    return pol


def herdar(mudou):
    """Escopos mais específicos herdam o texto de cima. Ficam pendentes (gravado no banco) até a IA refazer a política deles."""
    for r in db.x("select * from prefs where escopo<>?", mudou):
        if mudou == "global" or (mudou.startswith("tipo:") and r["escopo"].split(":")[0] in ("obra", "temporada")) or r["escopo"].startswith(mudou.replace("obra:", "temporada:") + ":"):
            db.x("update prefs set politica=? where escopo=?", json.dumps({**json.loads(r["politica"]), "pendente": True}, ensure_ascii=False), r["escopo"])
    motor._em_fundo(recompilar())


async def recompilar():
    for r in db.x("select * from prefs order by length(escopo)"):
        if not json.loads(r["politica"]).get("pendente"): continue
        try: await carregar(r["escopo"])
        except Exception as e: log.warning("política de %s adiada: %s", r["escopo"], e); continue  # noqa: BLE001 - um *arr fora do ar não segura as outras
        texto = texto_efetivo(r["escopo"], r["texto"])
        try: pol = await compilar(r["escopo"], r["texto"])
        except IAIndisponivel: continue  # continua pendente; a tarefa periódica tenta de novo
        except (ValueError, TypeError) as e: log.warning("política de %s não refeita: %s", r["escopo"], e); continue
        if texto_efetivo(r["escopo"], r["texto"]) == texto:  # senão mudou de novo no meio: continua pendente
            db.x("update prefs set politica=? where escopo=? and texto=?", json.dumps(pol, ensure_ascii=False), r["escopo"], r["texto"])


@app.delete("/api/preferencias/{escopo}")
async def apagar_pref(escopo: str):
    db.x("delete from prefs where escopo=?", escopo)
    herdar(escopo)
    return {"ok": True}


# --- decisões, comparação, lições
@app.get("/api/decisoes")
def decisoes(q: str = "", filtro: str = "", antes: float = 1e12):
    cond = {"simuladas": " and simulada=1", "reais": " and simulada=0", "recusas": " and vencedor is null", "divergentes": " and simulada=1 and grab is not null and (vencedor is null or grab<>vencedor)"}.get(filtro, "")
    return [{k: v for k, v in r.items()} for r in db.x(f"select id,ts,app,alvo,nome,origem,modo,fonte,simulada,vencedor,resumo,grab from decisoes where ts<? and nome like ?{cond} order by ts desc limit 50", antes, f"%{q}%")]


@app.get("/api/decisoes/{id}")
def decisao(id: int):
    r = db.um("select * from decisoes where id=?", id)
    if not r: raise HTTPException(404)
    d = json.loads(r.pop("dados"))
    return {**r, **d}


@app.post("/api/decisoes/{id}/feedback")
async def feedback(id: int, req: Request):
    d = await req.json()
    r = db.um("select * from decisoes where id=?", id)
    if not r: raise HTTPException(404)
    if r["app"] in arrs: await arrs[r["app"]].obras()
    t = tarefas.registrar_escolha(r, d.get("escolhido"), "correção sua", str(d.get("nota", ""))[:300])
    if not t: raise HTTPException(422, "escolha um candidato diferente do que já venceu")
    return {"licao": t}


@app.get("/api/comparacao")
def comparacao():
    r = db.x("select vencedor, grab from decisoes where simulada=1 and grab is not null and fonte not like 'reserva%' and fonte<>'espera' order by ts desc limit 500")  # sem IA não há o que comparar
    ig = sum(x["grab"] == x["vencedor"] for x in r)
    return {"total": len(r), "iguais": ig, "ia_nada": sum(x["vencedor"] is None for x in r), "diferentes": len(r) - ig}


@app.get("/api/licoes")
def licoes(): return db.x("select * from licoes order by ts desc limit 300")


@app.post("/api/licoes")
async def nova_licao(req: Request):
    d = await req.json()
    if not _escopo_ok(d.get("escopo", "")) or not 5 <= len(str(d.get("texto", "")).strip()) <= 500: raise HTTPException(422, "escopo ou texto inválido")
    db.x("insert into licoes(ts,escopo,texto,origem) values(?,?,?,'escrita por você')", time.time(), d["escopo"], d["texto"].strip()); return {"ok": True}


@app.post("/api/licoes/{id}")
async def licao(id: int, req: Request):
    db.x("update licoes set ativa=? where id=?", int(bool((await req.json()).get("ativa"))), id); return {"ok": True}


@app.delete("/api/licoes/{id}")
def apagar_licao(id: int): db.x("delete from licoes where id=?", id); return {"ok": True}


@app.get("/api/saber")
def ver_saber(): return [{**r, "dados": json.loads(r["dados"])} for r in db.x("select * from saber order by tipo desc, nome collate nocase")]


def gravar_saber(tipo, nome, valor):
    d = {"audio pt": {"audio_pt": 1, "legenda_pt": 1, "dual_pt": 1}, "legenda pt": {"legenda_pt": 1, "audio_pt": 0}, "dual pt": {"dual_pt": 1}, "sem pt": {"audio_pt": 0, "legenda_pt": 0, "dual_pt": 0}}[valor]
    ant = db.um("select * from saber where tipo=? and lower(nome)=lower(?)", tipo, nome)
    if ant and valor == "dual pt": d = {**json.loads(ant["dados"]), **d}
    db.x("delete from saber where tipo=? and lower(nome)=lower(?)", tipo, nome)
    db.x("insert into saber values(?,?,?,'manual')", tipo, nome, json.dumps(d))
    motor.esquecer_saber()


@app.post("/api/saber")
async def novo_saber(req: Request):
    d = await req.json()
    if d.get("tipo") not in ("grupo", "indexador") or not d.get("nome", "").strip() or d.get("valor") not in ("audio pt", "legenda pt", "dual pt", "sem pt"): raise HTTPException(422, "dados inválidos")
    gravar_saber(d["tipo"], d["nome"].strip()[:60], d["valor"]); return {"ok": True}


# --- aprovações
@app.get("/api/aprovacoes")
def aprovacoes():
    return [{k: v for k, v in r.items() if k != "dados"} | {"fatos": json.loads(r["dados"])["fatos"]} for r in db.x("select * from aprovacoes order by estado<>'pendente', ts desc limit 100")]


@app.post("/api/aprovacoes/{id}")
async def responder(id: int, req: Request):
    if (await req.json()).get("aprovar"):
        r = await tarefas.aprovar(id)
        if r is None: raise HTTPException(409, "este pedido já foi respondido")
        return {"retorno": r}
    db.x("update aprovacoes set estado='negado' where id=? and estado='pendente'", id); return {"retorno": "negado"}


@app.get("/api/reenvios")
def reenvios(): return db.x("select id,ts,app,nome,motivo,tentativas,proxima,estado,retorno from reenvios order by ts desc limit 50")


# --- simulação sob demanda
@app.post("/api/simular")
async def simular(req: Request):
    """Pesquisa um alvo nos indexadores e mostra IA x tradicional sem baixar nada."""
    d = await req.json()
    a = arrs.get(d.get("app"))
    o = await a.obra(d.get("obra")) if a else None
    if not o: raise HTTPException(422, "obra não encontrada")
    if d.get("modo", "ia") not in ("ia", "hibrido"): raise HTTPException(422, "modo inválido")
    if a.filme: p = {"t": "movie", "q": f"{o['title']} {o.get('year') or ''}".strip(), "cat": "2000"}
    else:
        t, e = d.get("temporada"), d.get("episodio")
        if type(t) is not int: raise HTTPException(422, "informe a temporada")
        p = {"t": "tvsearch", "q": o["title"], "season": str(t), "cat": "5070" if leitor.anime(o) else "5000"} | ({"ep": str(e)} if type(e) is int else {})
    try: itens = await gw.buscar_obra(a.app, p, {k.lower(): o.get(k) for k in ("imdbId", "tmdbId", "tvdbId")}, obra_anime=not a.filme and leitor.anime(o))
    except torznab.ErroIndexador as e: raise HTTPException(502, str(e)) from None
    for i in itens:
        if i["por_codigo"]: i["pista"] = o["id"]
    ds = [x for x in await motor.processar(a.app, "simulacao", itens, simular=True, forcar=d.get("modo", "ia")) if x["obra"] == o["id"]]
    return {"encontrados": len(itens), "decisoes": [x["id"] for x in ds]}


# --- conversa
@app.get("/api/chat")
def ver_chat(): return [{**r, "acoes": json.loads(r["acoes"] or "[]")} for r in reversed(db.x("select * from chat order by id desc limit 60"))]


@app.post("/api/chat")
async def falar(req: Request):
    t = str((await req.json()).get("texto", "")).strip()
    if not t: raise HTTPException(422, "mensagem vazia")
    hist = list(reversed(db.x("select papel,texto from chat order by id desc limit 6")))
    resp, acoes = await chat.conversar(motor, llm, t, hist)
    db.x("insert into chat(ts,papel,texto) values(?,?,?)", time.time(), "pessoa", t)
    i = db.x("insert into chat(ts,papel,texto,acoes) values(?,?,?,?)", time.time(), "curador", resp, json.dumps(acoes, ensure_ascii=False))
    return {"id": i, "papel": "curador", "texto": resp, "acoes": acoes}


@app.post("/api/chat/{id}/{n}")
async def aplicar(id: int, n: int, req: Request):
    r = db.um("select acoes from chat where id=?", id)
    acoes = json.loads(r["acoes"] or "[]") if r else []
    if not 0 <= n < len(acoes) or acoes[n].get("estado"): raise HTTPException(409, "ação inexistente ou já respondida")
    x, ret = acoes[n], {}
    if not (await req.json()).get("aplicar"): x["estado"] = "descartada"
    else:
        if x["tipo"] == "preferencia":
            if "sonarr" in arrs: await arrs["sonarr"].obras()
            pol = await compilar(x["escopo"], x["texto"])
            db.x("insert or replace into prefs values(?,?,?,?,?)", x["escopo"], x["nome"], x["texto"], json.dumps(pol, ensure_ascii=False), time.time())
            herdar(x["escopo"]); ret = {"politica": pol}
        elif x["tipo"] == "saber": gravar_saber(x["escopo"], x["nome"], x["texto"])
        elif x["tipo"] == "licao": db.x("insert into licoes(ts,escopo,texto,origem) values(?,?,?,'conversa')", time.time(), x["escopo"], x["texto"])
        else: db.gravar(x["tipo"], x["texto"])
        x["estado"] = "aplicada"
    db.x("update chat set acoes=? where id=?", json.dumps(acoes, ensure_ascii=False), id)
    return {"estado": x["estado"], **ret}
