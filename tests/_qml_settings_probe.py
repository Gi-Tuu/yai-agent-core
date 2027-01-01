"""Subprocess probe for #221: open SettingsPopover inside Panel.qml offscreen and assert wiring.

Run by pytest in a separate process so Qt teardown cannot crash the main test process.
"""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QML_DIR = ROOT / "shell" / "desktop" / "qml"
PANEL = QML_DIR / "Panel.qml"
# 顶栏 RowLayout 的宽度随字体度量变化（离屏下只有随包 JetBrains Mono、中文走缺字回退，
# 实测顶栏 445px，比真机面板的 424 还宽）；窗口给足宽度，齿轮才稳定落在窗口内。
WINDOW_W, WINDOW_H = 720, 620

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# 与 Windows 真机一致（shell.desktop.app.configure_quick_backend）：软件渲染，不依赖 GPU；
# 这里直接覆盖而不是 setdefault——外部若设了 GPU 后端，离屏下会退回 D3D11 并刷一屏告警。
os.environ["QT_QUICK_BACKEND"] = "software"
# offscreen 平台没有系统字体库；指向随包 JetBrains Mono（同 app.py 注册的那两份），
# 文本度量才不随机器漂移。
os.environ.setdefault("QT_QPA_FONTDIR", str(ROOT / "shell" / "desktop" / "fonts"))

from PySide6.QtCore import Property, QObject, QPointF, Qt, QUrl, Signal, Slot  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlComponent, QQmlEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402
from PySide6.QtQuickControls2 import QQuickStyle  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402


class Workbench(QObject):
    """Panel.qml / SettingsPopover.qml 读写的 workbench 成员的最小替身。

    契约与真实 ``WorkbenchRuntime`` 一致：setter 改状态后发对应 notify 信号；
    另外把 QML 每次调用的 setter / 动作记到 ``calls``，供"开关确实调到 workbench"断言。
    """

    stateChanged = Signal()
    crossCoreChanged = Signal()
    autoCollapseChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        #: QML 每调一次 setter / 动作记一条 (方法名, 参数)
        self.calls: list[tuple[str, object]] = []
        self._edges: list[dict] = []
        self._sid = "sales"
        # 初值刻意各不相同：两个 Toggle、两行 MenuRow 才能靠值区分开，绑定接错时对不上。
        self._core_enabled = True
        self._auto_collapse = False
        self._code_vault_available = False
        self._learning_available = True

    # ---------- SettingsPopover 绑定的可变状态 ----------

    @Property(str, notify=stateChanged)
    def activeSpecialistId(self) -> str:
        return self._sid

    @Property(bool, notify=stateChanged)
    def activeCoreEnabled(self) -> bool:
        return self._core_enabled

    @Property(str, notify=stateChanged)
    def activePermissionMode(self) -> str:
        return "partial"

    @Property(bool, notify=autoCollapseChanged)
    def autoCollapse(self) -> bool:
        return self._auto_collapse

    @Property(bool, notify=stateChanged)
    def codeVaultAvailable(self) -> bool:
        return self._code_vault_available

    @Property(bool, notify=stateChanged)
    def learningAvailable(self) -> bool:
        return self._learning_available

    @Property("QVariantList", notify=crossCoreChanged)
    def crossCoreEdges(self) -> list[dict]:
        return self._edges

    # ---------- Panel.qml 其余部分的只读成员 ----------

    @Property("QVariantList", constant=True)
    def specialistModel(self) -> list[dict]:
        return []

    @Property(str, constant=True)
    def activeName(self) -> str:
        return "销售专员"

    @Property(bool, constant=True)
    def activeBusy(self) -> bool:
        return False

    @Property(bool, constant=True)
    def activeCanRetry(self) -> bool:
        return False

    @Property(str, constant=True)
    def activeRunMode(self) -> str:
        return "demo"

    @Property(str, constant=True)
    def activePendingKind(self) -> str:
        return ""

    @Property(str, constant=True)
    def activePendingPayload(self) -> str:
        return "{}"

    @Property(str, constant=True)
    def codeVault(self) -> str:
        return "{}"

    @Property(str, constant=True)
    def learningVault(self) -> str:
        return "{}"

    @Property(int, constant=True)
    def nebulaParticles(self) -> int:
        return 0

    # ---------- 模拟"别的入口"改了 workbench 状态（不算用户在弹层里的操作） ----------

    def update(
        self,
        *,
        auto_collapse: bool | None = None,
        code_vault_available: bool | None = None,
        learning_available: bool | None = None,
    ) -> None:
        if auto_collapse is not None and auto_collapse != self._auto_collapse:
            self._auto_collapse = auto_collapse
            self.autoCollapseChanged.emit()
        state_changed = False
        if code_vault_available is not None and code_vault_available != self._code_vault_available:
            self._code_vault_available = code_vault_available
            state_changed = True
        if learning_available is not None and learning_available != self._learning_available:
            self._learning_available = learning_available
            state_changed = True
        if state_changed:
            self.stateChanged.emit()

    # ---------- QML 会调用的 setter / 动作 ----------

    @Slot(bool)
    def setAutoCollapse(self, on: bool) -> None:
        self.calls.append(("setAutoCollapse", bool(on)))
        if bool(on) == self._auto_collapse:  # 真实实现：值没变就不发信号
            return
        self._auto_collapse = bool(on)
        self.autoCollapseChanged.emit()

    @Slot(bool)
    def setCoreEnabled(self, on: bool) -> None:
        self.calls.append(("setCoreEnabled", bool(on)))
        self._core_enabled = bool(on)
        self.stateChanged.emit()

    @Slot(str)
    def setPermissionMode(self, mode: str) -> None:
        self.calls.append(("setPermissionMode", mode))

    @Slot(str)
    def setActiveSpecialist(self, sid: str) -> None:
        if sid == self._sid:
            return
        self._sid = sid
        self.stateChanged.emit()

    @Slot()
    def requestQuit(self) -> None:
        self.calls.append(("requestQuit", None))

    @Slot()
    def openCodeVault(self) -> None:
        self.calls.append(("openCodeVault", None))

    @Slot()
    def openLearning(self) -> None:
        self.calls.append(("openLearning", None))

    # ---------- 以下本 probe 不触发，仅为与 Panel.qml 的引用对齐 ----------

    @Slot(str, result=bool)
    def startTask(self, _text: str) -> bool:
        return True

    @Slot()
    def cancel(self) -> None:
        pass

    @Slot(bool)
    def decide(self, _approved: bool) -> None:
        pass

    @Slot(str)
    def answer(self, _text: str) -> None:
        pass


def _of_type(item: QQuickItem, class_name: str) -> list[QQuickItem]:
    """按元类名找内联组件实例（SettingsPopover 里的 Toggle / MenuRow 没有 objectName）。"""
    return [
        child
        for child in item.findChildren(QQuickItem)
        if child.metaObject().className() == class_name
    ]


def _click_at(app: QGuiApplication, window: QQuickWindow, x: int, y: int) -> None:
    """在窗口坐标 (x, y) 合成一次左键点击（按下 + 抬起），走 QQuickWindow 的正常分发路径。"""
    QTest.mouseClick(
        window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPointF(x, y).toPoint()
    )
    app.processEvents()


def _click(app: QGuiApplication, window: QQuickWindow, item: QQuickItem) -> None:
    """点 item 的中心。Panel 根项贴着窗口左上角，场景坐标即窗口坐标。"""
    center = item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()
    _click_at(app, window, center.x(), center.y())


def _row_mouse_area(item: QQuickItem) -> QQuickItem:
    """MenuRow 的点击热区（PySide6 不暴露 QQuickMouseArea 类型，同样按元类名找）。"""
    areas = _of_type(item, "QQuickMouseArea")
    assert len(areas) == 1, [area.metaObject().className() for area in areas]
    return areas[0]


def _check(actual: object, expected: object, what: str) -> None:
    """严格断言（bool 用 is，避免 1/0、"true" 之类的假阳性混过）。"""
    assert actual is expected, f"{what}: expected {expected!r}, got {actual!r}"


def _last_call_is(workbench: Workbench, expected: tuple[str, object]) -> None:
    """断言 QML 刚刚调到 workbench 的就是这次 setter / 动作（且带对参数）。"""
    assert workbench.calls, f"workbench.{expected[0]}(...) was never called from QML"
    assert workbench.calls[-1] == expected, (
        f"expected last call {expected!r}, got {workbench.calls!r}"
    )


def main() -> None:
    """正常路径以 os._exit(0) 结束，不会返回。"""
    # 同 app.py：原生样式不允许定制 TextField.background，统一走 Basic。
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([])
    engine = QQmlEngine()
    engine.addImportPath(str(QML_DIR))
    workbench = Workbench()
    workbench.setParent(engine)
    engine.rootContext().setContextProperty("workbench", workbench)

    # 鼠标事件要经 QQuickWindow 分发：把 Panel 根项挂进一个离屏窗口（QtTest 的 window 重载）。
    window = QQuickWindow()
    window.resize(WINDOW_W, WINDOW_H)
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(PANEL)))
    panel = component.create(engine.rootContext())
    assert panel is not None, [error.toString() for error in component.errors()]
    panel.setParentItem(window.contentItem())
    window.show()
    for _ in range(100):  # offscreen 下首轮 processEvents 就会 exposed；这里只是保险
        app.processEvents()
        if window.isExposed():
            break
        QTest.qWait(10)
    assert window.isExposed(), "offscreen window never got exposed"

    popover = panel.findChild(QQuickItem, "settingsPopover")
    gear = panel.findChild(QQuickItem, "settingsGear")
    vault_layer = panel.findChild(QQuickItem, "vaultLayer")
    learning_layer = panel.findChild(QQuickItem, "learningLayer")
    found = (popover, gear, vault_layer, learning_layer)
    assert None not in found, "Panel.qml objectName not found"
    gear_center = gear.mapToScene(QPointF(gear.width() / 2, gear.height() / 2))
    assert 0 <= gear_center.x() < WINDOW_W and 0 <= gear_center.y() < WINDOW_H, (
        f"settings gear is outside the {WINDOW_W}x{WINDOW_H} window: {gear_center}"
    )

    # ---------- 绑定：弹层关着时也要跟着 workbench（打开瞬间显示的才是当前值） ----------
    _check(popover.property("visible"), False, "popover should start closed")

    toggles = _of_type(popover, "Toggle")
    assert len(toggles) == 2, [toggle.metaObject().className() for toggle in toggles]
    core_toggle, collapse_toggle = toggles  # QML 声明顺序：Core 启用 → 离开自动收回
    rows = _of_type(popover, "MenuRow")
    assert len(rows) == 2, [row.metaObject().className() for row in rows]
    code_row, learning_row = rows  # QML 声明顺序：代码工具 → 路由学习

    # 初值互不相同：绑定接错（例如两个开关接反）时这里就对不上
    _check(core_toggle.property("checked"), True, "Core toggle should mirror activeCoreEnabled")
    _check(collapse_toggle.property("checked"), False, "collapse toggle should mirror autoCollapse")
    _check(code_row.property("available"), False, "code row should mirror codeVaultAvailable")
    _check(learning_row.property("available"), True, "learning row should mirror learningAvailable")
    code_area, learning_area = _row_mouse_area(code_row), _row_mouse_area(learning_row)
    _check(code_area.property("enabled"), False, "unavailable code row must not be clickable")
    _check(learning_area.property("enabled"), True, "available learning row must be clickable")

    # workbench 侧一变（notify 信号）QML 就跟着变：是活绑定，不是加载时的初始拷贝
    workbench.update(auto_collapse=True, code_vault_available=True, learning_available=False)
    app.processEvents()
    _check(collapse_toggle.property("checked"), True, "collapse toggle should follow autoCollapse")
    _check(code_row.property("available"), True, "code row should follow codeVaultAvailable")
    _check(learning_row.property("available"), False, "learning row should track learningAvailable")
    _check(code_area.property("enabled"), True, "available code row must be clickable")
    _check(learning_area.property("enabled"), False, "unavailable learning row must not click")

    # ---------- 打开 / 关闭 ----------
    _click(app, window, gear)
    _check(popover.property("visible"), True, "gear click should open the popover")

    _click_at(app, window, 30, WINDOW_H - 30)  # 卡片外（卡片贴右上角）：遮罩关掉菜单
    _check(popover.property("visible"), False, "click outside the card should close the popover")

    _click(app, window, gear)
    _check(popover.property("visible"), True, "gear click should re-open the popover")
    workbench.setActiveSpecialist("notes")  # 标题栏专员标签点击后 workbench 发生的状态变化
    app.processEvents()
    _check(popover.property("visible"), False, "switching specialist should close the popover")

    # ---------- 切开关 → 调到 workbench 的 setter，属性随之变化 ----------
    assert workbench.calls == [], workbench.calls
    _click(app, window, gear)
    _click(app, window, collapse_toggle)
    _last_call_is(workbench, ("setAutoCollapse", False))
    _check(workbench.property("autoCollapse"), False, "setAutoCollapse should update the property")
    _check(collapse_toggle.property("checked"), False, "collapse toggle should flip off")
    _click(app, window, collapse_toggle)
    _last_call_is(workbench, ("setAutoCollapse", True))
    _check(workbench.property("autoCollapse"), True, "setAutoCollapse should update the property")
    _check(collapse_toggle.property("checked"), True, "collapse toggle should flip back on")

    _click(app, window, core_toggle)
    _last_call_is(workbench, ("setCoreEnabled", False))
    _check(workbench.property("activeCoreEnabled"), False, "setCoreEnabled should update property")
    _check(core_toggle.property("checked"), False, "Core toggle should flip off")
    _click(app, window, core_toggle)
    _last_call_is(workbench, ("setCoreEnabled", True))
    _check(workbench.property("activeCoreEnabled"), True, "setCoreEnabled should update property")

    # ---------- available 行：可用 → 关菜单并打开对应弹层；不可用 → 点击无效 ----------
    _check(popover.property("visible"), True, "popover should still be open before picking a row")
    _click(app, window, code_row)  # codeVaultAvailable 此刻为 True
    _last_call_is(workbench, ("openCodeVault", None))
    _check(vault_layer.property("visible"), True, "code row should open the vault layer")
    _check(popover.property("visible"), False, "choosing a row should close the popover")
    vault_layer.setProperty("visible", False)
    app.processEvents()

    _click(app, window, gear)
    _click(app, window, learning_row)  # learningAvailable 此刻为 False
    assert ("openLearning", None) not in workbench.calls, workbench.calls
    _check(learning_layer.property("visible"), False, "unavailable row must not open the layer")
    _check(popover.property("visible"), True, "unavailable row must not close the popover either")

    workbench.update(learning_available=True)
    app.processEvents()
    _check(learning_row.property("available"), True, "learning row should follow learningAvailable")
    _click(app, window, learning_row)
    _last_call_is(workbench, ("openLearning", None))
    _check(learning_layer.property("visible"), True, "learning row should open the learning layer")
    _check(popover.property("visible"), False, "choosing a row should close the popover")

    sys.stdout.write("QML_OK\n")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    # 成功路径以 os._exit(0) 直接退出（不跑 Qt 析构）；失败也要给出干净的退出码 1 + traceback，
    # 否则解释器退出时 Qt 的清理可能把真正的断言信息淹没。
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)
