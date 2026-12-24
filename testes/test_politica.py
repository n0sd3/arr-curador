from app import leitor, politica as p

T = "Em anime, sem português só com minha aprovação. Nada do BJ-Share. Prefiro HEVC."


def test_regra_inventada_e_descartada():
    r = p.validar({"obrigatorias": [{"campo": "audio_ou_legenda_pt", "valor": "sim", "acao": "perguntar", "trecho": "sem português só com minha aprovação"},
                                    {"campo": "proibir_codec", "valor": "h264", "acao": "rejeitar", "trecho": "nunca H.264"},
                                    {"campo": "resolucao_minima", "valor": "abc", "acao": "rejeitar", "trecho": "Prefiro HEVC"}], "pesos": {"audio_pt": 99}}, T)
    assert [x["campo"] for x in r["obrigatorias"]] == ["audio_ou_legenda_pt", "proibir_fonte"]
    assert len(r["descartadas"]) == 2 and r["pesos"]["audio_pt"] == 10


def pol(*regras, **pesos): return {"obrigatorias": [dict(campo=c, valor=v, acao=a, trecho="") for c, v, a in regras], "pesos": {**p.PESOS, **pesos}, "upgrade": {"permitir": True, "ganho_minimo": 6}}


def test_restricoes():
    f = lambda t, gb=2, **k: leitor.fatos(t, gb * 1e9, 10, **k)
    q = pol(("audio_ou_legenda_pt", "sim", "perguntar"), ("proibir_indexador", "BJ-Share", "rejeitar"), ("tamanho_maximo_gb", "3", "rejeitar"), ("resolucao_minima", "720", "rejeitar"))
    v = lambda t, n=1, **k: [a for a, _ in p.violacoes(q, f(t, **k), t, n)]
    assert v("X S01E01 1080p LEGENDADO") == []
    assert v("X S01E01 1080p") == ["perguntar"]
    assert v("X S01E01 1080p LEGENDADO", indexador="BJ-Share") == ["rejeitar"]
    assert v("X S01E01 1080p LEGENDADO", gb=9) == ["rejeitar"] and v("X S01 1080p LEGENDADO", 12, gb=30) == []  # pacote: limite por episódio
    assert v("X S01E01 LEGENDADO") == ["rejeitar"]


def test_valores_escritos_como_pessoa():
    t = "nunca x265, nunca web-dl, nada do bj share, sem censura não quero, nunca vp9"
    r = p.validar({"obrigatorias": [{"campo": c, "valor": v, "acao": "rejeitar", "trecho": t[:9]} for c, v in
                                    (("proibir_codec", "x265"), ("proibir_fonte", "web-dl"), ("proibir_indexador", "bj share"), ("proibir_termo", "sem censura"), ("proibir_codec", "vp9"))]}, t)
    assert [x["valor"] for x in r["descartadas"]] == [None]
    v = lambda t, i="": [m for _, m in p.violacoes(r, leitor.fatos(t, 10**9, 5, i), t)]
    assert "codec proibido: hevc" in v("X 1080p x265") and "fonte proibida: webdl" in v("X 1080p WEB-DL H.264")
    assert v("X H.264", "BJ-Share") and v("X.SEM.CENSURA.H.264") and not v("X 1080p BluRay H.264")
    q = pol(("proibir_termo", "ts", "rejeitar")); assert p.violacoes(q, leitor.fatos("Monsters"), "Monsters") == []


def test_fato_desconhecido_em_regra_obrigatoria_pergunta():
    q = pol(("tamanho_maximo_gb", "3", "rejeitar"), ("proibir_codec", "av1", "rejeitar"), ("resolucao_maxima", "1080", "rejeitar"))
    assert [a for a, _ in p.violacoes(q, leitor.fatos("X S01E01"), "X S01E01")] == ["perguntar"] * 3


def test_nota_ordena_pelas_preferencias():
    q, u = pol(audio_pt=10, hevc=6), lambda t, gb=2, s=20: p.utilidade(q, leitor.fatos(t, gb * 1e9, s), 1)
    assert u("X 1080p DUBLADO H.264") > u("X 1080p LEGENDADO HEVC") > u("X 1080p H.264")
    assert u("X 1080p LEGENDADO HEVC") > u("X 1080p LEGENDADO H.264")
    assert u("X 1080p LEGENDADO", s=20) > u("X 1080p DUBLADO", s=0)  # sem seeder não baixa
    assert u("X 1080p DUBLADO", gb=3) > u("X 1080p DUBLADO", gb=40)
    assert 1 <= u("X") <= 98
