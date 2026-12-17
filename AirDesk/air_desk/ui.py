"""CustomTkinter-інтерфейс AirDesk."""

from __future__ import annotations

import queue
import time
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
from PIL import Image

from .config import AppPaths, Settings
from .database import SessionRepository
from .domain import (
    FramePacket,
    GESTURE_HINTS,
    GESTURE_LABELS,
    Gesture,
    Mode,
)
from .worker import VisionWorker, WorkerNotice
from .voice import VoiceController


BACKGROUND = "#151521"
PANEL = "#202031"
STAGE = "#191925"
TEXT = "#E9EAF2"
MUTED = "#9B9DAF"
ACCENT = "#8A7CFF"
AMBER = "#F3B85B"
CORAL = "#F1777D"
BORDER = "#34344A"
DARK_TEXT = "#151521"


class AirDeskApp(ctk.CTk):
    def __init__(
        self,
        demo_path: Path | None = None,
        camera_index: int | None = None,
    ):
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("dark-blue")

        self.title("AirDesk — керування жестами")
        self.geometry("1320x860")
        self.minsize(1120, 760)
        self.configure(fg_color=BACKGROUND)

        self.paths = AppPaths.default()
        self.paths.ensure()
        self.settings = Settings.load(self.paths.settings_file)
        if camera_index is not None:
            self.settings.camera_index = camera_index
        self.repository = SessionRepository(self.paths.database)
        self.worker: VisionWorker | None = None
        self.voice: VoiceController | None = None
        self._voice_notices: queue.Queue[tuple[str, str]] = queue.Queue()
        self.video_path = demo_path
        self._image_reference = None
        self._closing = False
        self._close_deadline = 0.0
        self._session_actions = 0
        self._last_gesture: Gesture | None = None

        self._configure_grid()
        self._build_header()
        self._build_video_panel()
        self._build_sidebar()
        self._build_journal()
        self._build_footer()

        self.bind("<Escape>", self._emergency_pause)
        self.bind("<F8>", lambda _event: self._stop_session())
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(30, self._poll_worker)
        self._refresh_stats()
        self._write_journal("AirDesk готовий. Запусти камеру або обери записане відео.")
        if demo_path:
            self.source_menu.set("Відеофайл")
            self.file_label.configure(text=demo_path.name)

    def _configure_grid(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(1, weight=1)

    @staticmethod
    def _font(size: int, weight: str = "normal") -> ctk.CTkFont:
        return ctk.CTkFont(family="Segoe UI", size=size, weight=weight)

    def _label(
        self,
        parent,
        text: str,
        size: int = 14,
        color: str = TEXT,
        weight: str = "normal",
        wraplength: int = 0,
    ) -> ctk.CTkLabel:
        return ctk.CTkLabel(
            parent,
            text=text,
            font=self._font(size, weight),
            text_color=color,
            wraplength=wraplength,
            justify="left",
        )

    def _build_header(self) -> None:
        header = ctk.CTkFrame(self, fg_color="transparent", height=68)
        header.grid(row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(18, 8))
        header.grid_columnconfigure(1, weight=1)

        mark = ctk.CTkFrame(header, width=48, height=48, fg_color=ACCENT, corner_radius=11)
        mark.grid(row=0, column=0, rowspan=2, padx=(0, 13))
        mark.grid_propagate(False)
        self._label(mark, "A", 25, DARK_TEXT, "bold").place(relx=0.5, rely=0.5, anchor="center")

        self._label(header, "AirDesk", 25, TEXT, "bold").grid(row=0, column=1, sticky="w")
        self._label(header, "Рухаєш рукою — керуєш комп’ютером", 13, MUTED).grid(
            row=1, column=1, sticky="w"
        )
        self.header_status = self._label(header, "●  Система готова", 13, ACCENT, "bold")
        self.header_status.grid(row=0, column=2, rowspan=2, sticky="e")

    def _build_video_panel(self) -> None:
        panel = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12)
        panel.grid(row=1, column=0, sticky="nsew", padx=(24, 10), pady=8)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        toolbar = ctk.CTkFrame(panel, fg_color="transparent", height=42)
        toolbar.grid(row=0, column=0, sticky="ew", padx=16, pady=(8, 0))
        toolbar.grid_columnconfigure(0, weight=1)
        self.source_stage_label = self._label(toolbar, "Сцена · камера", 13, MUTED)
        self.source_stage_label.grid(row=0, column=0, sticky="w")
        self.fps_label = self._label(toolbar, "0.0 FPS", 13, MUTED)
        self.fps_label.grid(row=0, column=1, sticky="e")

        self.video_stage = ctk.CTkFrame(panel, fg_color=STAGE, corner_radius=9)
        self.video_stage.grid(row=1, column=0, sticky="nsew", padx=12, pady=12)
        self.video_stage.grid_propagate(False)
        self.video_label = self._label(
            self.video_stage,
            "Камера вимкнена\n\nНатисни «Запустити» і покажи руку в кадрі",
            17,
            MUTED,
        )
        self.video_label.place(relx=0.5, rely=0.5, anchor="center")

    def _build_sidebar(self) -> None:
        sidebar = ctk.CTkScrollableFrame(
            self,
            width=306,
            fg_color=PANEL,
            corner_radius=12,
            scrollbar_button_color=BORDER,
            scrollbar_button_hover_color=ACCENT,
        )
        sidebar.grid(row=1, column=1, rowspan=2, sticky="nsew", padx=(10, 24), pady=8)

        self._label(sidebar, "Поточний жест", 13, MUTED).pack(anchor="w", padx=18, pady=(18, 2))
        self.gesture_label = self._label(sidebar, "Руку не знайдено", 25, TEXT, "bold", 270)
        self.gesture_label.pack(anchor="w", padx=18)
        self.hint_label = self._label(
            sidebar, GESTURE_HINTS[Gesture.NONE], 13, MUTED, wraplength=270
        )
        self.hint_label.pack(anchor="w", padx=18, pady=(4, 16))

        self.start_button = ctk.CTkButton(
            sidebar,
            text="Запустити",
            command=self._toggle_session,
            height=44,
            corner_radius=8,
            fg_color=ACCENT,
            hover_color="#7568E8",
            text_color=DARK_TEXT,
            font=self._font(15, "bold"),
        )
        self.start_button.pack(fill="x", padx=18, pady=(0, 8))

        self.actions_button = ctk.CTkButton(
            sidebar,
            text="Керування ПК вимкнено",
            command=self._toggle_actions,
            height=40,
            corner_radius=8,
            fg_color="transparent",
            hover_color=BORDER,
            border_width=1,
            border_color=BORDER,
            text_color=MUTED,
            font=self._font(13, "bold"),
            state="disabled",
        )
        self.actions_button.pack(fill="x", padx=18, pady=(0, 16))

        self.voice_button = ctk.CTkButton(
            sidebar,
            text="Увімкнути мікрофон",
            command=self._toggle_voice,
            height=38,
            corner_radius=8,
            fg_color=STAGE,
            hover_color=BORDER,
            border_width=1,
            border_color=BORDER,
            text_color=TEXT,
            font=self._font(13, "bold"),
        )
        self.voice_button.pack(fill="x", padx=18, pady=(0, 16))
        self._label(
            sidebar,
            "Команди: «пауза», «продовжити», «режим керування», "
            "«режим полотно», «очистити полотно».",
            11,
            MUTED,
            wraplength=270,
        ).pack(anchor="w", padx=18, pady=(0, 12))

        self._label(sidebar, "Джерело відео", 13, MUTED).pack(anchor="w", padx=18)
        self.source_menu = ctk.CTkOptionMenu(
            sidebar,
            values=["Камера", "Відеофайл"],
            command=self._change_source,
            fg_color=STAGE,
            button_color=BORDER,
            button_hover_color=ACCENT,
            dropdown_fg_color=PANEL,
            dropdown_hover_color=BORDER,
            text_color=TEXT,
            font=self._font(13),
            height=36,
        )
        self.source_menu.pack(fill="x", padx=18, pady=(4, 4))
        self.file_label = self._label(sidebar, "Відео не обрано", 12, MUTED, wraplength=270)
        self.file_label.pack(anchor="w", padx=18, pady=(0, 15))

        self._label(sidebar, "Режим роботи", 13, MUTED).pack(anchor="w", padx=18)
        self.mode_menu = ctk.CTkSegmentedButton(
            sidebar,
            values=["Керування ПК", "Air Canvas"],
            command=self._change_mode,
            fg_color=STAGE,
            selected_color=ACCENT,
            selected_hover_color="#7568E8",
            unselected_color=STAGE,
            unselected_hover_color=BORDER,
            text_color=TEXT,
            font=self._font(12, "bold"),
            height=36,
        )
        self.mode_menu.set("Керування ПК")
        self.mode_menu.pack(fill="x", padx=18, pady=(4, 15))

        reaction_header = ctk.CTkFrame(sidebar, fg_color="transparent")
        reaction_header.pack(fill="x", padx=18)
        self._label(reaction_header, "Реакція курсора", 13, MUTED).pack(side="left")
        self.smoothing_value = self._label(
            reaction_header, f"{round(self.settings.smoothing * 100)}%", 13, ACCENT, "bold"
        )
        self.smoothing_value.pack(side="right")
        self.smoothing_slider = ctk.CTkSlider(
            sidebar,
            from_=0.10,
            to=0.90,
            command=self._change_smoothing,
            fg_color=STAGE,
            progress_color=ACCENT,
            button_color=AMBER,
            button_hover_color=ACCENT,
        )
        self.smoothing_slider.set(self.settings.smoothing)
        self.smoothing_slider.pack(fill="x", padx=18, pady=(4, 14))

        canvas_tools = ctk.CTkFrame(sidebar, fg_color="transparent")
        canvas_tools.pack(fill="x", padx=18, pady=(0, 15))
        canvas_tools.grid_columnconfigure((0, 1), weight=1)
        clear_button = ctk.CTkButton(
            canvas_tools,
            text="Очистити",
            command=self._clear_canvas,
            fg_color=STAGE,
            hover_color=BORDER,
            text_color=TEXT,
            height=34,
            font=self._font(12),
        )
        clear_button.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        save_button = ctk.CTkButton(
            canvas_tools,
            text="Зберегти PNG",
            command=self._save_canvas,
            fg_color=STAGE,
            hover_color=BORDER,
            text_color=TEXT,
            height=34,
            font=self._font(12),
        )
        save_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        divider = ctk.CTkFrame(sidebar, height=1, fg_color=BORDER)
        divider.pack(fill="x", padx=18, pady=(0, 14))
        self._label(sidebar, "Шпаргалка з жестів", 14, TEXT, "bold").pack(anchor="w", padx=18)
        guide = (
            "Вказівний палець — курсор або малювання\n"
            "Щипок — затиснути й тягнути\n"
            "Два пальці — прокручування\n"
            "Кулак — скриншот\n"
            "Середній + великий — правий клік\n"
            "Безіменний + великий — скриншот\n"
            "Мізинець + великий — перемикання керування\n"
            "Відкрита долоня — нейтральний жест"
        )
        self._label(sidebar, guide, 12, MUTED, wraplength=270).pack(
            anchor="w", padx=18, pady=(5, 14)
        )
        self.summary_label = self._label(sidebar, "У цій сесії: 0 дій", 13, AMBER, "bold")
        self.summary_label.pack(anchor="w", padx=18)
        self.stats_label = self._label(sidebar, "Історія поки порожня", 12, MUTED, wraplength=270)
        self.stats_label.pack(anchor="w", padx=18, pady=(4, 18))

    def _build_journal(self) -> None:
        panel = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12, height=146)
        panel.grid(row=2, column=0, sticky="ew", padx=(24, 10), pady=8)
        panel.grid_propagate(False)
        panel.grid_columnconfigure(0, weight=1)
        panel.grid_rowconfigure(1, weight=1)

        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(9, 0))
        header.grid_columnconfigure(0, weight=1)
        self._label(header, "Журнал дій", 13, TEXT, "bold").grid(row=0, column=0, sticky="w")
        clear = ctk.CTkButton(
            header,
            text="Очистити журнал",
            command=self._clear_journal,
            width=110,
            height=25,
            fg_color="transparent",
            hover_color=BORDER,
            text_color=MUTED,
            font=self._font(11),
        )
        clear.grid(row=0, column=1, sticky="e")

        self.journal = ctk.CTkTextbox(
            panel,
            fg_color=STAGE,
            text_color=MUTED,
            font=self._font(12),
            corner_radius=7,
            activate_scrollbars=True,
            wrap="word",
        )
        self.journal.grid(row=1, column=0, sticky="nsew", padx=12, pady=(5, 10))
        self.journal.configure(state="disabled")

    def _build_footer(self) -> None:
        footer = ctk.CTkFrame(self, fg_color="transparent", height=30)
        footer.grid(row=3, column=0, columnspan=2, sticky="ew", padx=26, pady=(0, 10))
        footer.grid_columnconfigure(0, weight=1)
        self.footer_status = self._label(footer, f"Дані: {self.paths.root}", 11, MUTED)
        self.footer_status.grid(row=0, column=0, sticky="w")
        self._label(footer, "Esc — пауза дій    F8 — зупинити сесію", 11, MUTED).grid(
            row=0, column=1, sticky="e"
        )

    def _toggle_session(self) -> None:
        if self.worker and self.worker.is_running:
            self._stop_session()
        else:
            self._start_session()

    def _start_session(self) -> None:
        source = "video" if self.source_menu.get() == "Відеофайл" else "camera"
        if source == "video" and not self.video_path:
            selected = filedialog.askopenfilename(
                title="Обери відео з жестами",
                filetypes=[("Відео", "*.mp4 *.avi *.mov *.mkv"), ("Усі файли", "*.*")],
            )
            if not selected:
                return
            self.video_path = Path(selected)
            self.file_label.configure(text=self.video_path.name)
        if source == "video" and (not self.video_path or not self.video_path.is_file()):
            messagebox.showerror("AirDesk", "Обраного відеофайла не існує.")
            return

        self.settings.save(self.paths.settings_file)
        self._session_actions = 0
        self.summary_label.configure(text="У цій сесії: 0 дій")
        self.worker = VisionWorker(
            self.settings,
            self.paths,
            self.repository,
            source=source,
            video_path=self.video_path,
        )
        self.worker.set_mode(self._selected_mode())
        self.worker.start()

        self.start_button.configure(text="Зупинити", fg_color=AMBER, hover_color="#D9A34F")
        self.source_menu.configure(state="disabled")
        self.header_status.configure(text="●  Підключення джерела…", text_color=AMBER)
        self.source_stage_label.configure(text=f"Сцена · {self.worker.source_name}")
        if self.worker.simulated:
            self.actions_button.configure(
                text="Безпечне демо · без дій ПК", state="disabled", text_color=AMBER
            )
            self._write_journal("Безпечне демо: системні дії лише імітуються.")
        else:
            self.actions_button.configure(
                text="Керування ПК вимкнено", state="normal", text_color=MUTED
            )
            self._write_journal("Розпізнавання запускається. Системні дії поки вимкнені.")

    def _stop_session(self) -> None:
        if not self.worker or not self.worker.is_running:
            return
        self.worker.set_actions_enabled(False)
        self.worker.stop()
        self.start_button.configure(text="Зупинення…", state="disabled")
        self.actions_button.configure(state="disabled")
        self.header_status.configure(text="●  Завершення сесії…", text_color=MUTED)

    def _toggle_actions(self) -> None:
        if not self.worker or not self.worker.is_running or self.worker.simulated:
            return
        enabled = not self.worker.actions_enabled
        self.worker.set_actions_enabled(enabled)
        self._update_actions_button()
        if enabled:
            self.header_status.configure(text="●  Керування ПК активне", text_color=AMBER)
            self._write_journal("Системні дії увімкнено. Esc — негайна пауза.")
        else:
            self.header_status.configure(text="●  Лише розпізнавання", text_color=ACCENT)
            self._write_journal("Системні дії призупинено; розпізнавання продовжується.")

    def _toggle_voice(self) -> None:
        if self.voice and self.voice.is_running:
            self.voice.stop()
            self.voice_button.configure(
                text="Увімкнути мікрофон",
                fg_color=STAGE,
                text_color=TEXT,
            )
            return

        self.voice = VoiceController(
            self.paths.root / "voice_models",
            lambda kind, message: self._voice_notices.put((kind, message)),
        )
        self.voice_button.configure(
            text="Вимкнути мікрофон",
            fg_color=AMBER,
            text_color=DARK_TEXT,
        )
        self.voice.start()

    def _handle_voice_notice(self, kind: str, message: str) -> None:
        if kind == "status":
            self._write_journal(message)
            if message == "Мікрофон вимкнено":
                self.voice_button.configure(
                    text="Увімкнути мікрофон",
                    fg_color=STAGE,
                    text_color=TEXT,
                )
            return
        if kind == "error":
            self.voice_button.configure(
                text="Увімкнути мікрофон",
                fg_color=STAGE,
                text_color=TEXT,
            )
            self._write_journal(message)
            messagebox.showerror("AirDesk — голосове керування", message)
            return

        command = message
        self._write_journal(f"Голосова команда розпізнана: {command}")
        if command == "pause":
            if self.worker and self.worker.is_running:
                self.worker.set_actions_enabled(False)
                self._write_journal("Системні дії призупинено.")
            else:
                self._write_journal("Спочатку запусти розпізнавання камери.")
        elif command == "resume":
            if self.worker and self.worker.is_running and not self.worker.simulated:
                self.worker.set_actions_enabled(True)
                self._write_journal("Системні дії увімкнено.")
            else:
                self._write_journal("Для цієї сесії системні дії недоступні.")
        elif command == "control":
            self.mode_menu.set("Керування ПК")
            self._change_mode("Керування ПК")
        elif command == "canvas":
            self.mode_menu.set("Air Canvas")
            self._change_mode("Air Canvas")
        elif command == "clear":
            if self.worker:
                self.worker.clear_canvas()
            self._write_journal("Air Canvas очищено.")

    def _update_actions_button(self) -> None:
        if not self.worker or not self.worker.is_running:
            return
        if self.worker.simulated:
            self.actions_button.configure(
                text="Безпечне демо · без дій ПК", state="disabled", text_color=AMBER
            )
            return
        enabled = self.worker.actions_enabled
        self.actions_button.configure(
            text="Керування ПК увімкнено" if enabled else "Керування ПК вимкнено",
            state="normal",
            text_color=AMBER if enabled else MUTED,
            border_color=AMBER if enabled else BORDER,
        )

    def _emergency_pause(self, _event=None) -> str:
        if self.worker and self.worker.is_running:
            was_enabled = self.worker.actions_enabled
            self.worker.set_actions_enabled(False)
            self._update_actions_button()
            self.header_status.configure(text="●  Пауза системних дій", text_color=AMBER)
            if was_enabled:
                self._write_journal("Esc: системні дії негайно призупинено.")
        return "break"

    def _change_source(self, choice: str) -> None:
        if choice == "Відеофайл":
            selected = filedialog.askopenfilename(
                title="Обери відео з жестами",
                filetypes=[("Відео", "*.mp4 *.avi *.mov *.mkv"), ("Усі файли", "*.*")],
            )
            if selected:
                self.video_path = Path(selected)
                self.file_label.configure(text=self.video_path.name)
                self.source_stage_label.configure(text="Сцена · відеофайл")
            elif not self.video_path:
                self.source_menu.set("Камера")
                self.file_label.configure(text="Відео не обрано")
        else:
            self.source_stage_label.configure(text="Сцена · камера")
            self.file_label.configure(text="Для демо можна обрати записане відео")

    def _selected_mode(self) -> Mode:
        return Mode.CANVAS if self.mode_menu.get() == "Air Canvas" else Mode.CONTROL

    def _change_mode(self, _choice: str) -> None:
        mode = self._selected_mode()
        if self.worker:
            self.worker.set_mode(mode)
        if mode is Mode.CANVAS:
            self._write_journal("Air Canvas: вказівний палець малює, інший жест підіймає пен.")
        else:
            self._write_journal("Режим керування: системні дії доступні після увімкнення.")

    def _change_smoothing(self, value: float) -> None:
        self.settings.smoothing = float(value)
        self.smoothing_value.configure(text=f"{round(value * 100)}%")
        if self.worker:
            self.worker.set_smoothing(float(value))

    def _clear_canvas(self) -> None:
        if self.worker:
            self.worker.clear_canvas()
            self._write_journal("Air Canvas очищено.")

    def _save_canvas(self) -> None:
        if not self.worker or not self.worker.canvas.has_strokes:
            messagebox.showinfo("AirDesk", "Полотно порожнє. Спочатку намалюй щось у повітрі.")
            return
        filename = datetime.now().strftime("air_canvas_%Y%m%d_%H%M%S.png")
        selected = filedialog.asksaveasfilename(
            title="Зберегти малюнок",
            initialdir=self.paths.drawings,
            initialfile=filename,
            defaultextension=".png",
            filetypes=[("PNG", "*.png")],
        )
        if not selected:
            return
        try:
            self.worker.save_canvas(Path(selected))
            self._write_journal(f"Малюнок збережено: {Path(selected).name}")
            self.footer_status.configure(text=f"Збережено: {selected}")
        except (OSError, ValueError) as exc:
            messagebox.showerror("AirDesk", str(exc))

    def _clear_journal(self) -> None:
        self.journal.configure(state="normal")
        self.journal.delete("1.0", "end")
        self.journal.configure(state="disabled")

    def _write_journal(self, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        self.journal.configure(state="normal")
        self.journal.insert("end", f"{timestamp}   {message}\n")
        if int(self.journal.index("end-1c").split(".")[0]) > 220:
            self.journal.delete("1.0", "2.0")
        self.journal.see("end")
        self.journal.configure(state="disabled")

    def _refresh_stats(self) -> None:
        summary = self.repository.summary()
        stats = self.repository.gesture_stats()
        if not stats:
            self.stats_label.configure(text="Історія поки порожня")
            return
        lines = [
            f"За весь час: {summary['events']} подій, {summary['sessions']} сесій",
            f"Реальних скриншотів: {summary['screenshots']}",
        ]
        for name, amount in stats[:4]:
            try:
                label = GESTURE_LABELS[Gesture(name)]
            except ValueError:
                label = name
            lines.append(f"{label}: {amount}")
        self.stats_label.configure(text="\n".join(lines))

    def _poll_worker(self) -> None:
        if self._closing:
            return
        while True:
            try:
                kind, message = self._voice_notices.get_nowait()
            except queue.Empty:
                break
            self._handle_voice_notice(kind, message)

        worker = self.worker
        if worker:
            while True:
                try:
                    notice = worker.notices.get_nowait()
                except queue.Empty:
                    break
                self._handle_notice(notice)

            latest: FramePacket | None = None
            while True:
                try:
                    latest = worker.frames.get_nowait()
                except queue.Empty:
                    break
            if latest:
                self._update_frame(latest)
        self.after(30, self._poll_worker)

    def _handle_notice(self, notice: WorkerNotice) -> None:
        if notice.kind == "action" and notice.event:
            event = notice.event
            self._session_actions += 1
            self.summary_label.configure(text=f"У цій сесії: {self._session_actions} дій")
            prefix = "ДЕМО  " if event.simulated else ""
            self._write_journal(f"{prefix}{GESTURE_LABELS[event.gesture]}: {event.details}")
            self._refresh_stats()
        elif notice.kind == "started":
            self.header_status.configure(text="●  Розпізнавання активне", text_color=ACCENT)
            self._write_journal(notice.message)
            self._update_actions_button()
        elif notice.kind == "finished":
            self.header_status.configure(text="●  Відео завершено", text_color=AMBER)
            self._write_journal(notice.message)
        elif notice.kind == "error":
            self.header_status.configure(text="●  Потрібна увага", text_color=CORAL)
            self._write_journal(f"Помилка: {notice.message}")
            if not self._closing:
                messagebox.showerror("AirDesk", notice.message)
        elif notice.kind == "stopped":
            self.start_button.configure(
                text="Запустити", state="normal", fg_color=ACCENT, hover_color="#7568E8"
            )
            self.actions_button.configure(state="disabled", text_color=MUTED)
            self.source_menu.configure(state="normal")
            self.header_status.configure(text="●  Система готова", text_color=ACCENT)
            self._write_journal(notice.message)
            self._refresh_stats()

    def _update_frame(self, packet: FramePacket) -> None:
        self.fps_label.configure(text=f"{packet.fps:4.1f} FPS   ·   кадр {packet.frame_number}")
        display_gesture = packet.gesture
        if display_gesture is Gesture.NONE and packet.has_hand:
            display_gesture = Gesture.UNKNOWN
        if display_gesture is not self._last_gesture:
            self.gesture_label.configure(text=GESTURE_LABELS[display_gesture])
            self.hint_label.configure(text=GESTURE_HINTS[display_gesture])
            self._last_gesture = display_gesture
        self._update_actions_button()
        self._update_video_image(packet)

    def _update_video_image(self, packet: FramePacket) -> None:
        rgb = packet.frame[:, :, ::-1].copy()
        image = Image.fromarray(rgb)
        available_width = max(320, self.video_stage.winfo_width() - 4)
        available_height = max(220, self.video_stage.winfo_height() - 4)
        scale = min(
            available_width / image.width,
            available_height / image.height,
            1.25,
        )
        size = (max(1, int(image.width * scale)), max(1, int(image.height * scale)))
        display_image = ctk.CTkImage(light_image=image, dark_image=image, size=size)
        self._image_reference = display_image
        self.video_label.configure(image=display_image, text="")

    def _on_close(self) -> None:
        if self._closing:
            return
        self._closing = True
        self.settings.save(self.paths.settings_file)
        if self.voice:
            self.voice.stop()
        if self.worker:
            self.worker.set_actions_enabled(False)
            self.worker.stop()
        self._close_deadline = time.monotonic() + 3.0
        self.withdraw()
        self.after(40, self._finish_close)

    def _finish_close(self) -> None:
        if self.worker and self.worker.is_running and time.monotonic() < self._close_deadline:
            self.after(40, self._finish_close)
            return
        self.destroy()