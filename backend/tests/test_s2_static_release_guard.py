from app.manufacturing.ldo import build_jlc_epro2, validate_ldo_epro2

def test_static_ldo_is_not_editable_schematic_release(tmp_path):
    p = tmp_path / 'ldo.epro2'
    build_jlc_epro2(2, p)
    result = validate_ldo_epro2(p, 2)
    assert result['status'] == 'CONDITIONAL'
    assert result['scope'] == 'STATIC_PCB_REFERENCE_ONLY_NOT_EDITABLE_SCHEMATIC'
    assert 'NATIVE_SCHEMATIC_REQUIRED' in result['blocking_items']


def test_supplied_uuid_strings_are_not_native_model_proof(tmp_path):
    p = tmp_path / 'ldo.epro2'
    models = {r: 'a' * 32 for r in ('J1','J2','C1','C2','U1')}
    build_jlc_epro2(2, p, model_bindings=models)
    result = validate_ldo_epro2(p, 2, model_bindings=models)
    assert result['status'] == 'CONDITIONAL'
    assert result['three_d']['status'] == 'STATIC_MATCH_ONLY'
    assert '3D_MODEL_UNVERIFIED' in result['blocking_items']
