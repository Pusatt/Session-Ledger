"""Ana pencere."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QAction, QGuiApplication, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMainWindow, QMenu, QPlainTextEdit, QPushButton, QSizePolicy, QSplitter, QStackedWidget, QStatusBar,
    QTableView, QTabWidget, QToolButton, QVBoxLayout, QWidget,
)

from .. import APP_NAME, __version__
from ..archive import Archive
from ..report import (DATA_LIMIT_NOTE, RANGES, Report, build_report, day_name, fmt_date, fmt_duration,
                      month_label, text_report)
from ..scanner import ScanResult, run_scan
from . import theme
from .tables import BarDelegate, Cell, RowsModel, SearchProxy


# ------------------------------------------------------------------ arka plan taraması
class ScanWorker(QObject):
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, db_path: Path | None):
        super().__init__()
        self.db_path = db_path

    @Slot()
    def run(self):
        try:
            arch = Archive(self.db_path) if self.db_path else Archive()
            try:
                res = run_scan(arch)
            finally:
                arch.close()
            self.finished.emit(res)
        except Exception as exc:  # pragma: no cover
            self.failed.emit(f"{exc.__class__.__name__}: {exc}")


# ------------------------------------------------------------------ küçük bileşenler
class SummaryCard(QFrame):
    def __init__(self, caption: str, parent=None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(2)
        self.caption = QLabel(caption, objectName="cardCaption")
        self.value = QLabel("–", objectName="cardValue")
        self.value.setMinimumWidth(10)
        self.value.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.hint = QLabel(" ", objectName="cardHint")
        self.hint.setMinimumWidth(10)
        for w in (self.caption, self.value, self.hint):
            lay.addWidget(w)

    def set(self, value: str, hint: str = "") -> None:
        self._full = value
        self.hint.setText(hint or " ")
        self.hint.setToolTip(hint)
        self._elide()

    def _elide(self) -> None:
        full = getattr(self, "_full", "–")
        avail = max(60, self.contentsRect().width() - 4)
        shown = self.value.fontMetrics().elidedText(full, Qt.TextElideMode.ElideRight, avail)
        self.value.setText(shown)
        self.value.setToolTip(full if shown != full else "")

    def resizeEvent(self, ev):  # noqa: N802
        super().resizeEvent(ev)
        self._elide()


class EmptyState(QWidget):
    def __init__(self, title: str, detail: str = "", parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.addStretch(1)
        self.title = QLabel(title, objectName="sectionTitle", alignment=Qt.AlignmentFlag.AlignCenter)
        self.detail = QLabel(detail, objectName="muted", alignment=Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        lay.addWidget(self.title)
        lay.addWidget(self.detail)
        lay.addStretch(1)

    def set(self, title: str, detail: str = "") -> None:
        self.title.setText(title)
        self.detail.setText(detail)


def make_table(model: RowsModel, sortable: bool = True) -> tuple[QTableView, SearchProxy]:
    proxy = SearchProxy()
    proxy.setSourceModel(model)
    view = QTableView()
    view.setModel(proxy)
    view.setSortingEnabled(sortable)
    view.setAlternatingRowColors(False)
    view.setShowGrid(False)
    view.setWordWrap(False)
    view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
    view.verticalHeader().setVisible(False)
    view.verticalHeader().setDefaultSectionSize(38)
    view.verticalHeader().setMinimumSectionSize(30)
    hh = view.horizontalHeader()
    hh.setHighlightSections(False)
    hh.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    hh.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    hh.setStretchLastSection(True)
    hh.setMinimumSectionSize(60)
    view.setFrameShape(QFrame.Shape.NoFrame)
    copy = QAction("Seçili satırları kopyala", view)
    copy.setShortcut(QKeySequence.StandardKey.Copy)
    copy.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
    copy.triggered.connect(lambda: _copy_selection(view))
    view.addAction(copy)
    view.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
    return view, proxy


def _copy_selection(view: QTableView) -> None:
    rows = sorted({i.row() for i in view.selectionModel().selectedIndexes()})
    if not rows:
        return
    m = view.model()
    cols = m.columnCount()
    lines = [" | ".join(str(m.headerData(c, Qt.Orientation.Horizontal)) for c in range(cols))]
    for r in rows:
        lines.append(" | ".join(str(m.index(r, c).data() or "") for c in range(cols)))
    QGuiApplication.clipboard().setText("\n".join(lines))


# ------------------------------------------------------------------ ana pencere
class MainWindow(QMainWindow):
    SESSION_HEADERS = ["Tarih", "Gün", "Açılış", "Kapanış", "Süre", "Kaynak", "Uygulama"]

    def __init__(self, archive: Archive, icon: QIcon | None = None):
        super().__init__()
        self.archive = archive
        self.report: Report | None = None
        self.range_id = self._meta("range") or "1w"
        self.theme_pref = self._meta("theme") or "system"
        self._thread: QThread | None = None
        self._worker: ScanWorker | None = None
        self._last_scan: ScanResult | None = None

        self.setWindowTitle(APP_NAME)
        if icon is not None:
            self.setWindowIcon(icon)
        self.resize(1200, 780)
        self.setMinimumSize(980, 640)
        self._build()
        self.apply_theme()
        self.refresh_view()
        QTimer.singleShot(150, self.start_scan)  # açılışta bir kez tara

    # -------------------------------------------------------------- ayarlar (arşivde saklanır)
    def _meta(self, key: str) -> str | None:
        try:
            row = self.archive.conn.execute("SELECT v FROM meta WHERE k=?", (f"ui.{key}",)).fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def _set_meta(self, key: str, value: str) -> None:
        try:
            self.archive.conn.execute("INSERT OR REPLACE INTO meta(k, v) VALUES(?, ?)", (f"ui.{key}", value))
            self.archive.conn.commit()
        except Exception:
            pass

    # -------------------------------------------------------------- arayüz
    def _build(self):
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(28, 22, 28, 14)
        outer.setSpacing(16)

        # Başlık satırı
        head = QHBoxLayout()
        head.setSpacing(12)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        titles.addWidget(QLabel(APP_NAME, objectName="title"))
        titles.addWidget(QLabel("Yerel günlük kayıtlarından oluşturulan oturum özeti", objectName="subtitle"))
        head.addLayout(titles)
        head.addStretch(1)
        self.theme_btn = QToolButton(objectName="ghost")
        self.theme_btn.setText("Görünüm")
        self.theme_btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.theme_btn)
        self._theme_actions = {}
        for key, label in (("system", "Sistem ayarını izle"), ("light", "Açık"), ("dark", "Koyu")):
            act = menu.addAction(label)
            act.setCheckable(True)
            act.triggered.connect(lambda _=False, k=key: self.set_theme(k))
            self._theme_actions[key] = act
        self.theme_btn.setMenu(menu)
        head.addWidget(self.theme_btn, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)

        # Araç satırı: aralık seçici + işlemler
        bar = QHBoxLayout()
        bar.setSpacing(10)
        seg = QFrame(objectName="segmented")
        seg_l = QHBoxLayout(seg)
        seg_l.setContentsMargins(3, 3, 3, 3)
        seg_l.setSpacing(2)
        self.range_group = QButtonGroup(self)
        self.range_group.setExclusive(True)
        for rid, label, _delta in RANGES:
            b = QPushButton(label, objectName="segment")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setProperty("rid", rid)
            b.setChecked(rid == self.range_id)
            self.range_group.addButton(b)
            seg_l.addWidget(b)
        self.range_group.buttonClicked.connect(self._on_range)
        bar.addWidget(seg)
        bar.addStretch(1)
        self.scan_label = QLabel("", objectName="faint")
        bar.addWidget(self.scan_label)
        self.refresh_btn = QPushButton("Yenile")
        self.refresh_btn.setToolTip("Yerel günlükleri yeniden tara (F5)")
        self.refresh_btn.clicked.connect(self.start_scan)
        self.copy_btn = QPushButton("Raporu Kopyala", objectName="primary")
        self.copy_btn.setToolTip("Düz metin raporu panoya kopyala (Ctrl+Shift+C)")
        self.copy_btn.clicked.connect(self.copy_report)
        for b in (self.refresh_btn, self.copy_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            bar.addWidget(b)
        outer.addLayout(bar)

        # Özet kartları
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.card_total = SummaryCard("Toplam süre")
        self.card_count = SummaryCard("Oturum sayısı")
        self.card_top = SummaryCard("En çok kullanılan")
        self.card_long = SummaryCard("En uzun oturum")
        for c in (self.card_total, self.card_count, self.card_top, self.card_long):
            cards.addWidget(c)
        outer.addLayout(cards)
        self.limit_note = QLabel("", objectName="faint")
        self.limit_note.setWordWrap(True)
        self.limit_note.hide()
        outer.addWidget(self.limit_note)

        # Sekmeler
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(False)
        outer.addWidget(self.tabs, 1)

        # 1) Oturumlar
        self.sessions_model = RowsModel(self.SESSION_HEADERS, right_cols=(4,))
        self.sessions_view, self.sessions_proxy = make_table(self.sessions_model)
        page = QWidget()
        pl = QVBoxLayout(page)
        pl.setContentsMargins(16, 14, 16, 8)
        pl.setSpacing(10)
        row = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Uygulama, kaynak, gün veya tarih ara…")
        self.search.setClearButtonEnabled(True)
        self.search.setMinimumWidth(340)
        self.search.setMaximumWidth(420)
        self.search.textChanged.connect(self._on_search)
        row.addWidget(self.search)
        row.addStretch(1)
        self.count_label = QLabel("", objectName="muted")
        row.addWidget(self.count_label)
        pl.addLayout(row)
        self.sessions_stack = QStackedWidget()
        self.sessions_empty = EmptyState("Seçili aralıkta kayıt bulunamadı.")
        self.sessions_stack.addWidget(self.sessions_view)
        self.sessions_stack.addWidget(self.sessions_empty)
        pl.addWidget(self.sessions_stack, 1)
        self.tabs.addTab(page, "Oturumlar")

        # 2) Günlük kırılım
        self.days_model = RowsModel(["Tarih", "Gün", "Oturum", "Süre", "Dağılım"], right_cols=(2, 3))
        self.days_view, _ = make_table(self.days_model)
        self.days_delegate = BarDelegate("#3A79C2", "#EDEDED", self.days_view)
        self.days_view.setItemDelegateForColumn(4, self.days_delegate)
        self.days_tab_index = self.tabs.addTab(self._wrap(self.days_view), "Günlük Kırılım")

        # 3) Kaynak / uygulama özetleri
        self.src_model = RowsModel(["Kaynak", "Oturum", "Süre", "Pay"], right_cols=(1, 2))
        self.app_model = RowsModel(["Uygulama", "Kaynak", "Oturum", "Süre", "Pay"], right_cols=(2, 3))
        self.src_view, _ = make_table(self.src_model)
        self.app_view, _ = make_table(self.app_model)
        self.src_delegate = BarDelegate("#3A79C2", "#EDEDED", self.src_view)
        self.app_delegate = BarDelegate("#3A79C2", "#EDEDED", self.app_view)
        self.src_view.setItemDelegateForColumn(3, self.src_delegate)
        self.app_view.setItemDelegateForColumn(4, self.app_delegate)
        sp = QSplitter(Qt.Orientation.Horizontal)
        sp.setChildrenCollapsible(False)
        sp.setHandleWidth(18)
        sp.addWidget(self._titled("Kaynak bazlı toplam", self.src_view))
        sp.addWidget(self._titled("Uygulama bazlı toplam", self.app_view))
        sp.setSizes([420, 680])
        w = QWidget()
        wl = QVBoxLayout(w)
        wl.setContentsMargins(16, 14, 16, 8)
        wl.addWidget(sp)
        self.tabs.addTab(w, "Kaynak ve Uygulama Özeti")

        # 4) Düz metin rapor
        tp = QWidget()
        tl = QVBoxLayout(tp)
        tl.setContentsMargins(16, 14, 16, 8)
        tl.setSpacing(10)
        trow = QHBoxLayout()
        trow.addWidget(QLabel("E-posta gövdesine doğrudan yapıştırılabilecek sade metin.", objectName="muted"))
        trow.addStretch(1)
        copy2 = QPushButton("Panoya Kopyala")
        copy2.setCursor(Qt.CursorShape.PointingHandCursor)
        copy2.clicked.connect(self.copy_report)
        trow.addWidget(copy2)
        tl.addLayout(trow)
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFont(theme.mono_font())
        self.preview.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        frame = QFrame(objectName="card")
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(1, 1, 1, 1)
        fl.addWidget(self.preview)
        tl.addWidget(frame, 1)
        self.tabs.addTab(tp, "Metin Raporu")

        # Durum çubuğu
        sb = QStatusBar()
        sb.setSizeGripEnabled(False)
        self.setStatusBar(sb)
        self.status_left = QLabel("")
        self.status_right = QLabel("")
        sb.addWidget(self.status_left, 1)
        sb.addPermanentWidget(self.status_right)

        # Kısayollar
        for seq, fn in ((QKeySequence("F5"), self.start_scan), (QKeySequence("Ctrl+Shift+C"), self.copy_report),
                        (QKeySequence("Ctrl+F"), lambda: (self.tabs.setCurrentIndex(0), self.search.setFocus()))):
            a = QAction(self)
            a.setShortcut(seq)
            a.triggered.connect(fn)
            self.addAction(a)

    def _wrap(self, w: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 8)
        lay.addWidget(w)
        return box

    def _titled(self, title: str, w: QWidget) -> QWidget:
        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lay.addWidget(QLabel(title, objectName="sectionTitle"))
        lay.addWidget(w, 1)
        return box

    # -------------------------------------------------------------- tema
    def set_theme(self, pref: str):
        self.theme_pref = pref
        self._set_meta("theme", pref)
        self.apply_theme()

    def apply_theme(self):
        dark = self.theme_pref == "dark" or (self.theme_pref == "system" and theme.system_prefers_dark())
        t = theme.DARK if dark else theme.LIGHT
        theme.apply(QApplication.instance(), t)
        for k, a in self._theme_actions.items():
            a.setChecked(k == self.theme_pref)
        for d in (self.days_delegate, self.src_delegate, self.app_delegate):
            d.set_colors(t.bar, t.bar_track)
        from PySide6.QtGui import QColor

        for m in (self.sessions_model, self.days_model, self.src_model, self.app_model):
            m.muted_color = QColor(t.text_faint)
        theme.set_dark_titlebar(self, dark)
        self.update()

    # -------------------------------------------------------------- tarama
    def start_scan(self):
        if self._thread is not None:
            return
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("Taranıyor…")
        self.scan_label.setText("")
        self.status_left.setText("Yerel günlük dosyaları salt okunur olarak taranıyor…")
        self._thread = QThread(self)
        self._worker = ScanWorker(self.archive.path)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.finished.connect(self._scan_done)
        self._worker.failed.connect(self._scan_failed)
        self._thread.start()

    def _end_thread(self):
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(5000)
            self._thread.deleteLater()
        if self._worker is not None:
            self._worker.deleteLater()
        self._thread = None
        self._worker = None
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("Yenile")

    @Slot(object)
    def _scan_done(self, res: ScanResult):
        self._end_thread()
        self._last_scan = res
        self.refresh_view()

    @Slot(str)
    def _scan_failed(self, msg: str):
        self._end_thread()
        self.status_left.setText(f"Tarama tamamlanamadı ({msg}). Arşivdeki kayıtlar gösteriliyor.")

    # -------------------------------------------------------------- görünüm
    def _on_range(self, btn):
        self.range_id = btn.property("rid")
        self._set_meta("range", self.range_id)
        self.refresh_view()

    def _on_search(self, text: str):
        self.sessions_proxy.set_query(text)
        self._update_session_count()

    def _update_session_count(self):
        total = self.sessions_model.rowCount()
        shown = self.sessions_proxy.rowCount()
        if total == 0:
            self.count_label.setText("")
            self.sessions_empty.set("Seçili aralıkta kayıt bulunamadı.",
                                    "Farklı bir zaman aralığı seçebilir veya Yenile ile yeniden tarayabilirsiniz.")
            self.sessions_stack.setCurrentIndex(1)
        elif shown == 0:
            self.count_label.setText(f"0 / {total} kayıt")
            self.sessions_empty.set("Aramayla eşleşen kayıt yok.", "Arama metnini değiştirerek tekrar deneyin.")
            self.sessions_stack.setCurrentIndex(1)
        else:
            self.count_label.setText(f"{shown} kayıt" if shown == total else f"{shown} / {total} kayıt")
            self.sessions_stack.setCurrentIndex(0)

    def refresh_view(self):
        now = datetime.now()
        rid, label, delta = next(r for r in RANGES if r[0] == self.range_id)
        # Birleştirme ve gece yarısı taşmaları için biraz daha geniş yükle
        since = None if delta is None else now - delta - (delta / 4)
        sessions = self.archive.load(since=since, until=now)
        rep = build_report(sessions, rid, now)
        self.report = rep
        self._fill_cards(rep)
        self._fill_sessions(rep)
        self._fill_days(rep)
        self._fill_buckets(rep)
        self.preview.setPlainText(text_report(rep))
        if rep.is_long:
            extra = f" En eski kayıt: {fmt_date(rep.earliest)}." if rep.earliest else ""
            self.limit_note.setText(DATA_LIMIT_NOTE + extra)
            self.limit_note.show()
        else:
            self.limit_note.hide()
        self._fill_status()

    def _fill_cards(self, rep: Report):
        n_days = rep.span_days
        self.card_total.set(fmt_duration(rep.total_seconds, short=True),
                            f"{rep.range_label} · günlük ort. {fmt_duration(rep.total_seconds / n_days)}")
        avg = rep.total_seconds / rep.count if rep.count else 0
        self.card_count.set(str(rep.count),
                            f"ort. oturum {fmt_duration(avg)} · {rep.active_days} aktif gün" if rep.count else "Kayıt yok")
        if rep.by_app:
            top = rep.by_app[0]
            self.card_top.set(top.label, f"{fmt_duration(top.seconds)} · {top.sessions} oturum")
        else:
            self.card_top.set("–", "Kayıt yok")
        lg = rep.longest
        if lg:
            self.card_long.set(fmt_duration(lg.seconds, short=True),
                               f"{lg.app} · {fmt_date(lg.start)} {lg.start:%H:%M}")
        else:
            self.card_long.set("–", "Kayıt yok")

    def _fill_sessions(self, rep: Report):
        rows = []
        for s in rep.sessions:
            close_txt = s.end.strftime("%H:%M")
            tip = ""
            if s.end.date() != s.start.date():
                close_txt += f"  (+{(s.end.date() - s.start.date()).days})"
                tip = f"Kapanış: {fmt_date(s.end)} {s.end:%H:%M}"
            if s.estimated:
                close_txt = "~" + close_txt
                tip = (tip + "\n" if tip else "") + "Kapanış saati günlükte yok; dosya zamanından tahmin edildi."
            rows.append([
                Cell(fmt_date(s.start), s.start),
                Cell(day_name(s.start), (s.start.weekday(), s.start)),
                Cell(s.start.strftime("%H:%M"), s.start.strftime("%H:%M:%S")),
                Cell(close_txt, s.end, tooltip=tip, muted=s.estimated),
                Cell(fmt_duration(s.seconds), s.seconds, align="right"),
                Cell(s.source, s.source.lower()),
                Cell(s.app + ("  +" + str(len(s.extra["concurrent"])) if s.extra.get("concurrent") else ""),
                     s.app.lower(),
                     tooltip=s.app + ("\nAynı anda açık olan ve tek oturum sayılanlar:\n• "
                                      + "\n• ".join(s.extra["concurrent"]) if s.extra.get("concurrent") else "")),
            ])
        self.sessions_model.set_rows(rows)
        v = self.sessions_view
        if v.horizontalHeader().sortIndicatorSection() < 0 or not getattr(self, "_sorted_once", False):
            v.sortByColumn(0, Qt.SortOrder.DescendingOrder)
            self._sorted_once = True
        widths = [110, 105, 80, 120, 105, 140]
        for i, wd in enumerate(widths):
            v.setColumnWidth(i, wd)
        self._update_session_count()

    def _fill_days(self, rep: Report):
        mx = max((d.seconds for d in rep.days), default=0) or 1
        total = rep.total_seconds or 1
        rows = []
        monthly = rep.period == "month"
        self.days_model.headers = (["Ay", "Aktif gün", "Oturum", "Süre", "Dağılım"] if monthly
                                   else ["Tarih", "Gün", "Oturum", "Süre", "Dağılım"])
        self.days_model.right_cols = {1, 2, 3} if monthly else {2, 3}
        self.tabs.setTabText(self.days_tab_index, "Aylık Kırılım" if monthly else "Günlük Kırılım")
        for d in rep.days:
            pct = 100 * d.seconds / total if rep.total_seconds else 0
            if monthly:
                first = [Cell(month_label(d.day), d.day),
                         Cell(str(d.active_days), d.active_days, align="right", muted=d.active_days == 0)]
            else:
                first = [Cell(fmt_date(d.day), d.day), Cell(day_name(d.day), (d.day.weekday(), d.day))]
            rows.append(first + [
                Cell(str(d.sessions), d.sessions, align="right", muted=d.sessions == 0),
                Cell(fmt_duration(d.seconds) if d.seconds else "—", d.seconds, align="right", muted=not d.seconds),
                Cell(f"{pct:.0f} %", d.seconds, fraction=d.seconds / mx),
            ])
        self.days_model.set_rows(rows)
        self.days_view.sortByColumn(0, Qt.SortOrder.DescendingOrder)
        for i, wd in enumerate([140, 110, 90, 120]):
            self.days_view.setColumnWidth(i, wd)

    def _fill_buckets(self, rep: Report):
        total = rep.total_seconds or 1
        mx = max((b.seconds for b in rep.by_source), default=0) or 1
        self.src_model.set_rows([[
            Cell(b.label, b.label.lower()),
            Cell(str(b.sessions), b.sessions, align="right"),
            Cell(fmt_duration(b.seconds), b.seconds, align="right"),
            Cell(f"{100 * b.seconds / total:.0f} %", b.seconds, fraction=b.seconds / mx),
        ] for b in rep.by_source])
        mx = max((b.seconds for b in rep.by_app), default=0) or 1
        self.app_model.set_rows([[
            Cell(b.label, b.label.lower(), tooltip=b.label),
            Cell(b.extra, b.extra.lower()),
            Cell(str(b.sessions), b.sessions, align="right"),
            Cell(fmt_duration(b.seconds), b.seconds, align="right"),
            Cell(f"{100 * b.seconds / total:.0f} %", b.seconds, fraction=b.seconds / mx),
        ] for b in rep.by_app])
        for v, widths in ((self.src_view, [130, 70, 100]), (self.app_view, [220, 140, 70, 100])):
            v.sortByColumn(len(widths) - 1, Qt.SortOrder.DescendingOrder)
            for i, wd in enumerate(widths):
                v.setColumnWidth(i, wd)

    def _fill_status(self):
        res = self._last_scan
        if res is None:
            self.status_left.setText("Arşivdeki kayıtlar gösteriliyor.")
        else:
            parts = [f"Son tarama {res.finished_at:%H:%M}",
                     f"{res.files} günlük dosyası okundu",
                     f"{res.added} yeni kayıt arşivlendi" if res.added else "yeni kayıt yok"]
            if res.errors:
                parts.append(f"{len(res.errors)} kaynak okunamadı")
            self.status_left.setText("  ·  ".join(parts))
            self.status_left.setToolTip("\n".join(res.errors) if res.errors else "")
            self.scan_label.setText(f"Güncellendi {res.finished_at:%H:%M}")
        try:
            n = self.archive.count()
        except Exception:
            n = 0
        where = str(self.archive.path) if self.archive.path else "yalnızca bellek (kalıcı arşive yazılamadı)"
        self.status_right.setText(f"Arşiv: {n} kayıt  ·  v{__version__}")
        self.status_right.setToolTip(where)

    # -------------------------------------------------------------- kopyalama
    def copy_report(self):
        if self.report is None:
            return
        QGuiApplication.clipboard().setText(text_report(self.report))
        self.copy_btn.setText("Kopyalandı ✓")
        self.statusBar().showMessage("Rapor panoya kopyalandı.", 2500)
        QTimer.singleShot(1600, lambda: self.copy_btn.setText("Raporu Kopyala"))

    def closeEvent(self, ev):
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait(3000)
        super().closeEvent(ev)
