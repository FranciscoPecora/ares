from src.baselines import b0, b1, capabilities, pattern


def test_prefix_and_whole_word():
    p = pattern(("arme", "wojsk*", "armed forces"))
    assert p.search("Fourniture d'arme légère")
    assert not p.search("armement")  # whole word only
    assert p.search("dla Sił Zbrojnych i wojskowych")
    assert p.search("support to the Armed  Forces")
    assert not p.search("swojskie")  # prefix must start a word


def test_b0_any_code():
    assert b0(["45000000", "35120000"])
    assert not b0(["45000000"])
    assert not b0([])


def test_b1_multilingual_and_false_friends():
    assert b1("Lieferung von Munition für die Bundeswehr")
    assert b1("Dostawa amunicji")
    assert b1("Suministro de municiones")
    assert not b1("Suministro de armarios metálicos")  # 'arma' is not a term
    assert not b1("Asennustyöt")  # Finnish 'ase' is not a term


def test_capabilities():
    caps = capabilities("Maintenance of radar systems on frigates")
    assert {"naval", "c4isr_electronics", "mro_logistics"} <= set(caps)
    assert capabilities("") == []
