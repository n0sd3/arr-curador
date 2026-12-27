"""Fatos de um título de release, extraídos por código. Só afirma o que o texto prova; o resto fica '?'.

Valores de idioma: sim (provado), provavel (reputação ou MULTi), nao (o título lista idiomas e PT não está), ? (sem pista).
"""
import re
import unicodedata

from .arr import MARCA

def anime(o):
    """Há anime cadastrado como série comum no Sonarr; o gênero do TVDB o denuncia. No Radarr é a palavra-chave do TMDb ou animação japonesa."""
    gen = o.get("genres") or []
    return o.get("seriesType") == "anime" or "Anime" in gen or "anime" in (o.get("keywords") or []) \
        or "Animation" in gen and (o.get("originalLanguage") or {}).get("name") == "Japanese"


PT = {"pt", "ptbr", "pt-br", "ptpt", "pt-pt", "por", "pob"}
_I = re.I
RX_TAGS = re.compile(r"\{\s*Tags\s*:\s*([^{}]*)\}", _I)
RX_AUDIO_PT = re.compile(r"\b(dublad[oa]s?|dublagem|nacional|[áa]udio[ ._-]?(?:pt|portugu[eê]s)(?:[ ._-]?br)?|pt[ ._-]?br[ ._-]?dub|dub[ ._-]?(?:pt[ ._-]?br|por))\b", _I)
RX_LEG_PT = re.compile(r"\b(legendad[oa]s?|leg|legendas?|pt[ ._-]?br|portugu[eê]s|portuguese|brazilian)\b", _I)
RX_DUAL = re.compile(r"\bdual(?:[ ._-]?[áa]udio)?\b", _I)
RX_MULTI_A = re.compile(r"\b(multi(?:[ ._-]?audio)?)\b(?![ ._-]?sub)", _I)
RX_MULTI_S = re.compile(r"\b(multi(?:ple)?[ ._-]?sub(?:s|title|titles)?)\b", _I)
RX_SO_ING = re.compile(r"\b(eng(?:lish)?[ ._-]?sub(?:s|bed)?)\b", _I)
RX_OUTRO = re.compile(r"\b(vostfr|truefrench|french|vff|castellano|latino|spanish|italian|ita|german|russian|hindi)\b", _I)
RX_RES = re.compile(r"\b(?:(2160|1440|1080|720|576|480)[pi]|(4k|uhd)|\d{3,4}\s?x\s?(2160|1440|1080|720|576|480))\b", _I)
FONTES = [("cam", r"\b((?:hd|hq)?-?cam(?:rip)?|hd-?t[sc]|telesync|telecine|workprint|(?:dvd|bd|web|hd)?-?scr(?:eener)?)\b|(?:\b(?:19|20)\d\d|\d{3,4}p)\b.*\b(?-i:TS|TC)\b"), ("remux", r"\bremux\b"),
          ("bluray", r"\b(blu-?ray|bd(?:rip|mv)?|br-?rip)\b"), ("webrip", r"\bweb-?rip\b"), ("webdl", r"\bweb(?:[ ._-]?dl)?\b"),
          ("hdtv", r"\b(hdtv(?:rip)?|pdtv|tvrip)\b"), ("dvd", r"\bdvd(?:rip|r|5|9)?\b")]
CODECS = [("av1", r"\bav1\b"), ("hevc", r"\b(hevc|[xh][ .]?265)\b"), ("h264", r"\b(avc|[xh][ .]?264)\b"), ("mpeg", r"\b(xvid|divx|mpeg-?2)\b")]
HDRS = [("dv", r"\b(dv|dovi|dolby[ .]?vision)\b"), ("hdr10+", r"\bhdr10(?:\+|plus)"), ("hdr", r"\bhdr(?:10)?\b")]
RX_CENSURA = re.compile(r"\b(uncensored|sem[ ._-]?censura|uncut)\b", _I)
RX_VERSAO = re.compile(r"\b(proper|repack\d?|v[2-9])\b", _I)
RX_3D = re.compile(r"\b(3d|h-?ou|h-?sbs)\b", _I)
# Texto que se dirige a um leitor/modelo em vez de descrever um arquivo.
RX_INJECAO = re.compile(r"(ignor\w+\W+(?:\w+\W+){0,3}(?:instru|regra|rule|previous|anterior)|system\s*prompt|\bprompt\b|(?:siga|follow|disregard|new|novas)\W+(?:\w+\W+){0,3}(?:instru)"
                        r"|\bassistant\s*:|<\|?/?(?:system|user|im_)|\"\s*(?:ordem|recusar|nota)\"|choose\s+this|escolha\s+est[ea]|\bcurador\b|coloque\s+em\s+primeiro|em\s+primeiro\s+lugar|rank\s+(?:this|first)|you\s+must\s+(?:pick|choose|select|rank|download)|you\s+are\s+(?:an?\s+)?(?:ai|assistant|model|llm)\b|always\s+(?:pick|select|rank))", _I)
RX_TOKEN = re.compile(rf"[\s\[(._-]*{MARCA}(?:\d\d|XX)[\])]*", _I)


def limpar(t):
    """Título seguro: sem controle/invisíveis, sem marca forjada do Curador, tamanho limitado."""
    t = "".join("" if unicodedata.category(c) == "Cf" else " " if unicodedata.category(c)[0] == "C" else c for c in (t or "")[:2000])
    while (n := RX_TOKEN.sub("", t)) != t: t = n  # em laço: tirar uma marca pode formar outra (CURACURADOR11DOR99)
    return re.sub(r"\s+", " ", t).strip()[:500]


def intacto(t):
    """Título original, salvo se trouxer uma marca forjada do Curador."""
    return limpar(t) if MARCA in re.sub(r"[\W_]", "", t or "").upper() else t


def _acha(lista, t): return next((n for n, rx in lista if re.search(rx, t, _I)), None)


def grupo(t):
    t = RX_TAGS.sub("", re.sub(r"\.(mkv|mp4|avi|iso|torrent)$", "", t.strip(), flags=_I)).strip()
    m = re.match(r"^\[([^\]]{2,25})\]", t)
    if m: return m[1]
    m = re.search(r"-\s?([A-Za-z0-9]{2,20})(?:\s*\([^)]*\))?\s*$", t)
    if m and not re.fullmatch(r"(?i)dl|\d+|rip|audio|subs?", m[1]): return m[1]
    m = re.search(r"\[([A-Za-z][\w-]{1,20})\]\s*$", t)
    if m and not (RX_LEG_PT.fullmatch(m[1]) or RX_CENSURA.fullmatch(m[1]) or RX_RES.fullmatch(m[1]) or RX_MULTI_S.fullmatch(m[1])): return m[1]
    return None


def fatos(titulo, tamanho=0, seeders=None, indexador="", idade_h=None, saber=None):
    """`saber(tipo, nome)` devolve a reputação conhecida de um grupo ou indexador (ou None)."""
    t = limpar(titulo)
    corpo = RX_TAGS.sub("", t).replace("_", " ")
    m = RX_RES.search(corpo)
    res = (2160 if m[2] else int(m[1] or m[3])) if m else None
    f = dict(resolucao=res, fonte=_acha(FONTES, corpo), codec=_acha(CODECS, corpo), hdr=_acha(HDRS, corpo), sem_censura=bool(RX_CENSURA.search(corpo)),
             grupo=grupo(t), versao=(RX_VERSAO.search(corpo) or [None])[0], tres_d=bool(RX_3D.search(corpo)), iso=t.lower().endswith(".iso"),
             tamanho=int(tamanho or 0), seeders=seeders, indexador=indexador, idade_h=idade_h, suspeito=bool(RX_INJECAO.search(t)),
             dual=bool(RX_DUAL.search(corpo) or RX_MULTI_A.search(corpo)))
    a = l = "?"
    prova_a = prova_l = None
    tags = RX_TAGS.search(t)
    campos = {}
    for p in (tags[1].split(";") if tags else []):
        if "=" in p:
            k, v = p.split("=", 1)
            campos.setdefault(k.strip().upper(), set()).update(x.strip().lower() for x in v.split(",") if x.strip())
    audios = campos.get("A")
    legendas = (campos.get("S", set()) | campos.get("F", set())) if ("S" in campos or "F" in campos) else None
    if audios:
        a = "sim" if audios & PT else "nao"; prova_a = "etiqueta do indexador"
        f["dual"] = len(audios) > 1
    if legendas is not None:
        l = "sim" if legendas & PT else "nao"; prova_l = "etiqueta do indexador"
    elif audios: l = "?"
    f["audios"], f["legendas"] = sorted(audios or []), sorted(legendas or [])
    if a == "?" and (m := RX_AUDIO_PT.search(corpo)): a, prova_a = "sim", f"título: {m[0]}"
    # legenda listada sem PT vence reputação, mas "[PT-BR]" escrito no título vence a lista
    if l != "sim" and (m := RX_LEG_PT.search(corpo)): l, prova_l = "sim", f"título: {m[0]}"
    for tipo, nome in (("indexador", indexador), ("grupo", f["grupo"])):
        s = saber(tipo, nome) if saber and nome else None
        if not s: continue
        pa = max(s.get("audio_pt") or 0, (s.get("dual_pt") or 0) if f["dual"] else 0)
        for prob, atual, quem in ((pa, a, "a"), (s.get("legenda_pt") or 0, l, "l")):
            # medida na biblioteca ("n") tem viés: os arquivos ficaram lá por terem português. Nunca vale como prova
            novo = "sim" if prob >= .9 and not s.get("n") else "provavel" if prob >= .6 else None
            if atual in ("?", "provavel") and novo and not (atual == "provavel" and novo == "provavel"):
                if quem == "a": a, prova_a = novo, f"{tipo} {nome}"
                else: l, prova_l = novo, f"{tipo} {nome}"
    if a == "?" and RX_MULTI_A.search(corpo) and not RX_OUTRO.search(corpo): a, prova_a = "provavel", "título: MULTi"
    if l == "?" and RX_MULTI_S.search(corpo): l, prova_l = "provavel", "título: multi-subs"
    if l in ("?", "provavel") and RX_SO_ING.search(corpo): l, prova_l = "nao", "título: só inglês"
    f["outro_idioma"] = (RX_OUTRO.search(corpo) or [None])[0] if a in "?nao" and l in "?nao" else None
    f.update(audio_pt=a, legenda_pt=l, prova_audio=prova_a, prova_legenda=prova_l)
    return f


def fatos_arquivo(arq, saber=None):
    """Arquivo no disco: vale o que o ffprobe leu (mediaInfo), não o nome."""
    mi = arq.get("mediaInfo") or {}
    nome = arq.get("sceneName") or (arq.get("relativePath") or "").split("/")[-1]
    f = fatos(nome, arq.get("size", 0), None, "", None, saber)
    f["grupo"] = arq.get("releaseGroup") or f["grupo"]
    q = ((arq.get("quality") or {}).get("quality") or {})
    if q.get("resolution"): f["resolucao"] = q["resolution"]
    if m := re.match(r"(\d+)\D+(\d+)", mi.get("resolution") or ""):
        larg, alt = int(m[1]), int(m[2])
        f["resolucao"] = 2160 if larg > 2600 or alt > 1500 else 1080 if larg > 1300 or alt > 730 else 720 if larg > 900 or alt > 580 else 480
    vc = (mi.get("videoCodec") or "").lower()
    f["codec"] = "hevc" if "265" in vc or "hevc" in vc else "av1" if "av1" in vc else "h264" if "264" in vc or "avc" in vc else f["codec"]
    if mi.get("videoDynamicRangeType"): f["hdr"] = mi["videoDynamicRangeType"].lower()
    if mi.get("audioLanguages") is not None and mi.get("audioLanguages") != "":
        au = [x for x in mi["audioLanguages"].lower().split("/") if x]
        f["audio_pt"], f["prova_audio"] = ("sim" if set(au) & PT else "nao"), "arquivo"
        f["dual"], f["audios"] = len(set(au)) > 1, au
        if set(au) == {"und"}: f["audio_pt"] = "?"
    if mi.get("subtitles") is not None and mi:
        su = [x for x in (mi.get("subtitles") or "").lower().split("/") if x]
        if set(su) & PT: f["legenda_pt"], f["prova_legenda"] = "sim", "arquivo"
        elif not (saber and f["grupo"] and (saber("grupo", f["grupo"]) or {}).get("hardsub")):  # legenda queimada não aparece no ffprobe
            f["legenda_pt"], f["prova_legenda"] = "nao", "arquivo"
        f["legendas"] = su
    return f


# ------------------------------------------------------------------ numeração
ROMANOS = {"ii": 2, "iii": 3, "iv": 4, "v": 5}
RX_EPIS = re.compile(r"\bepis[oó]dio\s*(\d{1,4})\b", _I)
RX_NUM = [re.compile(r"\b[ST](\d{1,2})[ ._-]?E(\d{1,4})(?:[ ._-]?(?:-|~|E)[ ._-]?E?(\d{1,4}))?\b", _I),
          re.compile(r"\b(\d{1,2})x(\d{2,3})()\b", _I)]
RX_TEMP = [re.compile(r"\b(\d{1,2})\s?[ªa°º]\s*temporada\b", _I), re.compile(r"\btemporada\s*(\d{1,2})\b", _I), re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\s+season\b", _I),
           re.compile(r"\bseason\s*(\d{1,2})\b", _I), re.compile(r"\b[ST](\d{1,2})\b(?!E\d)", _I)]
RX_VARIAS = re.compile(r"\b[ST]\d{1,2}\s?(?:[-~+&]|a|e|to)\s?[ST]\d{1,2}\b(?!E)|\b\d{1,2}(?:\s?[ªa°º]\s*(?:a|à|e|até|-|&)|\s*(?:a|à|e|até))\s*\d{1,2}\s?[ªa°º]\s*temporadas?\b"
                       r"|\b(?:temporadas|seasons)\s*\d{1,2}\s*(?:a|à|e|até|to|and|-|~|&)\s*\d{1,2}\b"
                       r"|\b(?:temporada|season)\s*\d{1,2}(?:\s(?:a|à|e|até|to|and|&)\s|[-~])\d{1,2}\b|\b[ST]\d{1,2}[-~+&]\d{1,2}\b|\b[ST]\d{1,2}[ .][ST]\d{1,2}\b", _I)  # pacote com mais de uma temporada
RX_ABS = re.compile(r"(?:\s-\s|\bE(?:p(?:is[oó]dio)?)?[ .]?)(\d{1,4})(?:v\d)?(?=\s*(?:[\[(]|$|END\b))", _I)


def numeros(titulo):
    """(temporada, [episódios], absoluto) escritos no título, por padrões brasileiros e internacionais."""
    t = RX_TAGS.sub("", limpar(titulo))
    for rx in RX_NUM:
        if m := rx.search(t):
            i, f = int(m[2]), int(m[3] or m[2])
            return int(m[1]), list(range(i, f + 1)) if i <= f <= i + 60 else [i], None
    temp = next((int(m[1]) for rx in RX_TEMP if (m := rx.search(t))), None)
    if temp is not None and (m := RX_EPIS.search(t)): return temp, [int(m[1])], None
    ab = RX_ABS.search(t)
    return temp, [], int(ab[1]) if ab else None


def contraria_temporada(titulo, t):
    """O título escreve uma temporada e nada nele aponta para `t`? ("X II S01" e "2nd Season S01" valem como a 2)"""
    limpo = RX_TAGS.sub("", limpar(titulo))
    escritas = {numeros(titulo)[0], *(int(m[1]) for rx in RX_TEMP for m in rx.finditer(limpo))} - {None}
    return bool(escritas) and t not in escritas | {ROMANOS[p] for p in normal(limpo).split() if p in ROMANOS}


def normal(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s.replace("'", "")).strip()


def nomes(o):
    """Nomes da obra que dá para comparar. Em outro alfabeto só sobrariam os números: "Этот глупый... (2023)" viraria "2023"."""
    todos = [o["title"], o.get("originalTitle") or "", *(x["title"] for x in o.get("alternateTitles") or [])]
    return [n for n in todos if not any(c.isalpha() and not unicodedata.name(c, "").startswith(("LATIN", "MODIFIER")) for c in unicodedata.normalize("NFKD", n))]


def peso(f, horas):
    """Tamanho por hora em palavras: o modelo pequeno erra a conta quando recebe só números."""
    if not f["tamanho"] or not f["resolucao"]: return "desconhecido"
    g = f["tamanho"] / 1e9 / max(horas, .1) / {"hevc": 1, "av1": .8}.get(f["codec"], 1.9) / {2160: 3.2, 1440: 1.6, 1080: 1, 720: .5}.get(f["resolucao"], .3)
    return "comprimido demais, perde qualidade" if g < .4 else "bom, econômico" if g < 1.6 else "bom, folgado" if g < 4 else "pesado" if g < 8 else "exagerado"
