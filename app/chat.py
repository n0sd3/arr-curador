"""Interface conversacional. O modelo só PROPÕE ações; nada muda sem o clique da pessoa.

Títulos de torrent (texto de terceiros) nunca entram neste contexto: das decisões vão só fatos e motivos."""
import json, re

SISTEMA = """Você é o Curador, assistente que configura como os downloads de séries, animes e filmes são escolhidos. Fale português simples e direto, em no máximo 5 frases. Responda só o JSON.

Campos: "resposta" (o que dizer) e "acoes" (mudanças que você PROPÕE; a pessoa confirma cada uma na tela, então diga "proponho", nunca "já mudei"). Lista vazia quando ela só pergunta.
Tipos de ação:
- preferencia: cria ou SUBSTITUI o texto de preferência de um escopo. "escopo" vem da lista de escopos do contexto; "texto" é a preferência completa e final naquele escopo (se já existe, junte o que continua valendo com o pedido novo, sem perder nada). Escreva nas palavras da pessoa, inclusive proibições ("nunca", "só com minha aprovação"), sem inventar regra que ela não disse.
- saber: reputação. "escopo" = "grupo" ou "indexador"; "nome" = nome dele; "texto" = um de: "audio pt", "legenda pt", "dual pt" (dual inclui português), "sem pt".
- licao: observação curta que deve influenciar escolhas futuras, com "escopo" da lista.
- submodo: "texto" = "ia" ou "hibrido". reserva: "texto" = "regras", "tradicional" ou "esperar" (o que fazer quando a IA cair).
Pedido sobre UMA série, anime ou filme só vale no escopo dele; se falar de uma temporada, use o escopo da temporada. Confira "obras_citadas_na_mensagem", que vale mais do que respostas suas anteriores na conversa. Se a série ou filme citado não está lá, não proponha nada: diga que não a achou na biblioteca e peça o nome como está no Sonarr/Radarr. Exigência ou proibição ("só aceito", "no máximo", "nunca") é sempre preferencia, nunca licao. Grupos e indexadores não têm escopo: para eles use sempre "saber", com qualquer nome que a pessoa disser.
Preencha com "" os campos que não se aplicam. Use só dados do contexto; se não houver, diga que não sabe."""

ESQUEMA = {"type": "object", "additionalProperties": False, "required": ["resposta", "acoes"], "properties": {
    "resposta": {"type": "string"}, "acoes": {"type": "array", "maxItems": 4, "items": {"type": "object", "additionalProperties": False, "required": ["tipo", "escopo", "nome", "texto"], "properties": {
        "tipo": {"enum": ["preferencia", "saber", "licao", "submodo", "reserva"]}, "escopo": {"type": "string"}, "nome": {"type": "string"}, "texto": {"type": "string"}}}}}}


def resumo_decisao(d):
    dd = json.loads(d["dados"])
    f = lambda c: {k: c["fatos"].get(k) for k in ("audio_pt", "legenda_pt", "resolucao", "codec", "fonte", "seeders")} | {"gb": round(c["fatos"]["tamanho"] / 1e9, 1), "estado": c["estado"], "motivo": c["motivo"][:140]}
    return {"alvo": d["nome"], "resultado": "escolheu um release" if d["vencedor"] else "não aceitou nenhum", "motivo": d["resumo"][:200], "simulada": bool(d["simulada"]),
            "candidatos": [f(c) for c in dd["candidatos"][:4]]}


def some(antes, depois):
    """Frases da preferência atual que não sobrevivem inteiras no texto proposto: a pessoa precisa ver antes de aplicar."""
    from . import leitor
    novo = f" {leitor.normal(depois)} "
    return [f.strip() for f in re.split(r"(?<=[.;!?])\s+|\n+", antes or "") if (n := leitor.normal(f)) and f" {n} " not in novo]


async def conversar(motor, llm, texto, historico):
    from . import leitor
    palavras = set(leitor.normal(texto).split()) - {"o", "a", "de", "do", "da", "the", "e", "em", "of", "to", "in"}
    escopos, alvos = [["global", "tudo"], ["tipo:anime", "todos os animes"], ["tipo:serie", "séries comuns"], ["tipo:filme", "todos os filmes"]], []
    for app, a in motor.arrs.items():
        a._mem.pop("obras", None)  # a pessoa pode citar algo que acabou de adicionar
        try: obras = await a.obras()
        except Exception: continue  # noqa: BLE001 - *arr fora do ar não impede a conversa
        for o in obras:
            nomes = [o["title"]] + [x["title"] for x in o.get("alternateTitles") or []]
            nota = max((len(set(leitor.normal(n).split()) & palavras) / max(1, len(set(leitor.normal(n).split()) - {"the", "a", "of", "o", "to", "in"})) for n in nomes), default=0)
            if nota >= .5: alvos.append((nota, app, o))
    alvos.sort(key=lambda x: -x[0])
    dec = []
    for _, app, o in alvos[:4]:
        esc = motor.escopos(app, o)[2]
        escopos.append([esc, o["title"]])
        if app == "sonarr": escopos += [[f"{esc.replace('obra:', 'temporada:')}:{s['seasonNumber']}", f"{o['title']}, temporada {s['seasonNumber']}"] for s in o["seasons"] if s["seasonNumber"]]
        cid = esc.split(":")[2]
        dec += motor.db.x("select * from decisoes where app=? and (alvo=? or alvo like ?) order by ts desc limit 3", app, cid, cid + ":%")
    if not dec: dec = motor.db.x("select * from decisoes order by ts desc limit 5")
    ctx = {"escopos": escopos, "preferencias_atuais": [{"escopo": r["escopo"], "nome": r["nome"], "texto": r["texto"]} for r in motor.db.x("select * from prefs")],
           "submodo": motor.opcao("submodo"), "reserva": motor.opcao("reserva"), "decisoes": [resumo_decisao(d) for d in dec[:6]],
           "conversa": [{"quem": h["papel"], "texto": h["texto"][:400]} for h in historico[-6:]], "mensagem": texto[:2000],
           "obras_citadas_na_mensagem": [{"escopo": motor.escopos(app, o)[2], "titulo": o["title"], "temporadas": {str(s["seasonNumber"]): motor.escopos(app, o, s["seasonNumber"])[3] for s in o.get("seasons") or [] if s["seasonNumber"]}} for _, app, o in alvos[:4]]}
    r = await llm.json(SISTEMA, json.dumps(ctx, ensure_ascii=False), ESQUEMA, fila="chat", max_tokens=900, prazo=150)
    validos, boas = {e[0]: e[1] for e in escopos}, []
    for x in r.get("acoes", []):
        t, e, n, v = x.get("tipo"), x.get("escopo", ""), str(x.get("nome", ""))[:60].strip(), str(x.get("texto", ""))[:1500].strip()
        if t in ("preferencia", "licao") and e in validos and v: 
            boas.append({"tipo": t, "escopo": e, "nome": validos[e], "texto": v})
            atual = motor.db.um("select texto from prefs where escopo=?", e) if t == "preferencia" else None
            if atual: boas[-1]["sai"] = some(atual["texto"], v)
        elif t == "saber" and e in ("grupo", "indexador") and n and v in ("audio pt", "legenda pt", "dual pt", "sem pt"): boas.append({"tipo": t, "escopo": e, "nome": n, "texto": v})
        elif t == "submodo" and v in ("ia", "hibrido") or t == "reserva" and v in ("regras", "tradicional", "esperar"): boas.append({"tipo": t, "escopo": "", "nome": "", "texto": v})
    return str(r.get("resposta", ""))[:3000], boas
