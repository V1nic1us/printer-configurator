import os
import re
import shlex
import subprocess
import sys
import platform
from dataclasses import dataclass
from typing import List, Optional, Tuple

from PyQt6 import QtCore, QtGui, QtWidgets

# Verifica SO
SYSTEM = platform.system()

# Linux/macOS usa CUPS
if SYSTEM in ["Linux", "Darwin"]:
    try:
        import cups
    except ImportError:
        cups = None
else:
    cups = None

# Windows usa pywin32
if SYSTEM == "Windows":
    try:
        import win32print
    except ImportError:
        win32print = None


@dataclass
class Device:
    uri: str
    info: str
    make_model: str
    is_usb: bool


# ---------------- Linux/macOS (CUPS) ----------------
def run_cmd(cmd: str, timeout: int = 10) -> Tuple[int, str, str]:
    try:
        proc = subprocess.run(
            shlex.split(cmd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except Exception as e:
        return 1, "", str(e)


def list_devices_linux() -> List[Device]:
    code, out, err = run_cmd("lpinfo -v")
    devices: List[Device] = []
    if code != 0:
        return devices
    for line in out.splitlines():
        m = re.match(r"^\S+\s+(\S+)\s*(.*)$", line)
        if not m:
            continue
        uri = m.group(1)
        rest = m.group(2).strip().strip('"')
        is_usb = uri.startswith("usb://") or uri.startswith("serial:/")
        info = rest if rest else uri
        make_model = info
        devices.append(Device(uri=uri, info=info, make_model=make_model, is_usb=is_usb))
    return devices


def list_ppds_linux() -> List[Tuple[str, str]]:
    code, out, err = run_cmd("lpinfo -m")
    ppds: List[Tuple[str, str]] = []
    if code != 0:
        return ppds
    for line in out.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2:
            ppds.append((parts[0].strip(), parts[1].strip()))
    ppds.append(("everywhere", "Driverless IPP Everywhere"))
    return ppds


def add_printer_linux(name: str, device_uri: str, ppd: str, info: str = "") -> Tuple[bool, str]:
    if cups is None:
        return False, "Biblioteca pycups não instalada."
    try:
        conn = cups.Connection()
        if name in conn.getPrinters():
            conn.setPrinterDevice(name, device_uri)
            if ppd:
                conn.addPrinter(name=name, device=device_uri, ppdname=ppd, info=info)
        else:
            conn.addPrinter(name=name, device=device_uri, ppdname=ppd, info=info)
        conn.enablePrinter(name)
        conn.acceptJobs(name)
        conn.restartPrinter(name)
        return True, "Impressora adicionada com sucesso."
    except Exception as e:
        return False, str(e)


# ---------------- Windows ----------------
def list_devices_windows() -> List[Device]:
    devices: List[Device] = []
    if win32print is None:
        return devices
    try:
        printers = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
        for flags, desc, name, comment in printers:
            devices.append(Device(uri=name, info=desc, make_model=name, is_usb=False))
    except Exception:
        pass
    return devices


def add_printer_windows(name: str, port: str, driver: str) -> Tuple[bool, str]:
    if win32print is None:
        return False, "pywin32 não instalado."
    try:
        pinfo = {
            "pPrinterName": name,
            "pPortName": port,
            "pDriverName": driver,
            "pPrintProcessor": "WinPrint",
            "pDatatype": "RAW"
        }
        win32print.AddPrinter(None, 2, pinfo)
        return True, "Impressora adicionada com sucesso (Windows)."
    except Exception as e:
        return False, str(e)


# ---------------- Qt GUI ----------------
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Instalador de Impressoras")
        self.resize(600, 400)

        layout = QtWidgets.QVBoxLayout()

        self.btn_list = QtWidgets.QPushButton("Listar Impressoras")
        self.text = QtWidgets.QTextEdit()
        self.text.setReadOnly(True)
        layout.addWidget(self.btn_list)
        layout.addWidget(self.text)

        central = QtWidgets.QWidget()
        central.setLayout(layout)
        self.setCentralWidget(central)

        self.btn_list.clicked.connect(self.list_printers)

    def list_printers(self):
        if SYSTEM in ["Linux", "Darwin"]:
            devs = list_devices_linux()
        elif SYSTEM == "Windows":
            devs = list_devices_windows()
        else:
            devs = []
        if not devs:
            self.text.setText("Nenhuma impressora encontrada.")
            return
        txt = "\n".join([f"{d.make_model} ({d.uri})" for d in devs])
        self.text.setText(txt)


def main():
    app = QtWidgets.QApplication(sys.argv)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
