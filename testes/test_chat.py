from app.chat import some


def test_mostra_o_que_some_da_preferencia():
    antes = "Prefiro dublado. Prefira HEVC, mas não sacrifique qualidade excessivamente. Aceite 1080p."
    assert some(antes, "Prefiro dublado. Prefira HEVC em tudo. Aceite 1080p.") == ["Prefira HEVC, mas não sacrifique qualidade excessivamente."]
    assert some(antes, antes + " Nunca AV1.") == [] and some("", "x") == []
