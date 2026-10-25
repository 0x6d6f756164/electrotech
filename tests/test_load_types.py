from math import sqrt
from pytest import approx, raises
from app.load_types import BY_KEY, LOAD_TYPES, make_circuit
from engine.installation import Source

SRC = Source()          # 3-phase, 230 / 398 V


def values(**over):
    base = dict(name="", board="", count="1", length="20", material="Cu", phase="L1", max_drop="5", hours="0")
    base.update(over)
    return base


def motor3(**over):
    return values(**dict(dict(p_mech="7.5", eta="90", cos_phi="0.85", u_winding="400"), **over))


def test_three_phase_motor_uses_electrical_power_and_count():
    c = make_circuit("motor3", motor3(count="2"), SRC)
    assert c.phases == 3 and c.name == "Moteur triphasé" and c.board == "Principal"
    assert c.power.p_kw == approx(2 * 7.5 / 0.9) and c.power.s_kva == approx(2 * 7.5 / 0.9 / 0.85)
    assert c.note == "Couplage triangle"                      # 400 V windings on a 398 V line voltage


def test_efficiency_accepts_percent_or_fraction():
    a = make_circuit("motor3", motor3(eta="90"), SRC)
    b = make_circuit("motor3", motor3(eta="0.9"), SRC)
    assert a.power.p_kw == approx(b.power.p_kw)


def test_motor_connection_is_deduced_from_the_winding_voltage():
    assert make_circuit("motor3", motor3(u_winding="230"), SRC).note == "Couplage étoile"
    with raises(ValueError) as e:
        make_circuit("motor3", motor3(u_winding="690"), SRC)
    assert "incompatible" in str(e.value)


def test_single_phase_motor_needs_matching_voltage():
    ok = values(p_mech="1.5", eta="75", cos_phi="0.8", u_winding="230")
    assert make_circuit("motor1", ok, SRC).phases == 1
    with raises(ValueError):
        make_circuit("motor1", dict(ok, u_winding="400"), SRC)


def test_three_phase_load_on_a_single_phase_source_is_refused():
    with raises(ValueError) as e:
        make_circuit("motor3", motor3(), Source(phases=1))
    assert "monophasée" in str(e.value)


def test_lighting_defaults_to_3_percent_drop_and_led_power():
    t = BY_KEY["led"]
    assert t.default_drop == 3.0 and BY_KEY["motor3"].default_drop == 5.0
    c = make_circuit("led", values(count="20", p_w="18", cos_phi="0.9", max_drop="3"), SRC)
    assert c.power.p_kw == approx(20 * 0.018) and c.power.cos_phi == approx(0.9) and c.max_drop_pct == 3


def test_sockets_apply_the_rated_current_and_utilization_factor():
    c = make_circuit("socket", values(count="10", i_a="16", cos_phi="0.9", ku="0.5"), SRC)
    assert c.power.p_kw == approx(10 * (16 * 230 / 1000 * 0.9) * 0.5)


def test_misc_load_can_be_three_phase():
    c = make_circuit("misc", values(p_kw="30", cos_phi="0.8", phases="3"), SRC)
    assert c.phases == 3 and c.power.s_kva == approx(37.5)


def test_errors_name_the_faulty_field():
    for bad, expected in [(motor3(count="0"), "Nombre d'unités"), (motor3(count="2.5"), "Nombre d'unités"),
                          (motor3(cos_phi="1.2"), "cos φ"), (motor3(eta="10"), "Rendement"),
                          (motor3(length="abc"), "Longueur"), (motor3(material="or"), "Matériau")]:
        with raises(ValueError) as e:
            make_circuit("motor3", bad, SRC)
        assert expected in str(e.value), (bad, str(e.value))


def test_every_load_type_builds_from_its_own_defaults():
    """The dialog opens with the default values: they must all give a valid circuit."""
    for t in LOAD_TYPES:
        v = values(max_drop=str(t.default_drop), **{p.key: p.default for p in t.params})
        c = make_circuit(t.key, v, SRC)
        assert c.power.s_kva > 0
