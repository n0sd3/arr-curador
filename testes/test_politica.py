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


def test_nota_ordena_pelas_preferencias():
    q, u = pol(audio_pt=10, hevc=6), lambda t, gb=2, s=20: p.utilidade(q, leitor.fatos(t, gb * 1e9, s), 1)
    assert u("X 1080p DUBLADO H.264") > u("X 1080p LEGENDADO HEVC") > u("X 1080p H.264")
    assert u("X 1080p LEGENDADO HEVC") > u("X 1080p LEGENDADO H.264")
    assert u("X 1080p LEGENDADO", s=20) > u("X 1080p DUBLADO", s=0)  # sem seeder não baixa
    assert u("X 1080p DUBLADO", gb=3) > u("X 1080p DUBLADO", gb=40)
    assert 1 <= u("X") <= 98
