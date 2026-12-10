import csv
import queue
import threading
import time
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    import serial
    from serial.tools import list_ports
except ImportError as exc:
    raise SystemExit("Falta pyserial. Ejecute: pip install pyserial") from exc


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "datos_pruebas"
DATA_DIR.mkdir(exist_ok=True)


class TemperatureLogger(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Registrador de pruebas - ESP32")
        self.geometry("980x650")
        self.minsize(820, 520)

        self.serial_port = None
        self.reader_thread = None
        self.reader_stop = threading.Event()
        self.serial_lock = threading.Lock()
        self.rx_queue = queue.Queue()
        self.csv_file = None
        self.csv_writer = None
        self.session_path = None
        self.recording_active = False
        self.recording_end_time = None

        self.port_var = tk.StringVar(value="COM13")
        self.baud_var = tk.StringVar(value="115200")
        self.temp_var = tk.StringVar(value="30.0")
        self.duration_var = tk.StringVar(value="240")
        self.filename_var = tk.StringVar(value="muestreo")
        self.status_var = tk.StringVar(value="Desconectado")
        self.file_var = tk.StringVar(value="Archivo: -")

        self._build_ui()
        self.refresh_ports()
        self.after(100, self._process_queue)
        self.after(250, self._check_recording_timeout)
        self.protocol("WM_DELETE_WINDOW", self.close_app)

    def _build_ui(self):
        connection = ttk.LabelFrame(self, text="Conexion")
        connection.pack(fill="x", padx=10, pady=(10, 5))
        ttk.Label(connection, text="Puerto:").grid(row=0, column=0, padx=5, pady=6)
        self.port_combo = ttk.Combobox(connection, textvariable=self.port_var, width=14, state="normal")
        self.port_combo.grid(row=0, column=1, padx=5, pady=6)
        ttk.Button(connection, text="Actualizar puertos", command=self.refresh_ports).grid(row=0, column=2, padx=5)
        ttk.Label(connection, text="Baudios:").grid(row=0, column=3, padx=5)
        ttk.Entry(connection, textvariable=self.baud_var, width=10).grid(row=0, column=4, padx=5)
        self.connect_button = ttk.Button(connection, text="Conectar", command=self.toggle_connection)
        self.connect_button.grid(row=0, column=5, padx=8)
        ttk.Label(connection, textvariable=self.status_var).grid(row=0, column=6, padx=8, sticky="w")

        control = ttk.LabelFrame(self, text="Control de temperatura")
        control.pack(fill="x", padx=10, pady=5)
        ttk.Label(control, text="Objetivo (C):").grid(row=0, column=0, padx=5, pady=8)
        ttk.Entry(control, textvariable=self.temp_var, width=10).grid(row=0, column=1, padx=5)
        ttk.Button(control, text="Enviar temperatura", command=self.set_temperature).grid(row=0, column=2, padx=5)
        ttk.Button(control, text="Activar control", command=self.start_control).grid(row=0, column=3, padx=5)
        ttk.Button(control, text="Detener control", command=self.stop_control).grid(row=0, column=4, padx=5)

        recording = ttk.LabelFrame(self, text="Toma de datos")
        recording.pack(fill="x", padx=10, pady=5)
        ttk.Label(recording, text="Duracion (s):").grid(row=0, column=0, padx=5, pady=8)
        ttk.Entry(recording, textvariable=self.duration_var, width=10).grid(row=0, column=1, padx=5)
        ttk.Label(recording, text="Nombre del archivo:").grid(row=0, column=2, padx=12)
        ttk.Entry(recording, textvariable=self.filename_var, width=24).grid(row=0, column=3, padx=5)
        self.start_button = ttk.Button(recording, text="Iniciar muestreo", command=self.start_recording)
        self.start_button.grid(row=0, column=4, padx=5)
        self.stop_button = ttk.Button(recording, text="Detener muestreo", command=self.stop_recording, state="disabled")
        self.stop_button.grid(row=0, column=5, padx=5)
        ttk.Button(recording, text="Carpeta...", command=self.choose_data_folder).grid(row=0, column=6, padx=5)
        ttk.Label(recording, textvariable=self.file_var).grid(row=1, column=0, columnspan=7, padx=5, sticky="w")

        log_frame = ttk.LabelFrame(self, text="Datos recibidos")
        log_frame.pack(fill="both", expand=True, padx=10, pady=(5, 10))
        self.log = tk.Text(log_frame, height=20, wrap="none", state="disabled")
        self.log.pack(side="left", fill="both", expand=True)
        scrollbar = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        scrollbar.pack(side="right", fill="y")
        self.log.configure(yscrollcommand=scrollbar.set)

    def refresh_ports(self):
        ports = [port.device for port in list_ports.comports()]
        self.port_combo["values"] = ports
        # El campo sigue siendo editable para ingresar manualmente COMx.
        if self.port_var.get() not in ports and ports:
            self.port_var.set("COM13" if "COM13" in ports else ports[0])
        self._append_log("[Puertos detectados: " + (", ".join(ports) if ports else "ninguno") + "]\n")

    def toggle_connection(self):
        if self.serial_port and self.serial_port.is_open:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        try:
            self.serial_port = serial.Serial(self.port_var.get().strip(), int(self.baud_var.get()), timeout=0.2)
            self.reader_stop.clear()
            self.reader_thread = threading.Thread(target=self._read_serial, daemon=True)
            self.reader_thread.start()
            self.status_var.set(f"Conectado a {self.port_var.get().strip()}")
            self.connect_button.configure(text="Desconectar")
            self._append_log(f"[Conectado] {self.port_var.get().strip()}\n")
        except Exception as exc:
            self.serial_port = None
            messagebox.showerror("Conexion", f"No se pudo abrir el puerto:\n{exc}")

    def disconnect(self):
        self.stop_recording()
        self.reader_stop.set()
        if self.serial_port:
            try:
                self.serial_port.close()
            except Exception:
                pass
        self.serial_port = None
        self.status_var.set("Desconectado")
        self.connect_button.configure(text="Conectar")

    def _read_serial(self):
        while not self.reader_stop.is_set():
            try:
                line = self.serial_port.readline().decode("utf-8", errors="replace").strip()
                if line:
                    self.rx_queue.put(line)
            except Exception as exc:
                self.rx_queue.put(f"[Error serie] {exc}")
                break

    def send(self, command):
        if not self.serial_port or not self.serial_port.is_open:
            messagebox.showwarning("Puerto serie", "Primero conecte la ESP32.")
            return False
        try:
            with self.serial_lock:
                self.serial_port.write((command.strip() + "\n").encode("ascii"))
            self._append_log(f"> {command}\n")
            return True
        except Exception as exc:
            messagebox.showerror("Puerto serie", str(exc))
            return False

    def _read_temperature(self):
        try:
            temperature = float(self.temp_var.get().replace(",", "."))
            if not -20 <= temperature <= 80:
                raise ValueError
            return temperature
        except ValueError:
            messagebox.showerror("Temperatura", "Ingrese un valor entre -20 y 80 C.")
            return None

    def set_temperature(self):
        temperature = self._read_temperature()
        if temperature is not None:
            self.send(f"SET {temperature:.2f}")

    def start_control(self):
        self.send("START")

    def stop_control(self):
        self.send("STOP")

    def start_recording(self):
        if self.recording_active:
            return
        try:
            duration = int(float(self.duration_var.get().replace(",", ".")))
            if duration <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Muestreo", "Ingrese una duracion positiva en segundos.")
            return
        if not self.serial_port or not self.serial_port.is_open:
            messagebox.showwarning("Muestreo", "Primero conecte la ESP32.")
            return

        filename = self._safe_filename(self.filename_var.get()) or "muestreo"
        self.session_path = DATA_DIR / f"{filename}.csv"
        if self.session_path.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.session_path = DATA_DIR / f"{filename}_{timestamp}.csv"
        self._close_csv()
        self.csv_file = self.session_path.open("w", newline="", encoding="utf-8")
        self.csv_writer = csv.DictWriter(
            self.csv_file,
            fieldnames=["fecha_hora", "s", "pr", "tp", "sp", "pwm", "linea"],
            delimiter=";",
        )
        self.csv_writer.writeheader()
        self.csv_file.flush()
        self.file_var.set(f"Archivo: {self.session_path}")

        # RESET solo reinicia el reloj de muestreo; no detiene ni activa el control.
        if not self.send("RESET"):
            self._close_csv()
            return
        self.recording_active = True
        self.recording_end_time = time.monotonic() + duration
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.status_var.set(f"Muestreo activo ({duration} s); control independiente")

    def stop_recording(self):
        # No envia STOP al ESP32: el control de temperatura continua activo.
        self.recording_active = False
        self.recording_end_time = None
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        if self.serial_port and self.serial_port.is_open:
            self.status_var.set(f"Conectado a {self.port_var.get().strip()}")
        self._close_csv()

    def _check_recording_timeout(self):
        if self.recording_active and self.recording_end_time and time.monotonic() >= self.recording_end_time:
            self.stop_recording()
            self._append_log("[Muestreo finalizado; control de temperatura continua]\n")
        self.after(250, self._check_recording_timeout)

    def _process_queue(self):
        while True:
            try:
                line = self.rx_queue.get_nowait()
            except queue.Empty:
                break
            self._append_log(line + "\n")
            self._save_data_line(line)
        self.after(100, self._process_queue)

    def _save_data_line(self, line):
        if not self.csv_writer or not line.startswith("s;"):
            return
        tokens = line.split(";")
        values = {tokens[index]: tokens[index + 1] for index in range(0, len(tokens) - 1, 2)}
        row = {
            "fecha_hora": datetime.now().isoformat(timespec="milliseconds"),
            "s": values.get("s", ""),
            "pr": values.get("pr", ""),
            "tp": values.get("tp", ""),
            "sp": values.get("sp", ""),
            "pwm": values.get("pwm", ""),
            "linea": line,
        }
        try:
            self.csv_writer.writerow(row)
            self.csv_file.flush()
        except (OSError, ValueError):
            pass

    def choose_data_folder(self):
        global DATA_DIR
        selected = filedialog.askdirectory(initialdir=str(DATA_DIR), title="Carpeta para guardar las pruebas")
        if selected:
            DATA_DIR = Path(selected)
            DATA_DIR.mkdir(exist_ok=True)
            self.file_var.set(f"Carpeta: {DATA_DIR}")

    @staticmethod
    def _safe_filename(filename):
        filename = filename.strip()
        if filename.lower().endswith(".csv"):
            filename = filename[:-4]
        invalid = '<>:"/\\|?*'
        return "".join("_" if char in invalid else char for char in filename).strip(" .")

    def _close_csv(self):
        if self.csv_file:
            try:
                self.csv_file.close()
            except Exception:
                pass
        self.csv_file = None
        self.csv_writer = None

    def _append_log(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text)
        self.log.see("end")
        self.log.configure(state="disabled")

    def close_app(self):
        self.stop_recording()
        self.disconnect()
        self._close_csv()
        self.destroy()


if __name__ == "__main__":
    TemperatureLogger().mainloop()
