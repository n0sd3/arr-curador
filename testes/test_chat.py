from app.chat import some


def test_mostra_o_que_some_da_preferencia():
    antes = "Prefiro dublado. Prefira HEVC, mas não sacrifique qualidade excessivamente. Aceite 1080p."
    assert some(antes, "Prefiro dublado. Prefira HEVC em tudo. Aceite 1080p.") == ["Prefira HEVC, mas não sacrifique qualidade excessivamente."]
    assert some(antes, antes + " Nunca AV1.") == [] and some("", "x") == []


def test_conversa_nao_acha_filme_so_pelo_ano():
    """O nome russo "... (2023)" virava só "2023" e qualquer frase com o ano citava este filme."""
    import asyncio
    from types import SimpleNamespace as N
    from app.chat import conversar
    async def obras(): return [{"title": "Rascal", "tmdbId": 1, "alternateTitles": [{"title": "Этот глупый свин (2023)"}]}]
    vistos = []
    async def ia(sis, usr, *a, **k): vistos.append(usr); raise RuntimeError
    m = N(arrs={"radarr": N(_mem={}, obras=obras)}, db=N(x=lambda *a: []), opcao=lambda k: None, escopos=lambda *a: ["global", "tipo:anime", "obra:radarr:1"])
    for frase in ("quero ajustar o filme de 2023", "quero ajustar Rascal"):
        try: asyncio.run(conversar(m, N(json=ia), frase, []))
        except RuntimeError: pass
    assert ["obra:radarr:1" in v for v in vistos] == [False, True]
