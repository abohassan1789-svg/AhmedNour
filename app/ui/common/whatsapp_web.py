"""«إرسال واتساب» عبر **واتساب ويب** داخل البرنامج — مجّانًا بلا خدمة مدفوعة (قرار المستخدم 2026-12-08، القسم 6-د).

* نافذة فيها متصفّح Chromium المدمج في PySide6 (``QWebEngineView``) بملفّ تعريف **دائم** على الجهاز
  (``%LOCALAPPDATA%\\AHN_Contracting\\whatsapp_web``): يُمسح رمز QR من الهاتف **مرّة واحدة** ويبقى الدخول محفوظًا.
* الخطوات تلقائيًّا: فتح محادثة الرقم (كود الدولة + الرقم من «إعدادات العقارات») ← إرسال نصّ الملخّص ← إرفاق ملف
  الـPDF (لصقًا، ثمّ عبر زرّ المرفقات احتياطًا) ← إرسال ← انتظار ظهور الملف في المحادثة.
* إن تعذّرت خطوة (تغيّر موقع واتساب مثلًا — طريقة غير رسمية) تبقى النافذة مفتوحة على المحادثة، ويُرشَد المستخدم
  إلى الإرفاق بنفسه: 📎 ← «مستند» **فيُختار ملف الـPDF تلقائيًّا** (``chooseFiles``) ثمّ «إرسال».
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

WA_SEND_URL = "https://web.whatsapp.com/send?phone={number}&text={text}"
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")
ENV_PROFILE = "AHN_WHATSAPP_PROFILE"
TICK_MS = 1000
LOGIN_TIMEOUT_S = 300          # مسح رمز QR
STEP_TIMEOUT_S = 45            # كلّ خطوة بعد الدخول
UPLOAD_TIMEOUT_S = 150         # رفع الملف وظهوره في المحادثة
AUTO_CLOSE_MS = 5000

# ---- محدِّدات واتساب ويب (قد تتغيّر — لذا أكثر من محدِّد لكلّ عنصر) ---------------------------------
# «ظاهر» بالأبعاد لا بـ offsetParent: نافذة معاينة المرفق في واتساب ثابتة الموضع (position:fixed) فيكون
# offsetParent لعناصرها null — وهذا ما كان يُخفي زرّ «إرسال» المعاينة فيُعاد الإرفاق (ملفّان) ولا يُرسَل شيء.
_HELPERS = r"""
const vis = e => { if (!e) return false; const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
const SEND = 'button[aria-label="Send"], button[aria-label="إرسال"], div[role="button"][aria-label="Send"], '
  + 'div[role="button"][aria-label="إرسال"], span[data-icon="send"], span[data-icon="wds-ic-send-filled"], '
  + 'span[data-icon="send-light"]';
const compose = () => document.querySelector('footer div[contenteditable="true"]')
  || document.querySelector('div[contenteditable="true"][data-tab="10"]');
const sendButtons = () => [...document.querySelectorAll(SEND)].filter(vis);
const captions = () => [...document.querySelectorAll('div[contenteditable="true"]')].filter(e => vis(e) && !e.closest('footer'));
"""

_PROBE_JS = "(() => {" + _HELPERS + r"""
  const q = s => document.querySelector(s);
  const c = compose();
  const qr = q('canvas[aria-label]') || q('div[data-ref]') || q('[data-testid="qrcode"]');
  const dialog = q('div[data-animate-modal-popup="true"]') || q('div[role="dialog"]');
  const main = q('#main');
  return JSON.stringify({
    qr: !!qr, compose: !!c, composeText: c ? c.innerText.trim() : '',
    dialog: dialog ? dialog.innerText.slice(0, 300) : '', send: sendButtons().length,
    preview: captions().length > 0,
    mainText: main ? main.innerText.slice(-6000) : '', pending: !!(main && main.querySelector('[data-icon="msg-time"]')),
    title: document.title || ''
  });
})()"""

_CLICK_SEND_JS = "(() => {" + _HELPERS + r"""
  const els = sendButtons();
  if (!els.length) return false;
  const el = els[els.length - 1];
  (el.closest('button, div[role="button"]') || el).click();
  return true;
})()"""

# إرسال المعاينة بـ Enter في خانة التعليق (احتياطًا إن لم يُعثر على زرّ «إرسال»)
_ENTER_JS = "(() => {" + _HELPERS + r"""
  const box = captions()[0];
  if (!box) return false;
  box.focus();
  for (const type of ['keydown', 'keypress', 'keyup'])
    box.dispatchEvent(new KeyboardEvent(type, {key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true}));
  return true;
})()"""

_TYPE_TEXT_JS = "((text) => {" + _HELPERS + r"""
  const c = compose();
  if (!c) return false;
  c.focus();
  document.execCommand('insertText', false, text);
  return c.innerText.trim().length > 0;
})(%s)"""

_PASTE_FILE_JS = "((b64, name) => {" + _HELPERS + r"""
  const c = compose();
  if (!c) return 'no-compose';
  const bytes = Uint8Array.from(atob(b64), ch => ch.charCodeAt(0));
  const dt = new DataTransfer();
  dt.items.add(new File([bytes], name, {type: 'application/pdf'}));
  c.focus();
  c.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
  return 'pasted';
})(%s, %s)"""

_INPUT_FILE_JS = "((b64, name) => {" + _HELPERS + r"""
  const attach = document.querySelector('button[title="Attach"], button[aria-label="Attach"], '
      + 'div[title="Attach"], button[title="إرفاق"], button[aria-label="إرفاق"], span[data-icon="plus"], '
      + 'span[data-icon="plus-rounded"], span[data-icon="attach-menu-plus"], span[data-icon="clip"]');
  if (attach) (attach.closest('button, div[role="button"]') || attach).click();
  return new Promise(resolve => setTimeout(() => {
    const inputs = [...document.querySelectorAll('input[type="file"]')];
    const input = inputs.find(i => (i.accept || '') === '*') || inputs.find(i => !/image|video/.test(i.accept || ''))
                  || inputs[0];
    if (!input) { resolve('no-input'); return; }
    const bytes = Uint8Array.from(atob(b64), ch => ch.charCodeAt(0));
    const dt = new DataTransfer();
    dt.items.add(new File([bytes], name, {type: 'application/pdf'}));
    input.files = dt.files;
    input.dispatchEvent(new Event('change', {bubbles: true}));
    resolve('input');
  }, 900));
})(%s, %s)"""

_INVALID_WORDS = ("invalid", "isn't on whatsapp", "is not on whatsapp", "غير صالح", "غير صحيح", "ليس على واتساب",
                  "ليس مسجّل", "ليس لديه")


def profile_dir() -> Path:
    custom = os.environ.get(ENV_PROFILE)
    base = Path(custom) if custom else Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AHN_Contracting" / "whatsapp_web"
    base.mkdir(parents=True, exist_ok=True)
    return base


def send_url(number: str, text: str) -> str:
    return WA_SEND_URL.format(number="".join(ch for ch in str(number) if ch.isdigit()), text=quote(text, safe=""))


_profile = None


def _wa_profile():
    """ملفّ تعريف دائم واحد (الدخول محفوظ)؛ ويبقى طوال عمر البرنامج."""
    global _profile
    if _profile is None:
        from PySide6.QtWebEngineCore import QWebEngineProfile

        folder = profile_dir()
        _profile = QWebEngineProfile("AHN_WhatsApp")
        _profile.setPersistentStoragePath(str(folder / "storage"))
        _profile.setCachePath(str(folder / "cache"))
        _profile.setPersistentCookiesPolicy(QWebEngineProfile.ForcePersistentCookies)
        _profile.setHttpUserAgent(USER_AGENT)
    return _profile


def _make_page(profile, file_path: Path, parent):  # noqa: ANN001, ANN202
    from PySide6.QtWebEngineCore import QWebEnginePage

    class _WaPage(QWebEnginePage):
        """نافذة اختيار الملف (📎 ← مستند) تختار ملف الـPDF تلقائيًّا."""

        def chooseFiles(self, _mode, _old, _accepted):  # noqa: ANN001, N802 - Qt API
            return [str(file_path)]

        def javaScriptConsoleMessage(self, *_args) -> None:  # noqa: ANN002, N802 - Qt API
            pass

    return _WaPage(profile, parent)


class SendFlow:
    """خطوات الإرسال (بلا Qt — فتُختبر وحدها): كلّ ثانية تُقرأ حالة الصفحة (``probe``) فتُتّخذ الخطوة التالية.

    loading/login ← chat (إرسال النصّ) ← text_sent ← attaching (إرفاق **مرّة واحدة**؛ ومحاولة ثانية بطريقة أخرى فقط إن
    لم تظهر معاينة الملف أصلًا ولم يظهر الملف في المحادثة) ← uploading (ضغط «إرسال» المعاينة حتى تُغلق) ← sent.
    """

    def __init__(self, number: str, text: str, file_path: Path,
                 run_js: Callable[[str, Callable[[Any], None]], None],
                 say: Callable[[str, str], None], finish: Callable[[str, str], None],
                 read_file: Callable[[Path], bytes] | None = None) -> None:
        self.number, self.text, self.file_path = number, text, Path(file_path)
        self.run_js, self.say, self.finish = run_js, say, finish
        self.read_file = read_file or (lambda path: Path(path).read_bytes())
        self.reset()

    def reset(self) -> None:
        self.state = "loading"
        self.elapsed = 0
        self.step_started = 0
        self.attach_tries = 0
        self.preview_seen = False
        self.result: str | None = None          # sent / failed / manual

    @property
    def running(self) -> bool:
        return self.result is None

    def _go(self, state: str) -> None:
        self.state = state
        self.step_started = self.elapsed

    def _waited(self) -> int:
        return self.elapsed - self.step_started

    def _end(self, result: str, why: str) -> None:
        self.result = result
        self.finish(result, why)

    def tick(self) -> None:
        """تُستدعى كلّ ثانية: يُقرأ حال الصفحة ثمّ :meth:`on_probe`."""
        if not self.running:
            return
        self.elapsed += 1
        self.run_js(_PROBE_JS, self.on_probe)

    def on_probe(self, raw: Any) -> None:
        if not self.running:
            return
        try:
            s = json.loads(raw) if isinstance(raw, str) else {}
        except ValueError:
            s = {}
        dialog = (s.get("dialog") or "").lower()
        if dialog and any(w in dialog for w in _INVALID_WORDS):
            self._end("failed", f"الرقم +{self.number} ليس على واتساب أو غير صحيح — راجع «إعدادات العقارات».")
            return
        name_in_chat = self.file_path.name in (s.get("mainText") or "")
        if self.state in ("loading", "login"):
            if s.get("compose"):
                self._go("chat")
                self.say("✉ فُتحت المحادثة — جاري إرسال الرسالة…", "info")
            elif s.get("qr"):
                if self.state != "login":
                    self._go("login")
                self.say("📱 امسح رمز QR بهاتفك: واتساب ← الإعدادات ← «الأجهزة المرتبطة» ← «ربط جهاز» — "
                         "مرّة واحدة فقط على هذا الجهاز، ثمّ يكمل الإرسال وحده.", "wait")
                if self._waited() > LOGIN_TIMEOUT_S:
                    self._end("failed", "انتهى وقت انتظار مسح رمز QR — اضغط «إعادة المحاولة».")
            elif self._waited() > 90:
                self._end("manual", "تأخّر فتح واتساب ويب — تأكّد من الاتصال بالإنترنت.")
            return
        if self.state == "chat":
            if s.get("composeText"):
                self.run_js(_CLICK_SEND_JS, lambda ok: self._go("text_sent") if ok else None)
            elif self._waited() >= 3:
                self.run_js(_TYPE_TEXT_JS % json.dumps(self.text), lambda _ok: None)
            if self._waited() > STEP_TIMEOUT_S:
                self._end("manual", "تعذّر إرسال نصّ الرسالة تلقائيًّا.")
            return
        if self.state == "text_sent":
            if self._waited() >= 2 and not s.get("composeText"):
                self.say("📎 جاري إرفاق ملف الـPDF وإرساله…", "info")
                self.attach()
            elif self._waited() > STEP_TIMEOUT_S:
                self._end("manual", "تعذّر إرسال نصّ الرسالة تلقائيًّا.")
            return
        if self.state == "attaching":
            if name_in_chat and not s.get("preview"):
                self.uploading()                               # أُرسل الملف — لا يُرفق مرّة ثانية أبدًا
            elif s.get("preview") or s.get("send"):
                self.preview_seen = True
                if s.get("send"):
                    self.run_js(_CLICK_SEND_JS, lambda ok: self.uploading() if ok else None)
                elif self._waited() >= 3:
                    self.run_js(_ENTER_JS, lambda _ok: None)
                if self._waited() > STEP_TIMEOUT_S:
                    self._end("manual", "تعذّر الضغط على «إرسال» في معاينة الملف.")
            elif not self.preview_seen and self._waited() > 12:
                if self.attach_tries < 2:
                    self.attach()                              # لم تظهر معاينة أصلًا ← طريقة أخرى
                else:
                    self._end("manual", "تعذّر إرفاق الملف تلقائيًّا.")
            return
        if self.state == "uploading":
            if s.get("preview") and s.get("send") and self._waited() >= 4:
                self.run_js(_CLICK_SEND_JS, lambda _ok: None)  # المعاينة ما زالت مفتوحة
            if name_in_chat and not s.get("pending") and not s.get("preview") and self._waited() >= 2:
                self._end("sent", f"✅ أُرسلت الرسالة وملف الإشعارات (PDF) إلى +{self.number}.")
            elif self._waited() > UPLOAD_TIMEOUT_S:
                self._end("manual", "لم يظهر الملف في المحادثة بعد — تحقّق منها.")

    def attach(self) -> None:
        self.attach_tries += 1
        self._go("attaching")
        data = base64.b64encode(self.read_file(self.file_path)).decode("ascii")
        js = _PASTE_FILE_JS if self.attach_tries == 1 else _INPUT_FILE_JS
        self.run_js(js % (json.dumps(data), json.dumps(self.file_path.name)), lambda _r: None)

    def uploading(self) -> None:
        if self.state != "uploading":
            self._go("uploading")
            self.say("⬆ جاري إرسال ملف الـPDF…", "info")


class WhatsAppSender(QDialog):
    """النافذة: الحالة فوق، وواتساب ويب في الوسط، وأزرار المساعدة تحت."""

    def __init__(self, number: str, text: str, file_path: Path, parent: QWidget | None = None,
                 start: bool = True) -> None:
        super().__init__(parent)
        self.number, self.text, self.file_path = number, text, Path(file_path)
        self.setWindowTitle(f"إرسال واتساب — +{number}")
        self.setLayoutDirection(Qt.RightToLeft)
        self.resize(1100, 760)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 10, 10, 10)
        box.setSpacing(8)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        box.addWidget(self.status)
        from PySide6.QtWebEngineWidgets import QWebEngineView

        self.view = QWebEngineView(self)
        self.page = _make_page(_wa_profile(), self.file_path, self.view)
        self.view.setPage(self.page)
        box.addWidget(self.view, 1)
        bar = QHBoxLayout()
        self.folder_button = QPushButton("📂 فتح مجلّد الملف")
        self.folder_button.clicked.connect(self.open_folder)
        self.retry_button = QPushButton("⟳ إعادة المحاولة")
        self.retry_button.clicked.connect(self.restart)
        close = QPushButton("إغلاق")
        close.clicked.connect(self.close)
        for btn in (self.folder_button, self.retry_button):
            bar.addWidget(btn)
        bar.addStretch(1)
        self.file_label = QLabel(f"الملف: {self.file_path.name}")
        self.file_label.setStyleSheet("color:#4B5563; font-weight:800;")
        bar.addWidget(self.file_label)
        bar.addWidget(close)
        box.addLayout(bar)
        self.flow = SendFlow(number, text, self.file_path,
                             run_js=lambda js, cb: self.page.runJavaScript(js, 0, cb),
                             say=self._say, finish=self._finish)
        self.timer = QTimer(self, interval=TICK_MS)
        self.timer.timeout.connect(self.flow.tick)
        if start:
            self.restart()

    @property
    def result(self) -> str | None:
        return self.flow.result

    @property
    def state(self) -> str:
        return self.flow.state

    def _say(self, text: str, kind: str = "info") -> None:
        colors = {"info": ("#EFF6FF", "#1D4ED8"), "wait": ("#FFF7ED", "#B45309"), "ok": ("#ECFDF3", "#137A38"),
                  "bad": ("#FEF2F2", "#B91C1C")}
        bg, fg = colors[kind]
        self.status.setStyleSheet(f"font-size:15px; font-weight:900; padding:8px 12px; border-radius:8px; "
                                  f"background:{bg}; color:{fg};")
        self.status.setText(text)

    def _finish(self, result: str, why: str) -> None:
        self.timer.stop()
        if result == "sent":
            self._say(why + " — تُغلق النافذة وحدها.", "ok")
            QTimer.singleShot(AUTO_CLOSE_MS, self.close)
        elif result == "manual":
            self._say(f"⚠ {why}\nأكمل بنفسك في المحادثة: اضغط 📎 ← «مستند» (يُختار ملف الـPDF تلقائيًّا) ثمّ «إرسال» "
                      "— أو «إعادة المحاولة».", "bad")
        else:
            self._say(f"✕ {why}", "bad")

    def restart(self) -> None:
        self.flow.reset()
        self._say("⏳ جاري فتح واتساب ويب…")
        self.page.load(QUrl(send_url(self.number, self.text)))
        self.timer.start()

    def open_folder(self) -> None:
        from app.ui.common.report_print import open_file

        open_file(self.file_path.parent)

    def closeEvent(self, event) -> None:  # noqa: ANN001, N802 - Qt API
        self.timer.stop()
        super().closeEvent(event)


_open: list[WhatsAppSender] = []


def send_via_whatsapp_web(number: str, text: str, file_path: Path, parent: QWidget | None = None) -> WhatsAppSender:
    """يفتح نافذة الإرسال (غير مقيِّدة — يبقى البرنامج قابلًا للاستعمال)."""
    dialog = WhatsAppSender(number, text, file_path, parent)
    dialog.setAttribute(Qt.WA_DeleteOnClose, True)
    _open.append(dialog)
    dialog.destroyed.connect(lambda _o=None, d=dialog: _open.remove(d) if d in _open else None)
    dialog.show()
    return dialog


__all__ = ["SendFlow", "WhatsAppSender", "profile_dir", "send_url", "send_via_whatsapp_web"]
