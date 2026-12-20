"""EasyEDA / 嘉立创EDA adapter interface + the local HTTP-bridge implementation.

The bridge is a small local server (easyeda-api skill) that exposes the EDA
editor's JS API over HTTP on port 49620. This adapter wraps it. It is REAL
code that talks to the running bridge — but it does NOT assume the bridge or
EDA is always up: `is_available()` degrades gracefully.

Verified capabilities of the bridge (2026-12-04, project AI生态热身赛_冒烟_555):
  - read project doc tree (getCurrentProjectInfo)
  - read schematic components / nets
  - read PCB components
  - create schematic components / net labels
  - create PCB traces (layer 1 = TOP), re-read verifies
  - export BOM (getBomFile) and Gerber (getGerberFile) to disk, no modal
  - autoRouting() returns success but routes 0 nets (engine unusable)
  - board outline cannot be created on BOARD_OUTLINE layer via API
See docs/architecture.md and the sibling CircuitPilot-AI probe reports.
"""
from .client import BridgeEasyEDAAdapter, EasyEDAHealth

__all__ = ["BridgeEasyEDAAdapter", "EasyEDAHealth"]
