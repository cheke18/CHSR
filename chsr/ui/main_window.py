"""Ventana principal: barra superior, pestañas Mezclador/Matriz, barra de estado, bandeja y overlay."""

from __future__ import annotations

from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl
from PyQt6.QtGui import (
    QAction,
    QActionGroup,
    QCloseEvent,
    QDesktopServices,
    QKeySequence,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QInputDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from chsr import __version__, diagnostics, i18n, recording, storage
from chsr.config import APP_TITLE, CHANNEL_SHORT, Channel
from chsr.i18n import (
    LANGUAGES,
    language,
    preset_from_label,
    preset_label,
    retranslate,
    set_language,
    tr,
)
from chsr.engine.autodetect import physical_outputs
from chsr.engine.devices import DeviceNotFoundError
from chsr.engine.outputs.wasapi_iec61937 import mix_channel_count
from chsr.presets import PresetManager
from chsr.ui.controller import MODE_NAMES, EngineController
from chsr.ui import autostart
from chsr.ui.help_dialog import HelpDialog
from chsr.ui.icon import make_icon
from chsr.ui.hotkeys import (
    TARGETS,
    GlobalHotkeys,
    bindings_from_json,
    bindings_to_hotkeys,
    bindings_to_json,
    combo_label,
)
from chsr.ui.overlay import DEFAULT_ANCHOR, Overlay, active_channels
from chsr.ui.theme import STATUS_COLORS
from chsr.ui.widgets import HotkeyPanel, MixerPanel, RoutingGrid, TopBar
from chsr.ui.widgets.channel_strip import UI_MAX_DB, UI_MIN_DB

METER_INTERVAL_MS = 33      # ~30 fps
HEALTH_INTERVAL_MS = 500
HOTKEY_STEP_DB = 1.0
VIRTUAL_PLAYBACK_DEVICE = "CABLE Input"  # su formato en Windows define los canales de origen


class MainWindow(QMainWindow):
    def __init__(self, controller: EngineController, presets: PresetManager | None = None,
                 settings: QSettings | None = None) -> None:
        super().__init__()
        self.ctrl = controller
        self.presets = presets or PresetManager()
        self.settings = settings or storage.open_settings()
        # el idioma se fija antes de crear los widgets
        set_language(str(self.settings.value("language", "") or i18n.system_language()))
        self._status: tuple[str, str] = ("stopped", tr("Detenido"))
        self._device_state = "stopped"
        self.current_preset: str | None = None
        self._quitting = False
        self._tray_hint_shown = False

        self.setWindowTitle(f"{APP_TITLE} v{__version__}")
        self.setWindowIcon(make_icon())
        self.resize(1180, 720)

        # --- widgets --------------------------------------------------------------
        self.top = TopBar()
        self.mixer_panel = MixerPanel(self.ctrl.mixer)
        self.grid = RoutingGrid(self.ctrl.matrix)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.mixer_panel, "")
        self.tabs.addTab(self.grid, "")
        self.hotkeys: GlobalHotkeys | None = None
        self.hotkey_panel = HotkeyPanel(bindings_from_json(self.settings.value("hotkeys", "", type=str)))
        self.tabs.addTab(self.hotkey_panel, "")
        self.help_dialog = HelpDialog(self)

        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(12, 12, 12, 8)
        lay.setSpacing(10)
        lay.addWidget(self.top)
        lay.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.hotkey_label = QLabel("", objectName="Dim")
        self.statusBar().addPermanentWidget(self.hotkey_label)
        self.overlay = Overlay()
        self.source_channels = 6
        self.overlay.set_placement(
            (self.settings.value("overlay_x", DEFAULT_ANCHOR[0], type=float),
             self.settings.value("overlay_y", DEFAULT_ANCHOR[1], type=float)),
            self.settings.value("overlay_scale", 1.0, type=float),
            self.settings.value("overlay_screen", "", type=str))
        self.overlay.geometryChanged.connect(self._save_overlay_geometry)
        self.overlay.gainRequested.connect(self.set_channel_gain)
        self.overlay.muteRequested.connect(self.toggle_channel_mute)
        self.overlay.masterRequested.connect(self.nudge_master)

        # --- señales --------------------------------------------------------------
        self.hotkey_panel.bindingsChanged.connect(self._on_bindings_changed)
        self.hotkey_panel.captureStarted.connect(self._pause_hotkeys)
        self.hotkey_panel.captureEnded.connect(self._register_hotkeys)
        self.top.modeChanged.connect(self._on_mode)
        self.top.deviceSelected.connect(self._on_device)
        self.top.startStopClicked.connect(self.ctrl.toggle)
        self.top.presetSelected.connect(self.apply_preset)
        self.top.savePresetClicked.connect(self.save_preset)
        self.top.helpClicked.connect(self.show_help)
        self.top.languageClicked.connect(
            lambda: self.change_language("en" if language() == "es" else "es"))
        QShortcut(QKeySequence("F1"), self, self.show_help)
        self.mixer_panel.stateChanged.connect(self.ctrl.apply_dsp)
        self.mixer_panel.stateChanged.connect(self._sync_overlay)
        self.grid.matrixChanged.connect(self._sync_overlay)
        self.grid.matrixChanged.connect(self.ctrl.apply_dsp)
        self.ctrl.statusChanged.connect(self._on_status)

        self._build_tray()
        self.retranslate()
        self.statusBar().showMessage(tr("Listo"))

        self.meter_timer = QTimer(self, interval=METER_INTERVAL_MS, timeout=self._update_meters)
        self.health_timer = QTimer(self, interval=HEALTH_INTERVAL_MS, timeout=self._update_health)
        self.meter_timer.start()
        self.health_timer.start()

        # --- estado inicial -----------------------------------------------------------
        mode = str(self.settings.value("mode", "hdmi"))
        self.ctrl.mode = mode if mode in MODE_NAMES else "hdmi"
        self.top.set_mode(self.ctrl.mode)
        for key in MODE_NAMES:  # lo indicado por línea de comandos tiene prioridad
            saved = str(self.settings.value(f"device_{key}", ""))
            if saved and not self.ctrl.device_for(key):
                self.ctrl.set_device(key, saved)
        self.refresh_devices()
        self.refresh_presets()
        names = list(self.presets.list())
        last = str(self.settings.value("preset", "Cine 5.1"))
        if names:
            self.apply_preset(last if last in names else names[0])

    # --- perfiles ---------------------------------------------------------------
    def refresh_presets(self) -> None:
        names = list(self.presets.list())
        self.top.set_presets(names, self.current_preset)
        self._rebuild_tray_presets(names)

    def apply_preset(self, name: str) -> None:
        try:
            preset = self.presets.get(name)
        except KeyError:
            self._alert(QMessageBox.Icon.Warning, tr("Perfil"), tr("No existe el perfil «{name}»", name=name))
            return
        self.ctrl.load_preset(preset)
        self.mixer_panel.load(self.ctrl.mixer)
        self.grid.load(self.ctrl.matrix)
        name = preset.name  # nombre real (la búsqueda admite abreviaturas)
        self.current_preset = name
        self.settings.setValue("preset", name)
        self.top.set_presets(list(self.presets.list()), name)
        self._sync_overlay()
        for act in self.tray_preset_group.actions():
            act.setChecked(act.data() == name)
        self.statusBar().showMessage(tr("Perfil cargado: {name}", name=preset_label(name)), 3000)

    def _alert(self, icon: QMessageBox.Icon, title: str, text: str, question: bool = False) -> bool:
        """Cuadro de mensaje con botones en el idioma elegido."""
        box = QMessageBox(icon, title, text, QMessageBox.StandardButton.NoButton, self)
        yes = box.addButton(tr("Sí") if question else tr("Aceptar"), QMessageBox.ButtonRole.AcceptRole)
        if question:
            box.addButton(tr("No"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def _ask_name(self, default: str) -> tuple[str, bool]:
        dialog = QInputDialog(self)
        dialog.setWindowTitle(tr("Guardar perfil"))
        dialog.setLabelText(tr("Nombre del perfil:"))
        dialog.setTextValue(default)
        dialog.setOkButtonText(tr("Aceptar"))
        dialog.setCancelButtonText(tr("Cancelar"))
        ok = bool(dialog.exec())
        return dialog.textValue(), ok

    def save_preset(self) -> None:
        shown, ok = self._ask_name(preset_label(self.current_preset or ""))
        shown = shown.strip()
        if not ok or not shown:
            return
        name = preset_from_label(shown)
        if name in self.presets.list():
            if not self._alert(QMessageBox.Icon.Question, tr("Guardar perfil"),
                               tr("Ya existe «{name}». ¿Sobrescribirlo?", name=shown), question=True):
                return
        try:
            path = self.presets.save(self.ctrl.snapshot_preset(name))
        except (OSError, ValueError) as exc:
            self._alert(QMessageBox.Icon.Critical, tr("Guardar perfil"),
                        tr("No se pudo guardar: {error}", error=str(exc)))
            return
        self.current_preset = name
        self.settings.setValue("preset", name)
        self.refresh_presets()
        self.statusBar().showMessage(tr("Perfil guardado en {path}", path=str(path)), 5000)

    # --- idioma y ayuda ---------------------------------------------------------
    def change_language(self, code: str) -> None:
        set_language(code)
        self.settings.setValue("language", language())
        self.statusBar().clearMessage()
        self.retranslate()

    def retranslate(self) -> None:
        """Aplica el idioma actual a toda la interfaz sin reiniciar nada."""
        for index, text in enumerate((tr("🎚  Mezclador"), tr("🔀  Matriz de enrutamiento 6×6"),
                                      tr("⌨  Atajos"))):
            self.tabs.setTabText(index, text)
        self.top.retranslate()
        self.mixer_panel.retranslate()
        self.grid.retranslate()
        self.hotkey_panel.retranslate()
        self.overlay.retranslate()
        self._retranslate_tray()
        self._register_hotkeys()  # las etiquetas de las teclas dependen del idioma
        self._on_status(self._status[0], retranslate(self._status[1]), notify=False)
        if self.ctrl.is_running:
            self._update_health()

    def show_help(self) -> None:
        self.help_dialog.refresh(self.hotkey_panel.bindings)
        self.help_dialog.show()
        self.help_dialog.raise_()
        self.help_dialog.activateWindow()

    # --- motor ------------------------------------------------------------------
    def refresh_devices(self) -> None:
        try:
            names = [d.name for d in physical_outputs()]
        except DeviceNotFoundError:
            names = []
        current = self.ctrl.device_for(self.ctrl.mode)
        resolved = getattr(self.ctrl.output, "device_name", "") if not current else ""
        self.top.set_devices(names, current, resolved)

    def _on_device(self, name: str) -> None:
        self.settings.setValue(f"device_{self.ctrl.mode}", name)
        self.ctrl.set_device(self.ctrl.mode, name)

    def _on_mode(self, mode: str) -> None:
        self.settings.setValue("mode", mode)
        self.ctrl.set_mode(mode)
        self.refresh_devices()
        if not self.ctrl.is_running:
            self.statusBar().showMessage(tr("Salida seleccionada: {mode}", mode=tr(MODE_NAMES[mode])), 3000)

    def _on_status(self, state: str, text: str, notify: bool = True) -> None:
        self._status = (state, text)
        self.top.set_status(state, text)
        self.top.set_mode(self.ctrl.mode)  # por si un cambio falló y se revirtió
        if state != "warning" and state != self._device_state:
            self._device_state = state
            self.refresh_devices()
        running = state in ("running", "warning")
        self.tray_toggle.setText(tr("Detener audio") if running else tr("Iniciar audio"))
        self.tray.setIcon(make_icon(STATUS_COLORS["running"] if running
                                    else STATUS_COLORS["error"] if state == "error"
                                    else None))
        self.tray.setToolTip(f"{APP_TITLE} · {text}")
        if notify and state == "error" and not self.isVisible():
            self.tray.showMessage(APP_TITLE, text, QSystemTrayIcon.MessageIcon.Warning, 5000)
        if state in ("stopped", "error") and not running:
            self.mixer_panel.reset_levels()

    def _update_meters(self) -> None:
        if not (self.isVisible() or self.overlay.isVisible()):
            return
        if self.ctrl.is_running and self.isVisible():
            self.mixer_panel.update_levels(self.ctrl.processor.output_meter.snapshot())
        if self.overlay.isVisible():
            self._sync_overlay()

    # --- overlay y atajos -------------------------------------------------------------
    def _sync_overlay(self) -> None:
        levels = self.ctrl.processor.output_meter.snapshot() if self.ctrl.is_running else None
        self.overlay.set_data(self.ctrl.mixer, levels,
                              active_channels(self.ctrl.matrix, self.source_channels))

    def refresh_source_channels(self) -> None:
        self.source_channels = mix_channel_count(VIRTUAL_PLAYBACK_DEVICE) or 6

    def _save_overlay_geometry(self) -> None:
        self.settings.setValue("overlay_x", self.overlay.anchor[0])
        self.settings.setValue("overlay_y", self.overlay.anchor[1])
        self.settings.setValue("overlay_scale", self.overlay.scale)
        self.settings.setValue("overlay_screen", self.overlay.screen_name)

    def set_overlay_interactive(self, interactive: bool) -> None:
        self.refresh_source_channels()
        self._sync_overlay()
        if not interactive:
            self.overlay.remember_position()
        self.overlay.set_interactive(interactive)
        self.tray_edit.setChecked(interactive)

    # --- cambios de volumen desde atajos u overlay ------------------------------------
    @staticmethod
    def _clamp_db(db: float) -> float:
        return min(max(db, UI_MIN_DB), UI_MAX_DB)

    def _mixer_changed(self) -> None:
        self.mixer_panel.load(self.ctrl.mixer)
        self.ctrl.apply_dsp()
        self._sync_overlay()

    def set_channel_gain(self, channel: Channel, db: float) -> None:
        self.ctrl.mixer.set_gain(channel, self._clamp_db(db))
        self._mixer_changed()

    def toggle_channel_mute(self, channel: Channel) -> None:
        self.ctrl.mixer[channel].mute = not self.ctrl.mixer[channel].mute
        self._mixer_changed()

    def toggle_master_mute(self) -> None:
        self.ctrl.mixer.master_mute = not self.ctrl.mixer.master_mute
        self._mixer_changed()

    def nudge_master(self, delta_db: float) -> None:
        self.ctrl.mixer.set_master(self._clamp_db(self.ctrl.mixer.master_db + delta_db))
        self._mixer_changed()

    def set_overlay_pinned(self, pinned: bool) -> None:
        self.refresh_source_channels()
        self._sync_overlay()
        self.overlay.set_pinned(pinned)
        self.tray_overlay.setChecked(pinned)
        self.settings.setValue("overlay", pinned)

    def mark_crackle(self) -> None:
        """Anota en el registro que el usuario acaba de oír un chasquido y guarda
        los últimos segundos de audio."""
        data: dict = {"audio_activo": self.ctrl.is_running}
        if self.ctrl.is_running:
            stats = self.ctrl.output.stats
            data.update(descartes=stats.dropped_frames, cortes=stats.underruns,
                        ajuste_reloj=stats.drift_samples,
                        dsp_max_ms=self.ctrl.processor.stats.max_process_ms)
            engine = self.ctrl.engine
            data["peor_hdmi_ms"], data["tardios_hdmi"] = engine.output.gaps.report()
            data["peor_captura_ms"], data["tardios_captura"] = engine.input_gaps.report()
        diagnostics.log("CHASQUIDO_OIDO", **data)
        if self.ctrl.is_running and diagnostics.active():
            recording.save_async(diagnostics.path().parent / recording.FOLDER,
                                 self.ctrl.engine.input_history, self.ctrl.output.history)
        self.overlay.flash(tr("Chasquido anotado"))

    def open_diagnostics(self) -> None:
        diagnostics.flush()
        log = diagnostics.path()
        log.parent.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log if log.exists() else log.parent)))

    def on_hotkey(self, action: str) -> None:
        if action == "mark":
            self.mark_crackle()
            return
        if action == "overlay":
            self.set_overlay_pinned(not self.overlay.pinned)
            return
        if action == "edit":
            self.set_overlay_interactive(not self.overlay.interactive)
            return
        mute = action.endswith("_mute")
        target = action[:-5] if mute else action[:-1]
        channel = TARGETS[target]
        step = HOTKEY_STEP_DB if action.endswith("+") else -HOTKEY_STEP_DB
        mixer = self.ctrl.mixer
        name = "Master" if channel is None else CHANNEL_SHORT[channel]
        self.refresh_source_channels()
        if mute:
            if channel is None:
                self.toggle_master_mute()
                muted = mixer.master_mute
            else:
                self.toggle_channel_mute(channel)
                muted = mixer[channel].mute
            message = tr("{name}: silenciado", name=name) if muted else tr("{name}: con sonido", name=name)
        else:
            if channel is None:
                self.nudge_master(step)
                db, muted = mixer.master_db, mixer.master_mute
            else:
                self.set_channel_gain(channel, mixer[channel].gain_db + step)
                db, muted = mixer[channel].gain_db, not mixer.is_audible(channel)
            message = (tr("{name} {db} dB (silenciado)", name=name, db=f"{db:+.1f}") if muted
                       else f"{name} {db:+.1f} dB")
        self.overlay.flash(message, channel)

    def attach_hotkeys(self, hotkeys: GlobalHotkeys) -> None:
        self.hotkeys = hotkeys
        hotkeys.triggered.connect(self.on_hotkey)
        self._register_hotkeys()

    def _pause_hotkeys(self) -> None:
        if self.hotkeys is not None:
            self.hotkeys.stop()

    def _register_hotkeys(self) -> None:
        if self.hotkeys is not None:
            self.hotkeys.set_hotkeys(bindings_to_hotkeys(self.hotkey_panel.bindings))
        self._update_hotkey_texts()

    def _on_bindings_changed(self) -> None:
        self.settings.setValue("hotkeys", bindings_to_json(self.hotkey_panel.bindings))
        if self.help_dialog.isVisible():
            self.help_dialog.refresh(self.hotkey_panel.bindings)
        # Si se está capturando, se registran al terminar la captura.
        if not any(b.capturing for b in self.hotkey_panel.buttons.values()):
            self._register_hotkeys()
        else:
            self._update_hotkey_texts()

    def _update_hotkey_texts(self) -> None:
        """Barra de estado, menú de la bandeja y avisos según los atajos actuales."""
        def first(action: str) -> str:
            combo = next((c for c in self.hotkey_panel.bindings[action] if c), None)
            return combo_label(combo) if combo else ""

        for act, text, action in ((self.tray_mark, tr("Anotar chasquido"), "mark"),
                                  (self.tray_overlay, tr("Fijar overlay"), "overlay"),
                                  (self.tray_edit, tr("Editar overlay"), "edit")):
            act.setText(f"{text} ({first(action)})" if first(action) else text)

        failed = self.hotkeys.failed if self.hotkeys else []
        skipped = self.hotkeys.skipped if self.hotkeys else []
        self.hotkey_panel.show_problems(failed, skipped)
        shown = []
        if first("overlay"):
            shown.append(tr("Overlay: {keys}", keys=first("overlay")))
        if first("edit"):
            shown.append(tr("Editar: {keys}", keys=first("edit")))
        warning = f"  {tr('⚠ revisa Atajos')}" if failed or skipped else ""
        self.hotkey_label.setText(" · ".join(shown) + warning)

    def _update_health(self) -> None:
        self.ctrl.poll_health()
        if self.overlay.isVisible():
            self.refresh_source_channels()
        if self.ctrl.is_running:
            ps = self.ctrl.processor.stats
            out = self.ctrl.output
            self.statusBar().showMessage(tr(
                "DSP {last} ms (máx {max}) · cortes {underruns} · descartes {drops} · "
                "ajuste de reloj {drift} · muestras saturadas {clipped}",
                last=f"{ps.last_process_ms:.2f}", max=f"{ps.max_process_ms:.2f}",
                underruns=out.stats.underruns, drops=out.stats.dropped_frames,
                drift=f"{out.stats.drift_samples:+d}", clipped=ps.clipped_samples))

    # --- bandeja del sistema ------------------------------------------------------
    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(make_icon(), self)
        menu = QMenu()
        self.tray_show = menu.addAction("")
        self.tray_show.triggered.connect(self.show_normal)
        self.tray_toggle = menu.addAction("")
        self.tray_toggle.triggered.connect(self.ctrl.toggle)
        self.tray_overlay = menu.addAction("")
        self.tray_overlay.setCheckable(True)
        self.tray_overlay.triggered.connect(self.set_overlay_pinned)
        self.tray_edit = menu.addAction("")
        self.tray_edit.setCheckable(True)
        self.tray_edit.triggered.connect(self.set_overlay_interactive)
        menu.addSeparator()
        self.tray_presets_menu = menu.addMenu("")
        self.tray_preset_group = QActionGroup(self)
        self.tray_preset_group.setExclusive(True)
        self.tray_mode_menu = menu.addMenu("")
        self.tray_mode_group = QActionGroup(self)
        for key in MODE_NAMES:
            act = QAction(self)
            act.setCheckable(True)
            act.setData(key)
            act.triggered.connect(lambda _=False, k=key: (self.top.set_mode(k), self._on_mode(k)))
            self.tray_mode_group.addAction(act)
            self.tray_mode_menu.addAction(act)
        self.tray_mode_menu.aboutToShow.connect(self._sync_tray_mode)
        self.tray_language_menu = menu.addMenu("")
        self.tray_language_group = QActionGroup(self)
        for code, label in LANGUAGES.items():
            act = QAction(label, self)
            act.setCheckable(True)
            act.setData(code)
            act.triggered.connect(lambda _=False, c=code: self.change_language(c))
            self.tray_language_group.addAction(act)
            self.tray_language_menu.addAction(act)
        self.tray_autostart = menu.addAction("")
        self.tray_autostart.setCheckable(True)
        self.tray_autostart.setChecked(autostart.is_enabled())
        self.tray_autostart.triggered.connect(self.set_autostart)
        menu.aboutToShow.connect(lambda: self.tray_autostart.setChecked(autostart.is_enabled()))
        self.tray_mark = menu.addAction("")
        self.tray_mark.triggered.connect(self.mark_crackle)
        self.tray_log = menu.addAction("")
        self.tray_log.triggered.connect(self.open_diagnostics)
        self.tray_help = menu.addAction("")
        self.tray_help.triggered.connect(self.show_help)
        menu.addSeparator()
        self.tray_quit = menu.addAction("")
        self.tray_quit.triggered.connect(self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _retranslate_tray(self) -> None:
        self.tray_show.setText(tr("Mostrar ventana"))
        self.tray_presets_menu.setTitle(tr("Perfil"))
        self.tray_mode_menu.setTitle(tr("Salida"))
        self.tray_language_menu.setTitle(tr("Idioma / Language"))
        self.tray_help.setText(tr("Ayuda / Atajos de teclado"))
        self.tray_log.setText(tr("Abrir registro de diagnóstico"))
        self.tray_autostart.setText(tr("Iniciar con Windows"))
        self.tray_quit.setText(tr("Salir"))
        for act in self.tray_mode_group.actions():
            act.setText(tr(MODE_NAMES[act.data()]))
        for act in self.tray_preset_group.actions():
            act.setText(preset_label(act.data()))
        for act in self.tray_language_group.actions():
            act.setChecked(act.data() == language())
        if self.help_dialog.isVisible():
            self.help_dialog.refresh(self.hotkey_panel.bindings)

    def set_autostart(self, enabled: bool) -> None:
        try:
            autostart.set_enabled(enabled)
        except OSError as exc:
            self._alert(QMessageBox.Icon.Warning, APP_TITLE,
                        tr("No se pudo cambiar el inicio con Windows: {error}", error=str(exc)))
        self.tray_autostart.setChecked(autostart.is_enabled())

    def _rebuild_tray_presets(self, names: list[str]) -> None:
        for act in self.tray_preset_group.actions():
            self.tray_preset_group.removeAction(act)
        self.tray_presets_menu.clear()
        for name in names:
            act = QAction(preset_label(name), self)
            act.setCheckable(True)
            act.setData(name)
            act.setChecked(name == self.current_preset)
            act.triggered.connect(lambda _=False, n=name: self.apply_preset(n))
            self.tray_preset_group.addAction(act)
            self.tray_presets_menu.addAction(act)

    def _sync_tray_mode(self) -> None:
        for act in self.tray_mode_group.actions():
            act.setChecked(act.data() == self.ctrl.mode)

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.show_normal()

    def show_normal(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._quitting or not QSystemTrayIcon.isSystemTrayAvailable():
            self._shutdown()
            event.accept()
            return
        event.ignore()
        self.hide()
        if not self._tray_hint_shown:
            self._tray_hint_shown = True
            self.tray.showMessage(tr("{app} sigue activo", app=APP_TITLE),
                                  tr("El audio continúa en segundo plano. Clic derecho en el icono "
                                     "para cambiar de perfil o salir."),
                                  QSystemTrayIcon.MessageIcon.Information, 4000)

    def _shutdown(self) -> None:
        self.meter_timer.stop()
        self.health_timer.stop()
        self.ctrl.stop(wait=True)
        self.overlay.close()
        self.tray.hide()

    def quit_app(self) -> None:
        from PyQt6.QtWidgets import QApplication

        self._quitting = True
        self._shutdown()
        QApplication.quit()
