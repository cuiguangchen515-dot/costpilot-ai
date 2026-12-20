"""冻结的 EDA 系统库快照与器件查询。

快照由 ``scripts/m3_1/build_catalog.py`` 从 M3.0 验证过的真实接口导出：
  lib_Device.search → lib_Device.get → lib_Symbol.getGeometry → lib_Footprint.getGeometry

M3.1 只读快照，不连接 EDA；这样计划生成是确定性的、可回放的，且不依赖
编辑器启动时序。快照中的 UUID/引脚/焊盘全部来自真实系统库。
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

CATALOG_PATH = Path(__file__).resolve().parent / "catalog" / "eda_library_snapshot.json"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CatalogPin(_Strict):
    number: str
    name: str
    x: float
    y: float
    side: str
    length: float
    direction: str


class CatalogPad(_Strict):
    number: str
    x: float
    y: float
    width: float
    height: float
    shape: str
    plated: bool


class CatalogMapping(_Strict):
    symbol_pin_count: int
    footprint_pad_count: int
    symbol_pin_numbers: list[str]
    footprint_pad_numbers: list[str]
    numbers_equal: bool
    missing_in_footprint: list[str] = Field(default_factory=list)
    extra_in_footprint: list[str] = Field(default_factory=list)


class CatalogDevice(_Strict):
    key: str
    name: str
    role: str
    device_uuid: str
    library_uuid: str
    symbol_uuid: str
    symbol_name: str
    footprint_uuid: str
    footprint_name: str
    manufacturer: str
    manufacturer_part: str
    supplier: str
    supplier_part: str
    part_class: str
    description: str
    properties: dict[str, str] = Field(default_factory=dict)
    pins: list[CatalogPin]
    pads: list[CatalogPad]
    mapping: CatalogMapping

    def prop(self, name: str, default: str = "") -> str:
        return self.properties.get(name, default)

    @property
    def value_text(self) -> str:
        return self.prop("Value")


class CatalogSource(_Strict):
    interface: str
    library_uuid: str
    raw_logs: list[str]
    note: str = ""


class LibraryCatalog(_Strict):
    schema_version: str
    captured_at: str
    source: CatalogSource
    devices: list[CatalogDevice]
    file_sha256: str = ""

    def by_key(self, key: str) -> CatalogDevice:
        for d in self.devices:
            if d.key == key:
                return d
        raise KeyError(f"catalog device not found: {key}")

    def by_role(self, role: str) -> list[CatalogDevice]:
        return sorted((d for d in self.devices if d.role == role), key=lambda d: d.key)


def load_catalog(path: Path | str = CATALOG_PATH) -> LibraryCatalog:
    raw = Path(path).read_bytes()
    catalog = LibraryCatalog.model_validate(json.loads(raw.decode("utf-8")))
    catalog.file_sha256 = hashlib.sha256(raw).hexdigest()
    return catalog


# --------------------------------------------------------------------------- #
# SI 值解析（电阻 Ω / 电容 F），只支持快照中出现的常规写法
# --------------------------------------------------------------------------- #
_SI_RE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([fpnumkKMGT]?)\s*(?:Ω|ohm|F|Hz)?\s*$", re.IGNORECASE)
_SI_FACTORS = {
    "": 1.0,
    "p": 1e-12,
    "n": 1e-9,
    "u": 1e-6,
    "m": 1e-3,
    "k": 1e3,
    "K": 1e3,
    "M": 1e6,
    "G": 1e9,
    "T": 1e12,
    "f": 1e-15,
    "F": 1e-15,
}


def parse_si_value(text: str) -> float:
    """把 ``10kΩ`` / ``220Ω`` / ``10uF`` / ``10nF`` 解析为基准单位数值。"""
    m = _SI_RE.match(text or "")
    if not m:
        raise ValueError(f"cannot parse SI value: {text!r}")
    number = float(m.group(1))
    prefix = m.group(2) or ""
    # 大写 F 在电容值里是单位，不应被当成 femto 前缀；只有前缀 F 不常见，这里忽略。
    factor = _SI_FACTORS.get(prefix, 1.0)
    return number * factor


def resistance_ohm(device: CatalogDevice) -> float:
    return parse_si_value(device.value_text)


def capacitance_farad(device: CatalogDevice) -> float:
    return parse_si_value(device.value_text)


def nearest_resistor(catalog: LibraryCatalog, ideal_ohm: float) -> CatalogDevice:
    """按对数距离选择最接近理想值的库电阻；并列时取较小阻值再按 key 排序。"""
    candidates = catalog.by_role("resistor")
    if not candidates:
        raise ValueError("catalog has no resistor")

    def score(d: CatalogDevice) -> tuple[float, float, str]:
        r = resistance_ohm(d)
        return (abs(math.log(r / ideal_ohm)), r, d.key)

    return min(candidates, key=score)


def largest_resistor_at_most(catalog: LibraryCatalog, max_ohm: float) -> CatalogDevice:
    """选择不超过上限的最大阻值（用于限流电阻：保证最小电流）。"""
    candidates = [d for d in catalog.by_role("resistor") if resistance_ohm(d) <= max_ohm]
    if not candidates:
        raise ValueError(f"no resistor <= {max_ohm} ohm in catalog")
    return max(candidates, key=lambda d: (resistance_ohm(d), d.key))


__all__ = [
    "CATALOG_PATH",
    "CatalogDevice",
    "CatalogMapping",
    "CatalogPad",
    "CatalogPin",
    "LibraryCatalog",
    "capacitance_farad",
    "largest_resistor_at_most",
    "load_catalog",
    "nearest_resistor",
    "parse_si_value",
    "resistance_ohm",
]
