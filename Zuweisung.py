from __future__ import annotations
from PyQt6 import QtCore, QtGui, QtWidgets
import json, random
import os, sys

from PyQt6.QtGui import QPageSize, QPdfWriter, QPainter
from PyQt6.QtPrintSupport import QPrinter




MIME_PERSON = "application/x-person"

# Reihenfolge für Rollenplätze (ohne GF/MA)
ROLES_ORDER = ["ATF", "ATM", "WTF", "WTM", "STF", "STM", "Me"]

class Person:
    def __init__(self, name: str):
        self.name = name
    def to_mime(self) -> bytes:
        return self.name.encode("utf-8")
    @staticmethod
    def from_mime(data: bytes) -> "Person":
        return Person(name=data.decode("utf-8"))

class PersonList(QtWidgets.QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDefaultDropAction(QtCore.Qt.DropAction.MoveAction)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DragDrop)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
    def _menu(self, pos):
        item = self.itemAt(pos)
        menu = QtWidgets.QMenu(self)
        act_add = menu.addAction("Person hinzufügen…")
        act_del = menu.addAction("Ausgewählte entfernen")
        act_clear = menu.addAction("Alle entfernen")
        act = menu.exec(self.mapToGlobal(pos))
        if act == act_add:
            self.parent().add_person()
        elif act == act_del and item:
            self.takeItem(self.row(item))
        elif act == act_clear:
            self.clear()
    def startDrag(self, supportedActions):
        item = self.currentItem()
        if not item:
            return
        person = Person(item.text())
        md = QtCore.QMimeData(); md.setData(MIME_PERSON, person.to_mime())
        drag = QtGui.QDrag(self); drag.setMimeData(md)
        if drag.exec(QtCore.Qt.DropAction.MoveAction) == QtCore.Qt.DropAction.MoveAction:
            self.takeItem(self.row(item))
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent):
        if e.mimeData().hasFormat(MIME_PERSON): e.acceptProposedAction()
    def dropEvent(self, e: QtGui.QDropEvent):
        if e.mimeData().hasFormat(MIME_PERSON):
            name = Person.from_mime(bytes(e.mimeData().data(MIME_PERSON))).name
            self.addItem(name); e.acceptProposedAction()

class RoleSlot(QtWidgets.QFrame):
    def __init__(self, role: str, pool: PersonList, parent=None):
        super().__init__(parent)
        self.role = role; self.pool = pool; self._assigned = None
        self.setAcceptDrops(True)
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet("QFrame{background:#f8fafc;border:1px dashed #cbd5e1;border-radius:10px;}")
        # Einheitliche Größe für alle Rollenfelder
        self.setMinimumHeight(72)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Fixed)
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(6,6,6,6)
        self.lab_role = QtWidgets.QLabel(f"<b>{role}</b>"); self.lab_role.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.lab_name = QtWidgets.QLabel("– frei –"); self.lab_name.setStyleSheet("color:#475569")
        lay.addWidget(self.lab_role); lay.addWidget(self.lab_name)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
    def _menu(self, pos):
        if not self._assigned: return
        menu = QtWidgets.QMenu(self); act = menu.addAction("Person entfernen")
        if menu.exec(self.mapToGlobal(pos)) == act:
            self.pool.addItem(self._assigned); self.assign(None)
    def assign(self, name: str|None):
        self._assigned = name; self.lab_name.setText(name if name else "– frei –")
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent):
        if e.mimeData().hasFormat(MIME_PERSON): e.acceptProposedAction()
    def dropEvent(self, e: QtGui.QDropEvent):
        if not e.mimeData().hasFormat(MIME_PERSON): return
        name = Person.from_mime(bytes(e.mimeData().data(MIME_PERSON))).name
        if self._assigned: self.pool.addItem(self._assigned)
        self.assign(name); e.acceptProposedAction()

class TextSlot(QtWidgets.QFrame):
    """Freie Eingabefelder (GF/MA)."""
    def __init__(self, role: str, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(6,6,6,6)
        self.lab_role = QtWidgets.QLabel(f"<b>{role}</b>"); self.lab_role.setTextFormat(QtCore.Qt.TextFormat.RichText)
        self.in_name = QtWidgets.QLineEdit(); self.in_name.setPlaceholderText(f"{role} eingeben…")
        lay.addWidget(self.lab_role); lay.addWidget(self.in_name)
    def assign(self, text: str|None): self.in_name.setText(text or "")
    @property
    def text(self): return self.in_name.text().strip()

class VehiclePanel(QtWidgets.QGroupBox):
    removeRequested = QtCore.pyqtSignal(object)  # emits self
    def __init__(self, veh_type: str, strength: int, pool: PersonList, icon_path: str|None=None, parent=None):
        super().__init__(parent)
        self.veh_type = veh_type
        self.strength = max(1, int(strength))
        self.pool = pool
        self.icon_path = icon_path or ""
        self.setTitle("")  # eigener Header

        outer = QtWidgets.QVBoxLayout(self)
        # Header mit Icon + Titel + Buttons
        header = QtWidgets.QHBoxLayout(); outer.addLayout(header)
        self.icon_lbl = QtWidgets.QLabel(); self.icon_lbl.setFixedSize(24,24)
        header.addWidget(self.icon_lbl)
        self.title_lbl = QtWidgets.QLabel(self._title_text()); self.title_lbl.setStyleSheet("font-weight:600;")
        header.addWidget(self.title_lbl); header.addStretch(1)
        self.btn_rand = QtWidgets.QPushButton("Zufällig zuweisen")
        self.btn_clear = QtWidgets.QPushButton("Alle entfernen")
        self.btn_remove = QtWidgets.QPushButton("Fahrzeug entfernen")
        header.addWidget(self.btn_rand); header.addWidget(self.btn_clear); header.addWidget(self.btn_remove)
        self.set_icon(self.icon_path)

        # Inhalt
        self.slots: list[RoleSlot] = []
        self.gf_slot: TextSlot|None = None
        self.ma_slot: TextSlot|None = None
        grid = QtWidgets.QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(8)
        # Spalten gleichmäßig verteilen und Mindestbreite setzen
        for _c in range(3):
            grid.setColumnStretch(_c, 1)
            grid.setColumnMinimumWidth(_c, 180)
        outer.addLayout(grid)

        row_shift = 0
        if self.strength >= 3:
            # GF/MA Felder
            self.gf_slot = TextSlot("Einheitsführer"); self.ma_slot = TextSlot("Maschinist")
            grid.addWidget(self.gf_slot, 0, 0)
            grid.addWidget(self.ma_slot, 0, 1)
            row_shift = 1
        # Rollenplätze
        remaining = max(0, self.strength - (2 if self.strength >= 3 else 0))
        roles = ROLES_ORDER[:remaining]
        cols = 3
        for i, role in enumerate(roles):
            r, c = divmod(i, cols)
            slot = RoleSlot(role, self.pool)
            grid.addWidget(slot, row_shift + r, c)
            self.slots.append(slot)

        # Aktionen
        self.btn_rand.clicked.connect(self.random_assign)
        self.btn_clear.clicked.connect(self.clear_all)
        self.btn_remove.clicked.connect(lambda: self.removeRequested.emit(self))

    def _title_text(self) -> str:
        return f"{self.veh_type} – {self.strength} Plätze"

    def set_icon(self, path: str|None):
        self.icon_path = path or ""
        pm = QtGui.QPixmap()
        if self.icon_path and os.path.exists(self.icon_path):
            pm.load(self.icon_path)
        self.icon_lbl.setPixmap(pm.scaled(24,24, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation) if not pm.isNull() else QtGui.QPixmap())

    def to_dict(self):
        return {
            "type": self.veh_type, # speichert Fahrzeugtyp
            "strength": self.strength,
            "icon": self.icon_path,
            "gf": self.gf_slot.text if self.gf_slot else "", # zusätzliche Eingabefelder
            "ma": self.ma_slot.text if self.ma_slot else "",
            "slots": [{"role": s.role, "name": getattr(s, "_assigned", None)} for s in self.slots], # das ist die Liste für die Slots und Rollen für das Fahrzeug
        }

    def from_dict(self, data):
        self.set_icon(data.get("icon", ""))
        if self.gf_slot: self.gf_slot.assign(data.get("gf", ""))
        if self.ma_slot: self.ma_slot.assign(data.get("ma", ""))
        by_role = {d.get("role"): d.get("name") for d in data.get("slots", [])}
        for s in self.slots:
            s.assign(by_role.get(s.role))

    def clear_all(self):
        for s in self.slots:
            if getattr(s, "_assigned", None):
                self.pool.addItem(s._assigned)
            s.assign(None)

    def random_assign(self):
        free = [s for s in self.slots if not getattr(s, "_assigned", None)]
        if not free: return
        names = [self.pool.item(i).text() for i in range(self.pool.count())]
        random.shuffle(names)
        for s in free:
            if not names: break
            name = names.pop()
            s.assign(name)
            items = self.pool.findItems(name, QtCore.Qt.MatchFlag.MatchExactly)
            if items:
                self.pool.takeItem(self.pool.row(items[0]))

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BF-Tag Zuweisung (PyQt6)")
        self.resize(1220, 760)
        root = QtWidgets.QSplitter(); root.setChildrenCollapsible(False); self.setCentralWidget(root)

        # Links: Personenpool
        left = QtWidgets.QWidget(); ll = QtWidgets.QVBoxLayout(left)
        self.in_name = QtWidgets.QLineEdit(); self.in_name.setPlaceholderText("Name hinzufügen…")
        self.btn_add = QtWidgets.QPushButton("+"); self.btn_add.clicked.connect(self.add_person)
        hl = QtWidgets.QHBoxLayout(); hl.addWidget(self.in_name, 1); hl.addWidget(self.btn_add)
        ll.addLayout(hl)
        self.pool = PersonList(); ll.addWidget(self.pool, 1)
        root.addWidget(left)

        # Rechts: Fahrzeuge
        right_scroll = QtWidgets.QScrollArea(); right_scroll.setWidgetResizable(True)
        wrap = QtWidgets.QWidget(); self.veh_layout = QtWidgets.QVBoxLayout(wrap)
        self.veh_layout.setContentsMargins(8,8,8,8); self.veh_layout.setSpacing(12)
        self.veh_layout.addStretch(1)
        right_scroll.setWidget(wrap)
        root.addWidget(right_scroll); root.setStretchFactor(1, 1)

        self.vehicles: list[VehiclePanel] = []
        self._setup_menu()
        self.veh_container = wrap  # <— NEU
        self.right_scroll = right_scroll
    def add_person(self):
        name = self.in_name.text().strip()
        if not name:
            text, ok = QtWidgets.QInputDialog.getText(self, "Person", "Name:")
            if not ok or not text.strip(): return
            name = text.strip()
        self.pool.addItem(name); self.in_name.clear()

    def _setup_menu(self):
        bar = self.menuBar()
        m_file = bar.addMenu("Datei")
        act_save = QtGui.QAction("Speichern…", self); act_load = QtGui.QAction("Öffnen…", self)
        act_pdf = QtGui.QAction("Als PDF exportieren…", self)
        act_save.triggered.connect(self.save_json); act_load.triggered.connect(self.load_json); act_pdf.triggered.connect(self.export_pdf)
        m_file.addAction(act_save); m_file.addAction(act_load); m_file.addAction(act_pdf)

        m_veh = bar.addMenu("Fahrzeuge")
        act_add = QtGui.QAction("Fahrzeug hinzufügen…", self); act_add.triggered.connect(self.add_vehicle_dialog)
        act_rem = QtGui.QAction("Fahrzeug entfernen…", self); act_rem.triggered.connect(self.remove_vehicle_dialog)
        m_veh.addAction(act_add); m_veh.addAction(act_rem)

    def add_vehicle_dialog(self):
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Fahrzeug hinzufügen")
        form = QtWidgets.QFormLayout(dlg)
        in_type = QtWidgets.QLineEdit(); in_type.setPlaceholderText("z.B. HLF 10/6")
        sp_strength = QtWidgets.QSpinBox(); sp_strength.setRange(1, 12);
        # Icon Zeile als QWidget (wichtiger Fix für manche PyQt6-Versionen)
        icon_row_widget = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(icon_row_widget); h.setContentsMargins(0,0,0,0)
        in_icon = QtWidgets.QLineEdit(); in_icon.setPlaceholderText("Icon-Datei (.png/.jpg/.ico)…")
        btn_pick = QtWidgets.QPushButton("…")
        def pick():
            path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Icon wählen", "", "Bilder (*.png *.jpg *.jpeg *.ico)")
            if path: in_icon.setText(path)
        btn_pick.clicked.connect(pick)
        h.addWidget(in_icon, 1); h.addWidget(btn_pick)
        form.addRow("Typ:", in_type)
        form.addRow("Mannschaftsstärke:", sp_strength)
        form.addRow("Icon:", icon_row_widget)
        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        form.addRow(btns)
        btns.accepted.connect(dlg.accept); btns.rejected.connect(dlg.reject)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            vtype = in_type.text().strip() or "Fahrzeug"
            self.add_vehicle(vtype, sp_strength.value(), in_icon.text().strip() or None)

    def remove_vehicle_dialog(self):
        if not self.vehicles:
            QtWidgets.QMessageBox.information(self, "Fahrzeuge", "Keine Fahrzeuge vorhanden.")
            return
        dlg = QtWidgets.QDialog(self); dlg.setWindowTitle("Fahrzeug entfernen")
        vbox = QtWidgets.QVBoxLayout(dlg)
        listw = QtWidgets.QListWidget(); vbox.addWidget(listw)
        for v in self.vehicles:
            listw.addItem(f"{v.veh_type} – {v.strength}")
        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.StandardButton.Ok | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        vbox.addWidget(btns)
        btns.accepted.connect(dlg.accept); btns.rejected.connect(dlg.reject)
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            it = listw.currentItem()
            if it:
                idx = listw.row(it)
                self.remove_vehicle(self.vehicles[idx])

    def add_vehicle(self, veh_type: str, strength: int, icon_path: str|None=None):
        panel = VehiclePanel(veh_type, strength, self.pool, icon_path)
        panel.removeRequested.connect(self.remove_vehicle)
        self.veh_layout.insertWidget(self.veh_layout.count()-1, panel)
        self.vehicles.append(panel)

    def remove_vehicle(self, panel: VehiclePanel):
        panel.setParent(None)
        self.veh_layout.removeWidget(panel)
        try: self.vehicles.remove(panel)
        except ValueError: pass

    def save_json(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Speichern", "zuweisung.json", "JSON (*.json)") # Öffnet Dialog mit Titel speichern als Widget, Standardname für Datei ist zuweisung und Filter ist .Json
        if not path: return #ist Pfad leer, wird Methode beendet
        data = {
            "people": [self.pool.item(i).text() for i in range(self.pool.count())], # nimmt alle Dateien aus self.pool, extrahiert jedes Item und erstellt Liste
            "vehicles": [v.to_dict() for v in self.vehicles], # Ruft für jedes Fahrzeug-Panel self.vehicles dessen ti_dict Methode auf, diese liefert ein Dictionary mit allen Nötigen Fahrzeugdaten
        }
        with open(path, "w", encoding="utf-8") as f: #Öffnet Zieldatei im Schreibmodus
            json.dump(data, f, ensure_ascii=False, indent=2) #Speichert Data Dictionary als formatierte JSON Datei, ensure Ascii: Umlaute bleiben lesbar, indent=2: Einrückung mit zwei Leerzeichen

    def load_json(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Öffnen", "", "JSON (*.json)") #Dialogöffnen über Öffnen (nur .json Dateien), path enthält den Dateipfad
        if not path: return #Wenn Nutzer abbricht (path leer), Methode beendet
        with open(path, "r", encoding="utf-8") as f: #öffnet Datei im UTF Format
            data = json.load(f) # lädt kompletten Json Inhalt in Dictionary data
        self.pool.clear(); [self.pool.addItem(n) for n in data.get("people", [])] #self.pool ist ein QListWidget, Liste wird geleert mit clear. Alle Namen aus data["people"] als neue Einträge hinzufügen
        for v in self.vehicles: v.setParent(None) # self.vehicles ist eine Liste von Fahrzeug-Panels, für jedes Fahrezeug wird der Eltern-Container entfernt
        self.vehicles.clear() # Interne Liste leeren
        for vd in data.get("vehicles", []): #iteriert über jedes Fahrzeug
            panel = VehiclePanel(vd.get("type", "Fahrzeug"), int(vd.get("strength", 6)), self.pool, vd.get("icon", "")) # neues Panel mit Attributen und Referenze auf self.pool (Personenzuordnung)  vd.get mit 6 ist ein Standardwert, Icon wird nur genutzt, wenn es in JSOn enthalten ist
            panel.from_dict(vd) # Füllt Panel mit Detailwerten aus JSON
            panel.removeRequested.connect(self.remove_vehicle) # Verbindet Singal mit der Json, sobald ein Fahrzeug entfernt wird
            self.veh_layout.insertWidget(self.veh_layout.count()-1, panel) # Fügt Panel ins Layout eib
            self.vehicles.append(panel) # Speichert das neue Panel in interner self.vehicles Liste

    def export_pdf(self):
        from PyQt6.QtGui import QPdfWriter, QPageSize, QPainter
        from PyQt6 import QtCore, QtGui, QtWidgets

        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Als PDF exportieren", "BFTag-Zuweisung.pdf", "PDF (*.pdf)"
        )
        if not path:
            return

        try:
            # --- Parameter (ggf. anpassen) ---
            DPI = 300
            MARGIN_MM = 8  # Seitenränder
            TITLE_MM = 5  # Platz für Titel
            SHOW_TITLE = True
            TITLE_TEXT = f"BF-Tag – Zuweisung ({QtCore.QDate.currentDate().toString('dd.MM.yyyy')})"
            # ----------------------------------

            page = QPageSize(QPageSize.PageSizeId.A4)
            mm = page.size(QPageSize.Unit.Millimeter)
            page_w = int(mm.width() / 25.4 * DPI)
            page_h = int(mm.height() / 25.4 * DPI)
            margin = int(MARGIN_MM / 25.4 * DPI)
            title_h = int(TITLE_MM / 25.4 * DPI) if SHOW_TITLE else 0

            pdf = QPdfWriter(path)
            pdf.setResolution(DPI)
            pdf.setPageSize(page)

            # --- Widget als Gesamtbild aufnehmen ---
            w = self.veh_container
            if w.layout():
                w.layout().activate()
            w.adjustSize()
            pix: QtGui.QPixmap = w.grab()  # komplettes Widget, nicht nur sichtbar

            # verfügbare Zeichenfläche (ohne Ränder/Titel)
            avail_w = page_w - 2 * margin
            avail_h = page_h - margin - title_h

            # Maßstab genau auf Seitenbreite (kein Überstand!)
            scale = avail_w / max(1, pix.width())
            # Wie viel Quell-Höhe passt pro Seite (in Pixmap-Koordinaten)
            src_h_per_page = int(avail_h / max(1e-6, scale))

            p = QPainter(pdf)

            y_src = 0
            while y_src < pix.height():
                p.save()

                if SHOW_TITLE:
                    p.setFont(QtGui.QFont("", 11, QtGui.QFont.Weight.Bold))
                    p.drawText(margin, margin + int(3 / 25.4 * DPI), TITLE_TEXT)

                # Ziel-Rechteck exakt seitenbreit
                dst_x = margin
                dst_y = margin + title_h
                dst_w = avail_w
                this_src_h = min(src_h_per_page, pix.height() - y_src)
                dst_h = int(this_src_h * scale)

                dst_rect = QtCore.QRect(dst_x, dst_y, dst_w, dst_h)
                src_rect = QtCore.QRect(0, y_src, pix.width(), this_src_h)
                p.drawPixmap(dst_rect, pix, src_rect)

                p.restore()
                y_src += this_src_h
                if y_src < pix.height():
                    pdf.newPage()

            p.end()
            QtWidgets.QMessageBox.information(self, "PDF exportiert", f"Gespeichert unter:\n{path}")

        except Exception as ex:
            QtWidgets.QMessageBox.critical(self, "Fehler beim PDF-Export", str(ex))


def resource_path(rel: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, rel)

def load_app_icon() -> QtGui.QIcon:
    candidates = ["FFWHTG.png"]
    for rel in candidates:
        path = resource_path(rel)
        if os.path.exists(path):
            ic = QtGui.QIcon(path)
            if not ic.isNull():
                return ic
    return QtGui.QIcon()  # leer

if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    icon = QtGui.QIcon(resource_path("FWHTG.ico"))
    app.setWindowIcon(icon)

    w = MainWindow()
    w.setWindowIcon(icon)  # optional
    w.show()
    app.exec()