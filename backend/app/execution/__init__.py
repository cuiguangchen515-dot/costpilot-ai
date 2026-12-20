"""M3.4 五模块抽取：真实 EDA 执行能力的可复用封装。

模块边界：
  - project_manager       工程创建/打开/保存/关闭、图页解析
  - component_placer      真实库器件绑定、放置、位号/参数与快照
  - schematic_router      引脚坐标、正交规划、冲突预检、真实建线与几何核对
  - netlist_validator     实际网表读取、逐引脚比较、交点判定
  - persistence_validator 关闭/重开前后对象与哈希比较

所有模块只调用真实 EDA API；失败时抛出带 ``terminal_state`` 的异常。
"""
from .cli import (
    CliRecord,
    EdaCli,
    ExecutionModuleError,
    InvalidInputError,
    UnsupportedError,
    ValidationFailedError,
    read_json,
    render_template,
    sha256_file,
    write_json,
)
from .component_placer import ComponentSpec, place_all, resolve_device, snapshot_components
from .netlist_validator import (
    build_actual,
    compare,
    enumerate_crossings,
    expected_from_plan,
    read_actual,
    validate as validate_netlist,
)
from .persistence_validator import diff as diff_persistence
from .persistence_validator import reopen, snapshot, validate as validate_persistence
from .project_manager import (
    PROJECT_ROOT,
    ProjectRef,
    close,
    create_project,
    ensure_schematic_page,
    open_project,
    save,
)
from .schematic_router import (
    build_routes,
    create as create_wires,
    parse_esch_lines,
    plan as plan_wires,
    precheck,
    verify_geometry,
    wire_summary,
)

__all__ = [
    "CliRecord",
    "ComponentSpec",
    "EdaCli",
    "ExecutionModuleError",
    "InvalidInputError",
    "PROJECT_ROOT",
    "ProjectRef",
    "UnsupportedError",
    "ValidationFailedError",
    "build_actual",
    "build_routes",
    "close",
    "compare",
    "create_project",
    "create_wires",
    "diff_persistence",
    "ensure_schematic_page",
    "enumerate_crossings",
    "expected_from_plan",
    "open_project",
    "parse_esch_lines",
    "place_all",
    "plan_wires",
    "precheck",
    "read_actual",
    "read_json",
    "render_template",
    "reopen",
    "resolve_device",
    "save",
    "sha256_file",
    "snapshot",
    "snapshot_components",
    "validate_netlist",
    "validate_persistence",
    "verify_geometry",
    "wire_summary",
    "write_json",
]
