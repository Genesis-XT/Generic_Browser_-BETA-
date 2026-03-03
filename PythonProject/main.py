import sys
from PyQt5.QtCore import (
    QUrl, Qt, QPropertyAnimation, QEasingCurve,
    QTimer, QPoint, pyqtSignal, QStringListModel
)
from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLineEdit, QLabel, QPushButton, QProgressBar,
    QShortcut, QMenu, QStatusBar, QTabWidget, QCompleter,
    QGraphicsOpacityEffect
)
from PyQt5.QtWebEngineWidgets import QWebEngineView, QWebEnginePage
from PyQt5.QtGui import QColor, QKeySequence, QPalette, QCursor, QIcon


# ─────────────────────────────────────────────
#  HISTORY STORE
# ─────────────────────────────────────────────
class BrowsingHistory:
    def __init__(self):
        self.urls = []
        self.titles = {}

    def add(self, url: str, title: str = ""):
        if not url or url == "about:blank":
            return
        if url in self.urls:
            self.urls.remove(url)
        self.urls.insert(0, url)
        self.urls = self.urls[:300]
        if title:
            self.titles[url] = title


history_store = BrowsingHistory()
bookmarks = []  # list of {"url": str, "title": str}


# ─────────────────────────────────────────────
#  WEB PAGE (handles new-window / target=_blank)
# ─────────────────────────────────────────────
class BrowserPage(QWebEnginePage):
    new_tab_requested = pyqtSignal(QUrl)

    def createWindow(self, _type):
        page = BrowserPage(self)
        page.urlChanged.connect(lambda url: self.new_tab_requested.emit(url))
        return page


# ─────────────────────────────────────────────
#  BROWSER TAB
# ─────────────────────────────────────────────
class BrowserTab(QWebEngineView):
    title_updated   = pyqtSignal(str)
    favicon_updated = pyqtSignal(QIcon)

    def __init__(self, parent_window=None):
        super().__init__()
        self.parent_window = parent_window

        page = BrowserPage(self)
        self.setPage(page)
        page.new_tab_requested.connect(self._handle_new_tab)

        self.titleChanged.connect(self.title_updated)
        self.iconChanged.connect(self.favicon_updated)
        self.loadFinished.connect(self._on_loaded)
        self.setUrl(QUrl("https://www.google.com"))

    def _on_loaded(self, ok):
        history_store.add(self.url().toString(), self.title())

    def _handle_new_tab(self, url: QUrl):
        if self.parent_window:
            self.parent_window.add_new_tab(url)


# ─────────────────────────────────────────────
#  SMART URL BAR
# ─────────────────────────────────────────────
class UrlBar(QLineEdit):
    def __init__(self):
        super().__init__()
        self.setPlaceholderText("  Search Google or enter URL…")
        self.setMinimumHeight(36)
        self._comp = QCompleter(self)
        self._comp.setCaseSensitivity(Qt.CaseInsensitive)
        self._comp.setMaxVisibleItems(8)
        self.setCompleter(self._comp)

    def focusInEvent(self, e):
        super().focusInEvent(e)
        model = QStringListModel(history_store.urls, self._comp)
        self._comp.setModel(model)
        QTimer.singleShot(0, self.selectAll)

    def contextMenuEvent(self, e):
        m = self.createStandardContextMenu()
        m.setStyleSheet(MENU_STYLE)
        m.exec_(e.globalPos())


# ─────────────────────────────────────────────
#  BOOKMARK BAR
# ─────────────────────────────────────────────
class BookmarkBar(QWidget):
    navigate = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(30)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(12, 0, 12, 0)
        self._layout.setSpacing(4)
        self._btns = []

    def refresh(self):
        for b in self._btns:
            self._layout.removeWidget(b)
            b.deleteLater()
        self._btns.clear()

        for bm in bookmarks:
            label = (bm.get("title") or bm["url"])[:24]
            b = QPushButton(label)
            b.setFixedHeight(22)
            b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(BM_BTN_STYLE)
            url = bm["url"]
            b.clicked.connect(lambda _, u=url: self.navigate.emit(u))
            self._layout.addWidget(b)
            self._btns.append(b)

        self._layout.addStretch()


# ─────────────────────────────────────────────
#  LOADING BAR
# ─────────────────────────────────────────────
class LoadingBar(QProgressBar):
    def __init__(self):
        super().__init__()
        self.setFixedHeight(3)
        self.setTextVisible(False)
        self.setRange(0, 100)
        self.hide()
        self.setStyleSheet("""
            QProgressBar { background: transparent; border: none; }
            QProgressBar::chunk {
                background: qlineargradient(x1:0,y1:0,x2:1,y2:0,
                    stop:0 #00d4ff, stop:0.5 #a855f7, stop:1 #ec4899);
                border-radius: 2px;
            }
        """)


# ─────────────────────────────────────────────
#  MAIN WINDOW
# ─────────────────────────────────────────────
class Browser(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NovaBrowser")
        self.setGeometry(80, 60, 1440, 900)
        self.setMinimumSize(900, 600)
        self._anims = []

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # toolbar
        self._toolbar = self._make_toolbar()
        layout.addWidget(self._toolbar)

        # loading bar
        self.loading_bar = LoadingBar()
        layout.addWidget(self.loading_bar)

        # bookmark bar
        self.bm_bar = BookmarkBar()
        self.bm_bar.navigate.connect(self._go)
        layout.addWidget(self.bm_bar)
        self.bm_bar.hide()

        # tabs
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setUsesScrollButtons(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self._on_tab_switch)
        layout.addWidget(self.tabs)

        # status bar
        self.sb = QStatusBar()
        self.sb.setFixedHeight(22)
        self.setStatusBar(self.sb)

        self._shortcuts()
        self.add_new_tab()
        self.setStyleSheet(THEME)

    # ── TOOLBAR ──────────────────────────────
    def _make_toolbar(self):
        bar = QWidget()
        bar.setObjectName("Toolbar")
        bar.setFixedHeight(58)
        h = QHBoxLayout(bar)
        h.setContentsMargins(12, 10, 12, 10)
        h.setSpacing(6)

        def btn(icon, tip, slot, name="NavBtn"):
            b = QPushButton(icon)
            b.setToolTip(tip)
            b.setFixedSize(34, 34)
            b.setCursor(Qt.PointingHandCursor)
            b.setObjectName(name)
            b.clicked.connect(slot)
            return b

        self.btn_back    = btn("◀", "Back  Alt+←",    lambda: self._cur() and self._cur().back())
        self.btn_fwd     = btn("▶", "Forward  Alt+→", lambda: self._cur() and self._cur().forward())
        self.btn_reload  = btn("↻", "Reload  F5",      self._reload_or_stop)
        self.btn_home    = btn("⌂", "Home",            lambda: self._go("https://www.google.com"))
        self.btn_back.setEnabled(False)
        self.btn_fwd.setEnabled(False)

        for b in (self.btn_back, self.btn_fwd, self.btn_reload, self.btn_home):
            h.addWidget(b)

        # divider
        div = QLabel()
        div.setFixedSize(1, 22)
        div.setStyleSheet("background:rgba(255,255,255,0.12);")
        h.addWidget(div)

        # lock icon
        self.lock = QLabel("🔒")
        self.lock.setFixedWidth(24)
        self.lock.setAlignment(Qt.AlignCenter)
        h.addWidget(self.lock)

        # url bar
        self.url_bar = UrlBar()
        self.url_bar.returnPressed.connect(lambda: self._go(self.url_bar.text().strip()))
        h.addWidget(self.url_bar, stretch=1)

        # right-side buttons
        self.btn_star = btn("☆", "Bookmark  Ctrl+D", self._toggle_bm, "StarBtn")
        h.addWidget(self.btn_star)
        h.addWidget(btn("+", "New Tab  Ctrl+T", lambda: self.add_new_tab(), "PlusBtn"))
        h.addWidget(btn("⋮", "Menu", self._menu, "NavBtn"))

        return bar

    # ── SHORTCUTS ────────────────────────────
    def _shortcuts(self):
        pairs = [
            ("Ctrl+T",           lambda: self.add_new_tab()),
            ("Ctrl+W",           lambda: self.close_tab(self.tabs.currentIndex())),
            ("Ctrl+Tab",         lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex()+1) % self.tabs.count())),
            ("Ctrl+Shift+Tab",   lambda: self.tabs.setCurrentIndex((self.tabs.currentIndex()-1) % self.tabs.count())),
            ("Ctrl+L",           lambda: (self.url_bar.setFocus(), self.url_bar.selectAll())),
            ("Ctrl+D",           self._toggle_bm),
            ("F5",               lambda: self._cur() and self._cur().reload()),
            ("Ctrl+R",           lambda: self._cur() and self._cur().reload()),
            ("Alt+Left",         lambda: self._cur() and self._cur().back()),
            ("Alt+Right",        lambda: self._cur() and self._cur().forward()),
            ("Ctrl++",           lambda: self._zoom(+0.1)),
            ("Ctrl+-",           lambda: self._zoom(-0.1)),
            ("Ctrl+0",           lambda: self._zoom(reset=True)),
        ]
        for key, fn in pairs:
            sc = QShortcut(QKeySequence(key), self)
            sc.activated.connect(fn)

    # ── TAB MANAGEMENT ───────────────────────
    def add_new_tab(self, url=None):
        tab = BrowserTab(parent_window=self)
        if url:
            tab.setUrl(url)

        tab.loadStarted.connect( lambda:    self._load_start(tab))
        tab.loadProgress.connect(lambda p:  self._load_prog(tab, p))
        tab.loadFinished.connect(lambda ok: self._load_done(tab, ok))
        tab.urlChanged.connect(  lambda u:  self._url_changed(tab, u))
        tab.title_updated.connect(  lambda t,   t2=tab: self._set_tab_title(t2, t))
        tab.favicon_updated.connect(lambda ico, t2=tab: self._set_tab_icon(t2, ico))

        i = self.tabs.addTab(tab, "New Tab")
        self.tabs.setCurrentIndex(i)
        self._fade(tab)
        return tab

    def close_tab(self, i):
        if self.tabs.count() > 1:
            w = self.tabs.widget(i)
            self.tabs.removeTab(i)
            if w:
                w.deleteLater()

    def _cur(self):
        return self.tabs.currentWidget()

    def _on_tab_switch(self, i):
        tab = self.tabs.widget(i)
        if isinstance(tab, BrowserTab):
            self._url_changed(tab, tab.url())
            self._fade(tab)

    # ── NAVIGATION ───────────────────────────
    def _go(self, text: str):
        tab = self._cur()
        if not tab:
            return
        t = text.strip()
        if t.startswith(("http://","https://","file://","ftp://","view-source:")):
            url = t
        elif "." in t and " " not in t:
            url = "https://" + t
        else:
            url = "https://www.google.com/search?q=" + t.replace(" ", "+")
        tab.setUrl(QUrl(url))

    def _url_changed(self, tab, url):
        if tab is not self._cur():
            return
        s = url.toString()
        self.url_bar.setText(s)
        self.lock.setText("🔒" if s.startswith("https") else "🔓")
        self.lock.setToolTip("Secure (HTTPS)" if s.startswith("https") else "Not secure")
        self.btn_star.setText("★" if any(b["url"]==s for b in bookmarks) else "☆")
        self.btn_back.setEnabled(tab.history().canGoBack())
        self.btn_fwd.setEnabled(tab.history().canGoForward())
        self.sb.showMessage(s, 5000)

    # ── LOAD EVENTS ──────────────────────────
    def _load_start(self, tab):
        if tab is not self._cur(): return
        self.btn_reload.setText("✕")
        self.loading_bar.setValue(0)
        self.loading_bar.show()

    def _load_prog(self, tab, p):
        if tab is not self._cur(): return
        self.loading_bar.setValue(p)

    def _load_done(self, tab, ok):
        if tab is not self._cur(): return
        self.btn_reload.setText("↻")
        self.loading_bar.hide()

    def _reload_or_stop(self):
        tab = self._cur()
        if tab:
            tab.stop() if self.btn_reload.text() == "✕" else tab.reload()

    # ── TAB TITLE / ICON ─────────────────────
    def _set_tab_title(self, tab, title: str):
        i = self.tabs.indexOf(tab)
        if i < 0: return
        short = (title[:22]+"…") if len(title) > 24 else title
        self.tabs.setTabText(i, short)
        self.tabs.setTabToolTip(i, title)
        if tab is self._cur():
            self.setWindowTitle(f"{title}  —  NovaBrowser")

    def _set_tab_icon(self, tab, icon: QIcon):
        i = self.tabs.indexOf(tab)
        if i >= 0:
            self.tabs.setTabIcon(i, icon)

    # ── BOOKMARKS ────────────────────────────
    def _toggle_bm(self):
        tab = self._cur()
        if not tab: return
        url   = tab.url().toString()
        title = tab.title() or url
        hit   = next((b for b in bookmarks if b["url"]==url), None)
        if hit:
            bookmarks.remove(hit)
            self.btn_star.setText("☆")
            self.sb.showMessage("Bookmark removed", 2000)
        else:
            bookmarks.append({"url": url, "title": title})
            self.btn_star.setText("★")
            self.sb.showMessage(f"Bookmarked: {title[:50]}", 2000)
        self.bm_bar.refresh()
        self.bm_bar.setVisible(bool(bookmarks))

    # ── MENU ─────────────────────────────────
    def _menu(self):
        m = QMenu(self)
        m.setStyleSheet(MENU_STYLE)
        m.addAction("New Tab\tCtrl+T",     lambda: self.add_new_tab())
        m.addSeparator()
        m.addAction("Zoom In\tCtrl++",     lambda: self._zoom(+0.1))
        m.addAction("Zoom Out\tCtrl+-",    lambda: self._zoom(-0.1))
        m.addAction("Reset Zoom\tCtrl+0",  lambda: self._zoom(reset=True))
        m.addSeparator()
        m.addAction("View Source",         lambda: self.add_new_tab(QUrl("view-source:"+self._cur().url().toString())) if self._cur() else None)
        m.addSeparator()
        m.addAction("Clear History",       self._clear_history)
        src = self.sender()
        m.exec_(src.mapToGlobal(QPoint(0, src.height())) if src else QCursor.pos())

    def _zoom(self, delta=0, reset=False):
        tab = self._cur()
        if not tab: return
        f = 1.0 if reset else round(tab.zoomFactor() + delta, 1)
        f = max(0.25, min(3.0, f))
        tab.setZoomFactor(f)
        self.sb.showMessage(f"Zoom: {int(f*100)}%", 1500)

    def _clear_history(self):
        history_store.urls.clear()
        history_store.titles.clear()
        self.sb.showMessage("History cleared", 2000)

    # ── ANIMATION ────────────────────────────
    def _fade(self, widget):
        fx = QGraphicsOpacityEffect(widget)
        widget.setGraphicsEffect(fx)
        a = QPropertyAnimation(fx, b"opacity")
        a.setDuration(280)
        a.setStartValue(0.0)
        a.setEndValue(1.0)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.start()
        self._anims.append(a)
        a.finished.connect(lambda: self._anims.remove(a) if a in self._anims else None)


# ─────────────────────────────────────────────
#  STYLES
# ─────────────────────────────────────────────
THEME = """
QMainWindow, QWidget {
    background: #0d0d14;
    color: #e2e8f0;
    font-family: "Segoe UI", "SF Pro Display", "Helvetica Neue", sans-serif;
    font-size: 13px;
}

/* Toolbar */
#Toolbar {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 #17172a, stop:1 #0d0d14);
    border-bottom: 1px solid rgba(255,255,255,0.07);
}

/* Nav buttons */
#NavBtn {
    background: rgba(255,255,255,0.05);
    color: #94a3b8;
    font-size: 15px;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
}
#NavBtn:hover {
    background: rgba(255,255,255,0.11);
    color: #e2e8f0;
    border-color: rgba(255,255,255,0.15);
}
#NavBtn:pressed {
    background: rgba(168,85,247,0.22);
    color: #c084fc;
    border-color: rgba(168,85,247,0.45);
}
#NavBtn:disabled {
    color: #2d3748;
    background: rgba(255,255,255,0.02);
    border-color: rgba(255,255,255,0.03);
}

/* Bookmark star */
#StarBtn {
    background: rgba(255,255,255,0.05);
    color: #94a3b8;
    font-size: 18px;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
}
#StarBtn:hover  { background: rgba(255,255,255,0.11); color: #fbbf24; }
#StarBtn:pressed{ background: rgba(251,191,36,0.2);   color: #fbbf24; }

/* New tab + */
#PlusBtn {
    background: rgba(255,255,255,0.05);
    color: #67e8f9;
    font-size: 20px;
    font-weight: 300;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 8px;
}
#PlusBtn:hover  { background: rgba(103,232,249,0.12); color: #a5f3fc; }
#PlusBtn:pressed{ background: rgba(103,232,249,0.22); }

/* URL bar */
QLineEdit {
    background: rgba(255,255,255,0.06);
    color: #f1f5f9;
    border: 1.5px solid rgba(255,255,255,0.09);
    border-radius: 10px;
    padding: 0 14px;
    font-size: 13px;
    selection-background-color: rgba(168,85,247,0.45);
}
QLineEdit:hover { background: rgba(255,255,255,0.09); border-color: rgba(255,255,255,0.16); }
QLineEdit:focus { background: rgba(255,255,255,0.11); border-color: rgba(168,85,247,0.6); color: #fff; }

/* Tabs */
QTabWidget::pane { border: none; background: #0d0d14; }
QTabBar           { background: transparent; }
QTabBar::tab {
    background: rgba(255,255,255,0.04);
    color: #64748b;
    padding: 8px 16px;
    margin: 5px 2px 0 2px;
    border-radius: 10px 10px 0 0;
    border: 1px solid rgba(255,255,255,0.07);
    border-bottom: none;
    min-width: 110px;
    max-width: 210px;
    font-size: 12px;
}
QTabBar::tab:selected {
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,
        stop:0 rgba(168,85,247,0.22), stop:1 rgba(168,85,247,0.07));
    color: #e2e8f0;
    border-color: rgba(168,85,247,0.35);
}
QTabBar::tab:hover:!selected { background: rgba(255,255,255,0.08); color: #cbd5e0; }
QTabBar::close-button:hover  { background: rgba(239,68,68,0.35); border-radius: 3px; }

/* Status bar */
QStatusBar {
    background: #09090f;
    color: #475569;
    font-size: 11px;
    padding: 0 10px;
    border-top: 1px solid rgba(255,255,255,0.04);
}

/* Scrollbar */
QScrollBar:vertical              { width: 7px; background: transparent; }
QScrollBar::handle:vertical      { background: rgba(255,255,255,0.11); border-radius: 4px; min-height: 24px; }
QScrollBar::handle:vertical:hover{ background: rgba(168,85,247,0.45); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }

/* Autocomplete dropdown */
QAbstractItemView {
    background: #13131f;
    color: #e2e8f0;
    border: 1px solid rgba(168,85,247,0.35);
    border-radius: 8px;
    selection-background-color: rgba(168,85,247,0.28);
    padding: 4px;
    outline: none;
}
"""

BM_BTN_STYLE = """
QPushButton {
    background: rgba(255,255,255,0.05);
    color: #94a3b8;
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 5px;
    padding: 0 9px;
    font-size: 12px;
    height: 22px;
}
QPushButton:hover {
    background: rgba(168,85,247,0.18);
    color: #e2e8f0;
    border-color: rgba(168,85,247,0.38);
}
"""

MENU_STYLE = """
QMenu {
    background: #13131f;
    color: #e2e8f0;
    border: 1px solid rgba(168,85,247,0.32);
    border-radius: 10px;
    padding: 6px 4px;
    font-size: 13px;
}
QMenu::item            { padding: 7px 22px; border-radius: 6px; }
QMenu::item:selected   { background: rgba(168,85,247,0.24); color: #f8fafc; }
QMenu::separator       { height: 1px; background: rgba(255,255,255,0.07); margin: 4px 12px; }
"""


# ─────────────────────────────────────────────
#  ENTRY POINT
# ─────────────────────────────────────────────
def main():
    app = QApplication(sys.argv)
    app.setApplicationName("NovaBrowser")
    app.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    p = QPalette()
    p.setColor(QPalette.Window,          QColor("#0d0d14"))
    p.setColor(QPalette.WindowText,      QColor("#e2e8f0"))
    p.setColor(QPalette.Base,            QColor("#13131f"))
    p.setColor(QPalette.Text,            QColor("#e2e8f0"))
    p.setColor(QPalette.Button,          QColor("#17172a"))
    p.setColor(QPalette.ButtonText,      QColor("#e2e8f0"))
    p.setColor(QPalette.Highlight,       QColor("#a855f7"))
    p.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    app.setPalette(p)

    w = Browser()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()