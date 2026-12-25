"""Preferência em texto -> política validada. Restrições obrigatórias ficam separadas dos pesos subjetivos."""
import math

from . import leitor

CAMPOS = ["audio_pt", "legenda_pt", "audio_ou_legenda_pt", "resolucao_minima", "resolucao_maxima", "tamanho_maximo_gb", "seeders_minimo",
          "proibir_termo", "exigir_termo", "proibir_indexador", "proibir_codec", "proibir_fonte"]
PESOS = {"audio_pt": 8, "dual_audio": 3, "legenda_pt": 5, "r2160": 4, "r1440": 4, "r1080": 6, "r720": 3, "hevc": 4, "av1": 4, "h264": 3,
         "remux": 2, "bluray": 4, "webdl": 4, "webrip": 3, "hdr": 1, "sem_censura": 1, "arquivo_menor": 2, "seeders": 2}
PADRAO = {"obrigatorias": [{"campo": "proibir_fonte", "valor": "cam", "acao": "rejeitar", "trecho": "(padrão)"}], "pesos": PESOS,
          "upgrade": {"permitir": True, "ganho_minimo": 6}, "resumo": "Padrão do sistema: português, 1080p, nada de CAM."}
ESQUEMA = {"type": "object", "additionalProperties": False, "required": ["obrigatorias", "pesos", "upgrade", "resumo"], "properties": {
    "obrigatorias": {"type": "array", "maxItems": 10, "items": {"type": "object", "additionalProperties": False, "required": ["campo", "valor", "acao", "trecho"], "properties": {
        "campo": {"enum": CAMPOS}, "valor": {"type": "string"}, "acao": {"enum": ["rejeitar", "perguntar"]}, "trecho": {"type": "string"}}}},
    "pesos": {"type": "object", "additionalProperties": False, "required": list(PESOS), "properties": {k: {"type": "integer", "minimum": 0, "maximum": 10} for k in PESOS}},
    "upgrade": {"type": "object", "additionalProperties": False, "required": ["permitir", "ganho_minimo"], "properties": {
        "permitir": {"type": "boolean"}, "ganho_minimo": {"type": "integer", "minimum": 1, "maximum": 50}}},
    "resumo": {"type": "string"}}}

SISTEMA = """Você converte a preferência de download de uma pessoa em uma política JSON. Responda só o JSON.

"obrigatorias": SOMENTE o que o texto proíbe ou exige de forma absoluta ("nunca", "só aceito", "não quero", "obrigatório", "no máximo X GB", "só com minha aprovação"). "Prefiro", "priorize", "idealmente" e "prefira" NÃO são obrigatórias: viram peso. Na dúvida, deixe fora. Lista vazia é resposta normal.
 - campo: audio_pt (exige dublagem em português), legenda_pt, audio_ou_legenda_pt (exige qualquer português), resolucao_minima / resolucao_maxima (valor "720", "1080", "2160"), tamanho_maximo_gb (por episódio ou por filme), seeders_minimo, proibir_termo / exigir_termo (palavra no título), proibir_indexador (nome do site), proibir_codec (hevc, av1, h264), proibir_fonte (cam, webrip, hdtv, dvd, remux).
 - valor: texto; use "sim" quando o campo é de idioma.
 - acao: "perguntar" quando a pessoa quer decidir caso a caso (aprovar, autorizar); senão "rejeitar".
 - trecho: cópia LITERAL do pedaço do texto que justifica a regra.
Exemplo: "inglês só com minha aprovação" -> {"campo":"audio_ou_legenda_pt","valor":"sim","acao":"perguntar","trecho":"inglês só com minha aprovação"}

"pesos": importância de 0 a 10 de cada característica PRESENTE no release. Neutro: %s.
 - Mude só o que o texto justifica. "arquivo_menor" alto = economizar espaço. Dublado preferido: audio_pt 10. Dual áudio ideal: dual_audio 4 a 6. Aceita legendado: legenda_pt entre 3 e 6, bem abaixo de audio_pt. Se um codec é preferido, ele fica 2 a 4 acima dos outros.
"upgrade": permitir = trocar arquivo existente por outro melhor; ganho_minimo = quanto melhor precisa ser (6 normal; 3 para quem troca fácil; 15 para quem quase não quer trocar).
"resumo": uma frase simples dizendo o que você entendeu.
Com blocos [GERAL] e [ESPECÍFICO], comece pelo específico: tudo que ele contradiz no geral deixa de valer. Se ele diz que algo tanto faz ou não importa, o peso disso é 0 (ex.: "tanto faz o idioma" -> audio_pt 0, dual_audio 0, legenda_pt 0) e regras gerais sobre isso somem.""" % ", ".join(f"{k} {v}" for k, v in PESOS.items())


def _junto(s): return leitor.normal(s).replace(" ", "")


def _norm(s): return " ".join((s or "").lower().split()).strip(" .\"'")


def validar(p, texto):
    """Confere a saída do modelo. Regra obrigatória sem trecho literal no texto da pessoa é descartada (invenção)."""
    boas, fora = [], []
    for r in p.get("obrigatorias", []):
        ok = r.get("campo") in CAMPOS and r.get("acao") in ("rejeitar", "perguntar") and len(_norm(r.get("trecho"))) > 3 and _norm(r["trecho"]) in _norm(texto)
        if ok and r["campo"] in ("resolucao_minima", "resolucao_maxima", "tamanho_maximo_gb", "seeders_minimo"):
            try: r["valor"] = str(float(str(r["valor"]).lower().replace("4k", "2160").replace("gb", "").replace("p", "").replace(",", ".").strip()))
            except ValueError: ok = False
        if ok and r["campo"] in ("proibir_codec", "proibir_fonte"):  # "x265" -> hevc; o que não existe nos fatos nunca dispararia
            r["valor"] = leitor._acha(leitor.CODECS if r["campo"] == "proibir_codec" else leitor.FONTES, _norm(r["valor"]))
            ok = bool(r["valor"])
        if ok and r["campo"].startswith(("proibir", "exigir")) and len(_junto(r["valor"])) < 2: ok = False
        (boas if ok else fora).append(r)
    if not any(r["campo"] == "proibir_fonte" and _norm(r["valor"]) == "cam" for r in boas): boas.append(PADRAO["obrigatorias"][0])
    pesos = {k: min(10, max(0, int(p.get("pesos", {}).get(k, v)))) for k, v in PESOS.items()}
    if not any(pesos.values()): pesos = dict(PESOS)
    up = p.get("upgrade") or {}
    return {"obrigatorias": boas, "descartadas": fora, "pesos": pesos, "resumo": str(p.get("resumo", ""))[:400],
            "upgrade": {"permitir": bool(up.get("permitir", True)), "ganho_minimo": min(50, max(1, int(up.get("ganho_minimo", 6))))}}


async def compilar(llm, texto):
    bruto = await llm.json(SISTEMA, texto, ESQUEMA, fila="chat", max_tokens=1200, prazo=180)
    return validar(bruto, texto)


# ------------------------------------------------------------------ aplicação
def violacoes(pol, f, titulo, unidades=1):
    """[(acao, motivo)] das restrições obrigatórias quebradas. Avaliado só por código, antes e depois da IA."""
    talvez = {"audio_pt": f["audio_pt"], "legenda_pt": f["legenda_pt"], "audio_ou_legenda_pt": "provavel" if "provavel" in (f["audio_pt"], f["legenda_pt"]) else None}
    saida = []
    for r in pol["obrigatorias"]:
        c, v, m = r["campo"], r["valor"], None
        if c == "audio_pt" and f["audio_pt"] != "sim": m = "sem dublagem em português confirmada"
        elif c == "legenda_pt" and f["legenda_pt"] != "sim": m = "sem legenda em português confirmada"
        elif c == "audio_ou_legenda_pt" and "sim" not in (f["audio_pt"], f["legenda_pt"]): m = "sem português confirmado (áudio ou legenda)"
        elif c == "resolucao_minima" and (f["resolucao"] or 0) < float(v):
            m = f"resolução {f['resolucao']}p abaixo do mínimo" if f["resolucao"] else "resolução não informada; há um mínimo obrigatório"
        elif c == "resolucao_maxima" and not f["resolucao"]: saida.append(("perguntar", "resolução não informada; há um máximo obrigatório"))
        elif c == "tamanho_maximo_gb" and not f["tamanho"]: saida.append(("perguntar", "tamanho não informado; há um limite obrigatório"))
        elif c == "proibir_codec" and not f["codec"]: saida.append(("perguntar", f"codec não informado; {v} é proibido"))
        elif c == "resolucao_maxima" and (f["resolucao"] or 0) > float(v): m = f"resolução {f['resolucao']}p acima do máximo"
        elif c == "tamanho_maximo_gb" and f["tamanho"] / max(1, unidades) > float(v) * 1e9: m = f"{f['tamanho'] / max(1, unidades) / 1e9:.1f} GB passa do limite de {float(v):g} GB"
        elif c == "seeders_minimo" and f["seeders"] is not None and f["seeders"] < float(v): m = f"só {f['seeders']} seeders"
        elif c == "proibir_termo" and f" {leitor.normal(v)} " in f" {leitor.normal(titulo)} ": m = f"contém termo proibido: {v}"
        elif c == "exigir_termo" and f" {leitor.normal(v)} " not in f" {leitor.normal(titulo)} ": m = f"falta o termo obrigatório: {v}"
        elif c == "proibir_indexador" and _junto(v) in _junto(f["indexador"]): m = f"indexador proibido: {f['indexador']}"
        elif c == "proibir_codec" and f["codec"] == _norm(v): m = f"codec proibido: {v}"
        elif c == "proibir_fonte" and f["fonte"] == _norm(v): m = f"fonte proibida: {v}"
        if m: saida.append(("perguntar", "português só provável, sem prova") if talvez.get(c) == "provavel" else (r["acao"], m))
    return saida


CERTEZA = {"sim": 1, "provavel": .6, "?": .1, "nao": 0}


def utilidade(pol, f, horas, disponibilidade=True):
    """Nota absoluta 1-98: comparável entre consultas diferentes do *arr (cada consulta é uma requisição separada)."""
    w = pol["pesos"]
    total = w["audio_pt"] * CERTEZA[f["audio_pt"]] + w["legenda_pt"] * CERTEZA[f["legenda_pt"]]
    total += w["dual_audio"] * (CERTEZA[f["audio_pt"]] if f["dual"] else 0)
    total += w.get(f"r{f['resolucao']}", 0) if f["resolucao"] else w["r720"] * .5
    total += w.get(f["codec"], 1) if f["codec"] else 1
    total += w.get(f["fonte"], 1) if f["fonte"] else 1
    total += w["hdr"] if f["hdr"] and f["hdr"] != "sdr" else 0
    total += w["sem_censura"] if f["sem_censura"] else 0
    gbh = f["tamanho"] / 1e9 / max(horas, .1)
    total += w["arquivo_menor"] * (1 - min(1, gbh / 12) if f["tamanho"] else .5)
    if disponibilidade: total += w["seeders"] * (min(1, math.log10(1 + f["seeders"]) / 1.7) if f["seeders"] is not None else .5)
    maximo = sum(w[k] for k in ("audio_pt", "legenda_pt", "dual_audio", "hdr", "sem_censura", "arquivo_menor")) + (w["seeders"] if disponibilidade else 0)
    maximo += max(w["r2160"], w["r1440"], w["r1080"], w["r720"]) + max(w["hevc"], w["av1"], w["h264"], 1) + max(w["remux"], w["bluray"], w["webdl"], w["webrip"], 1)
    n = 98 * total / maximo
    if f["tres_d"] or f["iso"] or f["outro_idioma"]: n *= .5
    if disponibilidade and f["seeders"] == 0: n *= .3
    return max(1, min(98, round(n, 1)))


def nivel_idioma(f):
    return 2 if f["audio_pt"] == "sim" else 1 if f["legenda_pt"] == "sim" else .5 if "provavel" in (f["audio_pt"], f["legenda_pt"]) else 0
