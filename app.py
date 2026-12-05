"""OpenPartitionMaster desktop application."""
import sys
from dataclasses import dataclass

from PySide6.QtCore import QObject, QRectF, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QFormLayout,
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QPlainTextEdit, QPushButton, QScrollArea,
    QSizePolicy, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import storage

STYLE = """
QWidget { color: #20232a; font-size: 13px; }
QMainWindow, QDialog { background: #f7f8fb; }
QLabel { background: transparent; }
QLabel#brandMark { color: white; background: #2865dc; border-radius: 7px; font-size: 15px; font-weight: 650; }
QLabel#brand { font-size: 15px; font-weight: 700; }
QLabel#railTitle { color: #606979; font-weight: 650; }
QLabel#title { font-size: 32px; font-weight: 700; }
QLabel#section { font-size: 16px; font-weight: 700; }
QLabel#muted { color: #646d7e; }
QLabel#status { color: #4a586d; padding: 5px 0; }
QLabel#error { color: #a02133; font-weight: 600; }
QFrame#rail { background: #edf0f5; border-right: 1px solid #dfe4ec; }
QFrame#inspector { background: #f0f3f8; border-left: 1px solid #e0e5ee; }
QFrame#card { background: white; border: 1px solid #e0e5ed; border-radius: 17px; }
QFrame#mapTrack { background: #edf1f7; border-radius: 11px; }
QListWidget, QScrollArea, QWidget#actionList { background: transparent; border: 0; }
QTableWidget { background: #ffffff; border: 0; outline: 0; selection-background-color: #e6efff; selection-color: #193f85; }
QTableWidget::item { padding: 5px 8px; border-bottom: 1px solid #edf0f6; }
QHeaderView::section { border: 0; border-bottom: 1px solid #e8ecf3; background: #f6f8fc; color: #596477; padding: 8px; font-weight: 600; }
QPushButton, QLineEdit, QComboBox, QSpinBox { background: #ffffff; border: 1px solid #dbe1ec; border-radius: 8px; padding: 7px 10px; }
QPushButton:hover { background: #f2f6ff; border-color: #acbde2; }
QPushButton:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: #4c80e6; }
QPushButton:disabled { background: #eef0f5; color: #737d90; border-color: #e2e6ef; }
QPushButton#primary { background: #2865dc; border-color: #2865dc; color: white; font-weight: 650; }
QPushButton#primary:hover { background: #1e54bf; }
QPushButton#danger { background: #b9253c; border-color: #b9253c; color: white; font-weight: 650; }
QPushButton#primary:disabled, QPushButton#danger:disabled { background: #e2e7f1; color: #6b768b; border-color: #e2e7f1; }
QPushButton#disk { background: transparent; border: 1px solid transparent; text-align: left; }
QPushButton#disk:hover { background: #e4e9f2; }
QPushButton#disk:checked { background: #dce8fd; color: #193e7c; border-color: #c9dbfb; font-weight: 650; }
QPushButton#action { text-align: left; background: transparent; border-color: transparent; }
QPushButton#action:hover { background: #e2eafb; color: #19478f; }
QPushButton#action:disabled { background: transparent; color: #727d90; border-color: transparent; }
QPlainTextEdit { background: #ffffff; border: 1px solid #dbe1ec; border-radius: 8px; padding: 8px; }
QScrollBar:vertical { width: 7px; background: transparent; margin: 0; }
QScrollBar::handle:vertical { background: #c8d1df; border-radius: 3px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { color: #20232a; background: #fafcff; border: 1px solid #dbe1ec; }
"""

@dataclass(frozen=True)
class Action:
    key: str
    name: str
    part: bool = False
    fields: tuple = ()
    platform: str = ""
    immediate: bool = False

ACTIONS = (
    ("Partitionierung", (
        Action("init", "Datenträger initialisieren", fields=("style",)),
        Action("table", "Leere GPT-/MBR-Tabelle ändern", fields=("style",)),
        Action("create", "Partition erstellen", fields=("start", "size")),
        Action("resize", "Größe ändern", True, ("size",)),
        Action("move", "Partition verschieben", True, ("start",), "linux"),
        Action("split", "Partition aufteilen", True, ("size",), "linux"),
        Action("format", "Formatieren", True, ("fs", "label")),
        Action("delete", "Partition löschen", True),
        Action("delete-all", "Alle Partitionen löschen"),
    )),
    ("Volume", (
        Action("browse", "Im Dateimanager öffnen", True, immediate=True),
        Action("label", "Bezeichnung ändern", True, ("label",)),
        Action("letter", "Laufwerksbuchstaben ändern", True, ("letter",), "windows"),
        Action("active", "MBR-Aktivkennzeichen", True, ("toggle",)),
        Action("hide", "Sichtbarkeit ändern", True, ("toggle",)),
        Action("convert-ntfs", "FAT in NTFS konvertieren", True, platform="windows"),
    )),
    ("Diagnose & Optimierung", (
        Action("check", "Dateisystem prüfen", True, immediate=True),
        Action("repair", "Dateisystem reparieren", True),
        Action("align", "4-KiB-Ausrichtung prüfen", True, immediate=True),
        Action("smart", "Datenträgerzustand abfragen", immediate=True),
        Action("surface", "Oberfläche prüfen", platform="linux", immediate=True),
        Action("speed", "Lesegeschwindigkeit messen", platform="linux", immediate=True),
        Action("optimize", "Fragmentierung analysieren", True, immediate=True),
        Action("defrag", "Defragmentieren", True, platform="windows"),
        Action("spaces", "Speicherverbünde anzeigen", immediate=True),
    )),
    ("Klonen & Schutz", (
        Action("clone", "Datenträger klonen", fields=("target",), platform="linux"),
        Action("clone-part", "Partition klonen", True, ("target",), "linux"),
        Action("lock", "Schreibschutz setzen"),
        Action("unlock", "Schreibschutz entfernen"),
        Action("wipe", "Datenträger überschreiben", platform="linux"),
        Action("wipe-part", "Partition überschreiben", True, platform="linux"),
    )),
)

FIELD_LABELS = {
    "start": "Start (MiB)", "size": "Größe (MiB)", "style": "Partitionstabelle",
    "label": "Bezeichnung", "fs": "Dateisystem", "letter": "Laufwerksbuchstabe",
    "toggle": "Deaktivieren", "cluster": "Clustergröße (Bytes)", "target": "Ziel",
}
COLORS = ("#3674e8", "#6484ce", "#6f67d5", "#30878b")

def label(text="", name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget

def panel(name):
    widget = QFrame()
    widget.setObjectName(name)
    return widget

def button(text, callback, name=""):
    widget = QPushButton(text)
    widget.setObjectName(name)
    widget.clicked.connect(callback)
    return widget

def drive_icon():
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#5c78a7"), 2))
        painter.setBrush(QColor("#eaf1ff"))
        painter.drawRoundedRect(QRectF(3, 5, 26, 22), 5, 5)
        painter.drawLine(4, 18, 28, 18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2865dc"))
        painter.drawEllipse(QRectF(21, 21, 3, 3))
    return QIcon(pixmap)

def clear(layout):
    while layout.count():
        entry = layout.takeAt(0)
        widget = entry.widget()
        if widget:
            widget.setParent(None)
            widget.deleteLater()

def row_layout(widget, margins=(0, 0, 0, 0), spacing=8):
    layout = QHBoxLayout(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout

def column(widget, margins=(0, 0, 0, 0), spacing=8):
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return layout

def readable_size(size):
    if size is None:
        return "—"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            return f"{size:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " " + unit
        size /= 1024

def partition_name(part):
    return f"{part['label']}  ·  {part['id']}" if part["label"] else part["id"]

def regions(disk):
    end = 0
    for part in sorted(disk["partitions"], key=lambda part: part["start"]):
        if part["start"] - end >= storage.MIB // 2:
            yield {"start": end, "size": part["start"] - end}
        yield part
        end = max(end, part["start"] + part["size"])
    if disk["size"] > end:
        yield {"start": end, "size": disk["size"] - end}

class WorkerSignals(QObject):
    finished = Signal(object, str)

class Task(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work = work
        self.signals = WorkerSignals()

    def run(self):
        try:
            self.signals.finished.emit(self.work(), "")
        except Exception as error:
            self.signals.finished.emit(None, str(error))

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OpenPartitionMaster")
        self.drive_icon = drive_icon()
        self.setWindowIcon(self.drive_icon)
        self.resize(1210, 780)
        self.setMinimumSize(920, 600)
        self.disks = []
        self.disk = self.part = self.pending = self.task = None
        self.busy = False
        self.rows = []
        self.action_buttons = []
        self.setup()
        self.refresh()

    def setup(self):
        root = QWidget()
        self.setCentralWidget(root)
        shell = row_layout(root, spacing=0)

        rail = panel("rail")
        rail.setFixedWidth(219)
        rail_box = column(rail, (16, 23, 16, 17), 13)
        brand = QWidget()
        brand_row = row_layout(brand, spacing=7)
        mark = label("▥", "brandMark")
        mark.setFixedSize(24, 24)
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_row.addWidget(mark)
        brand_row.addWidget(label("OpenPartitionMaster", "brand"), 1)
        rail_box.addWidget(brand)
        rail_box.addSpacing(15)
        rail_box.addWidget(label("Datenträger", "railTitle"))
        sidebar = QScrollArea()
        sidebar.setWidgetResizable(True)
        sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_items = QWidget()
        sidebar_items.setObjectName("actionList")
        self.disk_list = column(sidebar_items, spacing=5)
        sidebar.setWidget(sidebar_items)
        rail_box.addWidget(sidebar, 1)
        rail_box.addWidget(label("Windows" if storage.WINDOWS else "Linux", "muted"))
        shell.addWidget(rail)

        body = QWidget()
        content = column(body, (26, 22, 26, 19), 13)
        heading = QWidget()
        header = row_layout(heading, spacing=18)
        title_box = QWidget()
        title_column = column(title_box, spacing=3)
        self.title = label("Datenträger", "title")
        self.title.setWordWrap(True)
        self.meta = label("", "muted")
        title_column.addWidget(self.title)
        title_column.addWidget(self.meta)
        header.addWidget(title_box, 1)
        self.refresh_button = button("Aktualisieren", self.refresh)
        header.addWidget(self.refresh_button, 0, Qt.AlignmentFlag.AlignTop)
        content.addWidget(heading)

        card = panel("card")
        card_box = column(card, (16, 14, 16, 12), 10)
        card_box.addWidget(label("Partitionslayout", "section"))
        map_track = panel("mapTrack")
        self.partition_map = row_layout(map_track, (5, 5, 5, 5), 4)
        map_track.setFixedHeight(60)
        card_box.addWidget(map_track)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(("Partition", "Dateisystem", "Größe", "Frei", "Einhängepunkt"))
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(33)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table_header = self.table.horizontalHeader()
        table_header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        table_header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        table_header.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self.table_selection)
        card_box.addWidget(self.table, 1)
        content.addWidget(card, 1)

        queue = panel("card")
        queue_box = column(queue, (16, 12, 16, 12), 5)
        queue_head = QWidget()
        queue_top = row_layout(queue_head)
        queue_top.addWidget(label("Ausstehende Aktion", "section"), 1)
        self.discard = button("Verwerfen", self.discard_pending)
        self.apply_button = button("Anwenden", self.confirm_pending, "primary")
        queue_top.addWidget(self.discard)
        queue_top.addWidget(self.apply_button)
        queue_box.addWidget(queue_head)
        self.queue_text = label("", "muted")
        self.queue_text.setWordWrap(True)
        queue_box.addWidget(self.queue_text)
        content.addWidget(queue)
        self.status = label("", "status")
        self.status.setWordWrap(True)
        content.addWidget(self.status)
        shell.addWidget(body, 1)

        inspector = panel("inspector")
        inspector.setFixedWidth(257)
        inspector_box = column(inspector, (13, 23, 13, 12), 10)
        inspector_box.addWidget(label("Aktionen", "section"))
        self.selected_label = label("", "muted")
        self.selected_label.setWordWrap(True)
        inspector_box.addWidget(self.selected_label)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        items = QWidget()
        items.setObjectName("actionList")
        items_box = column(items, spacing=2)
        operating_system = "windows" if storage.WINDOWS else "linux"
        for section_name, actions in ACTIONS:
            items_box.addSpacing(10)
            items_box.addWidget(label(section_name, "railTitle"))
            for action in actions:
                if action.platform and action.platform != operating_system:
                    continue
                control = button(action.name, lambda _=False, action=action: self.begin(action), "action")
                control.setToolTip(action.name)
                self.action_buttons.append((action, control))
                items_box.addWidget(control)
        items_box.addStretch()
        scroll.setWidget(items)
        inspector_box.addWidget(scroll, 1)
        shell.addWidget(inspector)

    def start_task(self, work, done, message):
        self.busy = True
        self.status.setText(message)
        self.update_controls()
        self.task = Task(work)
        self.task.signals.finished.connect(done, Qt.ConnectionType.QueuedConnection)
        QThreadPool.globalInstance().start(self.task)

    def refresh(self):
        self.start_task(storage.disks, self.inventory_done, "Datenträger werden gelesen …")

    def inventory_done(self, disks, error):
        self.busy = False
        self.task = None
        if error:
            self.status.setText(error)
            self.update_controls()
            return
        disk_id = self.disk["id"] if self.disk else None
        part_id = self.part["id"] if self.part else None
        self.disks = disks
        self.disk = next((disk for disk in disks if disk["id"] == disk_id), disks[0] if disks else None)
        self.part = next((part for part in self.disk["partitions"] if part["id"] == part_id), None) if self.disk else None
        self.status.setText(f"{len(disks)} Datenträger erkannt")
        self.render()

    def select_disk(self, disk):
        self.disk, self.part = disk, None
        self.render()

    def render(self):
        disk = self.disk
        clear(self.disk_list)
        for item in self.disks:
            model = item["model"] or item["id"]
            identity = f"{item['id']}  ·  {readable_size(item['size'])}"
            control = button("",
                             lambda _=False, item=item: self.select_disk(item), "disk")
            metrics = control.fontMetrics()
            lines = [metrics.elidedText(value, Qt.TextElideMode.ElideRight, 142) for value in (model, identity)]
            control.setText("\n".join(lines))
            control.setToolTip(model + "\n" + identity)
            control.setIcon(self.drive_icon)
            control.setCheckable(True)
            control.setChecked(item is disk)
            control.setMinimumHeight(52)
            control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            self.disk_list.addWidget(control)
        self.disk_list.addStretch()

        self.title.setText(disk["model"] or disk["id"] if disk else "Keine Datenträger")
        meta = []
        if disk:
            meta = [disk["id"], disk["style"].upper(), readable_size(disk["size"])]
            if disk["protected"]:
                meta.append("Geschützt")
            if disk["readonly"]:
                meta.append("Schreibgeschützt")
        self.meta.setText("   ·   ".join(meta))
        self.rows = list(regions(disk)) if disk else []
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.rows))
        self.table.clearSelection()
        for index, region in enumerate(self.rows):
            if "id" in region:
                name = partition_name(region)
            else:
                name = "Nicht zugeordnet"
            values = (name, region.get("fs") or "—", readable_size(region["size"]),
                      readable_size(region.get("free")), region.get("mount") or "—")
            for position, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setToolTip(value)
                if position in (2, 3):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.table.setItem(index, position, item)
            if region is self.part:
                self.table.selectRow(index)
        self.table.blockSignals(False)
        self.render_map()
        self.update_controls()

    def render_map(self):
        clear(self.partition_map)
        disk = self.disk
        if not disk:
            self.partition_map.addWidget(label("Keine Partitionen", "muted"))
            return
        for index, region in enumerate(self.rows):
            allocated = "id" in region
            name = partition_name(region) if allocated else "Nicht zugeordnet"
            wide = region["size"] >= disk["size"] * 0.13
            control = button((name.split("  ·  ")[0] + "\n" + readable_size(region["size"])) if wide else "",
                             lambda _=False, index=index: self.table.selectRow(index))
            control.setAccessibleName(name)
            control.setToolTip(f"{name} · {readable_size(region['size'])}")
            control.setMinimumWidth(13)
            control.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
            background = COLORS[index % len(COLORS)] if allocated else "#d7dfea"
            foreground = "white" if allocated else "#31425b"
            border = "#163a86" if region is self.part else background
            control.setStyleSheet(
                f"QPushButton {{ background: {background}; color: {foreground}; border: 2px solid {border};"
                " border-radius: 7px; padding: 0 5px; font-weight: 600; }"
                "QPushButton:hover, QPushButton:focus { border-color: #183e82; }"
            )
            self.partition_map.addWidget(control, max(1, round(1000 * region["size"] / disk["size"])))

    def table_selection(self):
        selected = self.table.selectionModel().selectedRows()
        region = self.rows[selected[0].row()] if selected else None
        self.part = region if region and "id" in region else None
        self.render_map()
        self.update_controls()

    def update_controls(self):
        disk, part = self.disk, self.part
        self.refresh_button.setEnabled(not self.busy)
        self.selected_label.setText(partition_name(part) if part else disk["id"] if disk else "Kein Datenträger")
        for action, control in self.action_buttons:
            key = action.key
            enabled = disk is not None and not self.busy and (not action.part or part is not None)
            if enabled and not action.immediate:
                enabled = not disk["protected"] and (not disk["readonly"] or key == "unlock")
            if enabled and key in {"create", "table", "init"}:
                enabled = {
                    "create": disk["style"] in {"mbr", "gpt"},
                    "table": disk["style"] in {"mbr", "gpt"} and not disk["partitions"],
                    "init": disk["style"] == "raw",
                }[key]
            if enabled and key in {"active", "hide"} and (key == "active" or not storage.WINDOWS):
                enabled = disk["style"] == "mbr"
            control.setEnabled(enabled)
        self.apply_button.setEnabled(bool(self.pending) and not self.busy)
        self.discard.setVisible(bool(self.pending))
        self.discard.setEnabled(not self.busy)
        self.queue_text.setText(self.pending[1] if self.pending else "Keine Änderung vorgemerkt.")

    def discard_pending(self):
        self.pending = None
        self.update_controls()

    def begin(self, action):
        disk, part = self.disk, self.part if action.part else None
        operation = {
            "action": action.key, "disk": disk["id"], "identity": disk["identity"],
            "disk_size": disk["size"], "part": part["id"] if part else None,
            "geometry": [part["start"], part["size"]] if part else None,
            "layout": [[row["id"], row["start"], row["size"]] for row in disk["partitions"]],
            "args": {},
        }
        target_name = partition_name(part) if part else disk["id"]
        description = f"{action.name} · {target_name}"
        if action.immediate:
            self.execute(operation)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(action.name)
        dialog.setMinimumWidth(365)
        content = column(dialog, (20, 17, 20, 17), 10)
        content.addWidget(label(action.name, "section"))
        content.addWidget(label(target_name, "muted"))
        form = QFormLayout()
        content.addLayout(form)
        fields = action.fields
        if action.key == "format" and storage.WINDOWS:
            fields += ("cluster",)
        inputs = {}
        for field in fields:
            widget = self.make_field(field, action, disk, part)
            inputs[field] = widget
            form.addRow(FIELD_LABELS[field], widget)
        footer = QWidget()
        controls = row_layout(footer)
        controls.addStretch()
        controls.addWidget(button("Abbrechen", dialog.reject))
        stage = button("Vormerken", dialog.accept, "primary")
        if "target" in inputs and not inputs["target"].count():
            stage.setEnabled(False)
            content.addWidget(label("Kein passendes inaktives Ziel verfügbar.", "muted"))
        controls.addWidget(stage)
        content.addWidget(footer)
        if not dialog.exec():
            return
        args = operation["args"]
        details = []
        confirm = part["id"] if part else disk["id"]
        for field, widget in inputs.items():
            if field == "target":
                target, target_part = widget.currentData()
                confirm = target_part["id"] if target_part else target["id"]
                args.update(target=target["id"], target_identity=target["identity"], target_size=target["size"])
                if target_part:
                    args.update(target_part=target_part["id"],
                                target_geometry=[target_part["start"], target_part["size"]])
                details.append(f"Ziel {confirm}")
            elif isinstance(widget, QComboBox):
                args[field] = widget.currentData()
                details.append(widget.currentText())
            elif isinstance(widget, QSpinBox):
                args[field] = widget.value()
                details.append(f"{FIELD_LABELS[field]} {widget.value()}")
            elif isinstance(widget, QCheckBox):
                args[field] = widget.isChecked()
                details.append("Deaktivieren" if widget.isChecked() else "Aktivieren")
            else:
                args[field] = widget.text().strip()
                details.append(args[field])
        if details:
            description += "\n" + "  ·  ".join(details)
        self.pending = (operation, description, confirm)
        self.update_controls()

    def make_field(self, field, action, disk, part):
        if field in {"size", "start"}:
            widget = QSpinBox()
            widget.setRange(1, max(1, min(100_000_000, disk["size"] // storage.MIB)))
            if field == "start" and disk["partitions"]:
                end = max(row["start"] + row["size"] for row in disk["partitions"])
                widget.setValue((end + storage.MIB - 1) // storage.MIB)
            elif action.key == "resize":
                widget.setValue(part["size"] // storage.MIB)
            elif action.key == "split":
                widget.setValue(part["size"] // (2 * storage.MIB))
            return widget
        if field == "toggle":
            return QCheckBox()
        if field in {"label", "letter"}:
            widget = QLineEdit()
            widget.setMaxLength(32 if field == "label" else 1)
            if field == "label" and part and action.key == "label":
                widget.setText(part["label"])
            return widget
        widget = QComboBox()
        if field == "target":
            for target in self.disks:
                if target is disk or target["protected"] or target["readonly"]:
                    continue
                if action.key == "clone":
                    if target["size"] == disk["size"]:
                        widget.addItem(target["id"], (target, None))
                else:
                    for partition in target["partitions"]:
                        if not partition["busy"] and partition["size"] >= part["size"]:
                            widget.addItem(partition_name(partition), (target, partition))
            return widget
        options = {
            "style": ("gpt", "mbr"),
            "fs": ("ntfs", "exfat", "fat32", "refs") if storage.WINDOWS else
                  ("ext4", "ext3", "ext2", "fat32", "exfat", "ntfs"),
            "cluster": ("", "512", "1024", "2048", "4096", "8192", "16384", "32768", "65536"),
        }
        for item in options[field]:
            widget.addItem(item.upper() or "Standard", item)
        return widget

    def confirm_pending(self):
        if not self.pending:
            return
        operation, description, confirm = self.pending
        dialog = QDialog(self)
        dialog.setWindowTitle("Änderung bestätigen")
        dialog.setMinimumWidth(390)
        content = column(dialog, (20, 17, 20, 17), 10)
        content.addWidget(label("Änderung bestätigen", "section"))
        summary = label(description)
        summary.setWordWrap(True)
        content.addWidget(summary)
        content.addWidget(label(f"Zur Bestätigung „{confirm}“ eingeben.", "muted"))
        entry = QLineEdit()
        content.addWidget(entry)
        footer = QWidget()
        controls = row_layout(footer)
        controls.addStretch()
        controls.addWidget(button("Abbrechen", dialog.reject))
        apply = button("Anwenden", dialog.accept, "danger")
        apply.setEnabled(False)
        entry.textChanged.connect(lambda value: apply.setEnabled(value.strip() == confirm))
        controls.addWidget(apply)
        content.addWidget(footer)
        entry.setFocus()
        if dialog.exec():
            self.pending = None
            self.execute(operation)

    def execute(self, operation):
        self.start_task(lambda: storage.apply(operation), self.action_done, "Aktion läuft …")

    def action_done(self, result, error):
        self.task = None
        self.busy = False
        self.update_controls()
        if error or result:
            dialog = QDialog(self)
            dialog.setWindowTitle("Aktion fehlgeschlagen" if error else "Ergebnis")
            dialog.resize(640, 380)
            content = column(dialog, (18, 15, 18, 15))
            content.addWidget(label(dialog.windowTitle(), "error" if error else "section"))
            output = QPlainTextEdit(error or str(result))
            output.setReadOnly(True)
            content.addWidget(output)
            content.addWidget(button("Schließen", dialog.accept), 0, Qt.AlignmentFlag.AlignRight)
            dialog.exec()
        self.refresh()

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
        else:
            super().closeEvent(event)

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("OpenPartitionMaster")
    app.setStyle("Fusion")
    font = QFont("Segoe UI" if storage.WINDOWS else "Inter")
    font.setPointSize(10)
    app.setFont(font)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
