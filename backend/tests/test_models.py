"""Unit tests for the unified engineering data model and its validators."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.models import (
    BOM,
    BOMItem,
    BoardOutline,
    Component,
    CopperArea,
    DesignConstraint,
    EngineeringChange,
    Footprint,
    Net,
    PCB,
    Pin,
    PlacedComponent,
    Project,
    Schematic,
    Track,
    ValidationResult,
    Via,
    new_id,
)
from app.models.enums import (
    ChangeStatus,
    ChangeType,
    CheckType,
    ConstraintType,
    Layer,
    NetClass,
    ValidationStatus,
)


def _build_valid_project() -> Project:
    """A fully-populated, internally-consistent project used as a baseline."""
    pid = new_id()
    sch = Schematic(project_id=pid, name="Schematic1", page_index=0)
    r1 = Component(
        schematic_id=sch.id, designator="R1", comment="10kΩ", value="10kΩ",
        manufacturer_part="0603WAF1002T5E", supplier_part="C25804", x=100, y=100,
    )
    c1 = Component(
        schematic_id=sch.id, designator="C1", comment="10uF", value="10uF",
        manufacturer_part="CL21A106KAYNNNE", supplier_part="C15850", x=300, y=100,
    )
    n5v = Net(schematic_id=sch.id, name="5V", net_class=NetClass.POWER)
    ngnd = Net(schematic_id=sch.id, name="GND", net_class=NetClass.GROUND)
    r1_pin = Pin(component_id=r1.id, pin_number="1", name="5V", net_id=n5v.id)
    c1_pin = Pin(component_id=c1.id, pin_number="1", name="GND", net_id=ngnd.id)
    n5v.pin_ids = [r1_pin.id]
    ngnd.pin_ids = [c1_pin.id]
    sch.components = [r1, c1]
    sch.nets = [n5v, ngnd]

    pcb = PCB(project_id=pid, name="PCB1", layer_count=2)
    outline = BoardOutline(
        pcb_id=pcb.id, shape="polygon",
        points=[{"x": 0, "y": 0}, {"x": 50, "y": 0}, {"x": 50, "y": 30}, {"x": 0, "y": 30}],
    )
    placed = PlacedComponent(pcb_id=pcb.id, component_id=r1.id, designator="R1",
                             x=10.0, y=10.0, layer=Layer.TOP, footprint_name="0603")
    track = Track(pcb_id=pcb.id, net="5V", layer=Layer.TOP,
                  x1=10, y1=10, x2=20, y2=10, width=0.254)
    via = Via(pcb_id=pcb.id, net="5V", x=20, y=10)
    pour = CopperArea(pcb_id=pcb.id, net="GND", layer=Layer.BOTTOM,
                      points=[{"x": 0, "y": 0}, {"x": 50, "y": 0}, {"x": 50, "y": 30}])
    pcb.board_outline = outline
    pcb.components = [placed]
    pcb.tracks = [track]
    pcb.vias = [via]
    pcb.copper_areas = [pour]

    bom = BOM(project_id=pid, items=[
        BOMItem(line_no=1, quantity=1, designators=["R1"], comment="10kΩ",
                footprint="0603", manufacturer_part="0603WAF1002T5E",
                supplier_part="C25804", unit_price=0.0017, stock=9237300),
    ])
    constraint = DesignConstraint(type=ConstraintType.ELECTRICAL, scope="net:5V",
                                  key="max_current", value="2A", hard=True)
    change = EngineeringChange(project_id=pid, type=ChangeType.CREATE,
                               description="initial design", status=ChangeStatus.APPLIED)
    validation = ValidationResult(project_id=pid, check_type=CheckType.DRC,
                                  status=ValidationStatus.PASS, summary="no errors")

    return Project(
        id=pid, name="Breathing LED", description="555 test",
        schematics=[sch], pcbs=[pcb], bom=bom,
        constraints=[constraint], changes=[change], validations=[validation],
    )


# ---- happy path ----------------------------------------------------------
def test_build_valid_project_has_expected_structure():
    p = _build_valid_project()
    assert p.id
    assert len(p.schematics) == 1
    assert len(p.schematics[0].components) == 2
    assert len(p.schematics[0].nets) == 2
    assert p.pcbs[0].tracks[0].width == 0.254
    assert p.bom is not None and p.bom.total_cost == 0.0017
    assert p.validations[0].passed is True


def test_project_json_round_trip_preserves_ids_and_structure():
    p = _build_valid_project()
    data = p.model_dump(mode="json")
    restored = Project.model_validate(data)
    assert restored.id == p.id
    assert restored.schematics[0].id == p.schematics[0].id
    assert restored.schematics[0].components[0].designator == "R1"
    assert restored.pcbs[0].tracks[0].net == "5V"
    assert restored.bom.items[0].unit_price == 0.0017
    assert restored.bom.total_cost == p.bom.total_cost


def test_bom_line_total_and_total_cost():
    bom = BOM(project_id="proj0001", items=[
        BOMItem(line_no=1, quantity=2, unit_price=0.0014),
        BOMItem(line_no=2, quantity=1, unit_price=None),
    ])
    assert bom.items[0].line_total == 0.0028
    assert bom.items[1].line_total is None
    assert bom.total_cost == 0.0028


def test_component_lookup_by_designator():
    p = _build_valid_project()
    assert p.schematics[0].component_by_designator("R1") is not None
    assert p.schematics[0].component_by_designator("RX") is None


# ---- validator rejections ------------------------------------------------
def test_duplicate_designator_rejected():
    sch = Schematic(project_id="proj0001", name="s")
    sch.components = [
        Component(schematic_id=sch.id, designator="R1"),
        Component(schematic_id=sch.id, designator="R1"),
    ]
    with pytest.raises(ValidationError, match="duplicate designator"):
        Schematic.model_validate(sch.model_dump())


def test_duplicate_net_name_rejected():
    sch = Schematic(project_id="proj0001", name="s")
    sch.nets = [
        Net(schematic_id=sch.id, name="N1"),
        Net(schematic_id=sch.id, name="N1"),
    ]
    with pytest.raises(ValidationError, match="duplicate net name"):
        Schematic.model_validate(sch.model_dump())


def test_empty_designator_rejected():
    with pytest.raises(ValidationError):
        Component(schematic_id="sheet001", designator="")


def test_empty_pin_number_rejected():
    with pytest.raises(ValidationError):
        Pin(component_id="comp0001", pin_number=" ")


def test_track_width_must_be_positive():
    with pytest.raises(ValidationError):
        Track(pcb_id="board001", x1=0, y1=0, x2=1, y2=1, width=0)


def test_polygon_outline_needs_three_points():
    with pytest.raises(ValidationError, match=">= 3 points"):
        BoardOutline(pcb_id="board001", shape="polygon", points=[{"x": 0, "y": 0}, {"x": 1, "y": 1}])


def test_track_ownership_mismatch_rejected():
    pcb = PCB(project_id="proj0001", name="b")
    pcb.tracks = [Track(pcb_id="other001", x1=0, y1=0, x2=1, y2=1)]
    with pytest.raises(ValidationError, match="pcb_id mismatch"):
        PCB.model_validate(pcb.model_dump())


def test_component_schematic_ownership_mismatch_rejected():
    sch = Schematic(project_id="proj0001", name="s")
    sch.components = [Component(schematic_id="other001", designator="R1")]
    with pytest.raises(ValidationError, match="schematic_id mismatch"):
        Schematic.model_validate(sch.model_dump())


def test_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        Component(schematic_id="sheet001", designator="R1", unexpected_field=1)
