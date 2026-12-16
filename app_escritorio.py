"""Punto de entrada del ejecutable de Windows (sin consola)."""
import json
import os
from pathlib import Path
import sys
import traceback


def main():
    carpeta_log = Path(os.getenv('LOCALAPPDATA', str(Path.home()))) / 'FisicaIA'
    carpeta_log.mkdir(parents=True, exist_ok=True)
    with (carpeta_log / 'aplicacion.log').open('a', encoding='utf-8') as log:
        sys.stdout = sys.stderr = log
        from motor_portable import cerrar_motor
        try:
            if '--analizar' in sys.argv:
                sys.argv.remove('--analizar')
                from main import crear_parser, ejecutar
                ejecutar(crear_parser().parse_args())
            elif '--comprobar' in sys.argv:
                from agente_local import AsistenteLocal
                from chat_fisica import AppChat
                from main import EXPERIMENTOS
                from video import obtener_metadatos
                from agente import BASE
                ventana = AppChat()
                ventana.update()
                visible = bool(ventana.winfo_viewable())
                ventana.cerrar()
                videos = {tipo: obtener_metadatos(str(BASE / datos[0])) for tipo, datos in EXPERIMENTOS.items()}
                respuesta = AsistenteLocal().preguntar('Una pelota cae desde reposo desde 45 metros. Usá g=10 m/s2 sin aire. ¿Cuánto tarda? Respondé breve.')
                (carpeta_log / 'comprobacion.json').write_text(json.dumps(
                    {'ventana_visible': visible, 'videos': videos, 'respuesta': respuesta},
                    ensure_ascii=False, indent=2), encoding='utf-8')
            else:
                from chat_fisica import main as abrir_chat
                abrir_chat()
        except Exception as exc:
            traceback.print_exc()
            if '--comprobar' not in sys.argv:
                import tkinter as tk
                from tkinter import messagebox
                ventana = tk.Tk()
                ventana.withdraw()
                messagebox.showerror('Física IA', f'{exc}\n\nDetalle: {carpeta_log / "aplicacion.log"}')
                ventana.destroy()
            return 1
        finally:
            cerrar_motor()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
