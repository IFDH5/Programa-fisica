"""Inicia el motor incluido sin instalaciones ni ventanas de consola."""
import atexit
import ctypes
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
from urllib import request

CARPETA_APP = Path(sys.executable).parent if getattr(sys, 'frozen', False) else Path(__file__).parent
_proceso = None
_url = None
_lock = threading.Lock()
_cerrado = False


def url_motor():
    global _proceso, _url
    ejecutable = CARPETA_APP / 'motor' / 'ollama.exe'
    if not ejecutable.is_file():
        if getattr(sys, 'frozen', False):
            raise RuntimeError('Falta la carpeta motor. Extraé todo el ZIP, no solamente el ejecutable.')
        return 'http://127.0.0.1:11434'
    with _lock:
        if _cerrado:
            raise RuntimeError('La aplicación se está cerrando.')
        if _proceso is not None and _proceso.poll() is None and _url:
            return _url
        modelos = CARPETA_APP / 'modelos'
        if not (modelos / 'manifests/registry.ollama.ai/library/qwen3.5/4b').is_file():
            raise RuntimeError('Falta el modelo de IA. Extraé todas las carpetas del ZIP.')
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            puerto = s.getsockname()[1]
        entorno = os.environ.copy()
        entorno.update(OLLAMA_HOST=f'127.0.0.1:{puerto}', OLLAMA_MODELS=str(modelos),
                       OLLAMA_NO_CLOUD='1', OLLAMA_MAX_LOADED_MODELS='1',
                       OLLAMA_NUM_PARALLEL='1', OLLAMA_KEEP_ALIVE='5m')
        empaquetado = getattr(sys, '_MEIPASS', None)
        if empaquetado:
            entorno['PATH'] = os.pathsep.join(p for p in entorno.get('PATH', '').split(os.pathsep)
                                              if not p.startswith(empaquetado))
            ctypes.windll.kernel32.SetDllDirectoryW(None)
        try:
            _proceso = subprocess.Popen([str(ejecutable), 'serve'], cwd=ejecutable.parent,
                env=entorno, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        finally:
            if empaquetado:
                ctypes.windll.kernel32.SetDllDirectoryW(empaquetado)
        direccion = f'http://127.0.0.1:{puerto}'
        cliente = request.build_opener(request.ProxyHandler({}))
        for _ in range(120):
            if _proceso.poll() is not None:
                break
            try:
                with cliente.open(direccion + '/api/tags', timeout=1) as respuesta:
                    modelos_disponibles = json.load(respuesta).get('models', [])
                if any(m.get('name') == 'qwen3.5:4b' for m in modelos_disponibles):
                    _url = direccion
                    return direccion
            except (OSError, ValueError):
                pass
            time.sleep(.25)
        _detener()
        raise RuntimeError('No se pudo iniciar el motor incluido. Extraé el ZIP completo en una carpeta local y comprobá que haya memoria disponible.')


def _detener():
    global _proceso, _url
    if _proceso is not None and _proceso.poll() is None:
        subprocess.run(['taskkill', '/PID', str(_proceso.pid), '/T', '/F'],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW, timeout=15, check=False)
        _proceso.wait(timeout=15)
    _proceso = None
    _url = None


def cerrar_motor():
    global _cerrado
    with _lock:
        _cerrado = True
        _detener()


atexit.register(cerrar_motor)
