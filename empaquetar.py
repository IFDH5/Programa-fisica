"""Construye la distribución portable; ejecutar con el Python del proyecto."""
import argparse
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

BASE = Path(__file__).resolve().parent
DESTINO = BASE / 'distribucion'
APP = DESTINO / 'Fisica IA'


def construir():
    ollama = Path(os.environ['LOCALAPPDATA']) / 'Programs/Ollama'
    modelos = Path.home() / '.ollama/models'
    manifiesto = Path('manifests/registry.ollama.ai/library/qwen3.5/4b')
    datos = json.loads((modelos / manifiesto).read_text(encoding='utf-8'))
    if not (ollama / 'ollama.exe').is_file():
        raise RuntimeError('Instalá Ollama antes de construir.')
    if shutil.disk_usage(BASE).free < 10 * 1024**3:
        raise RuntimeError('Se necesitan al menos 10 GiB libres para construir y comprimir.')
    comando = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--windowed', '--onedir', '--name', 'Fisica IA',
               '--distpath', str(DESTINO), '--workpath', str(BASE / 'build'),
               '--specpath', str(BASE / 'build'), '--exclude-module', 'google',
               '--exclude-module', 'dotenv', '--exclude-module', 'ultralytics',
               '--exclude-module', 'torch', '--exclude-module', 'pytest']
    for archivo in ('caida_libre.mp4', 'tiro_oblicuo.mp4',
                    'caida_libre.perfil.json', 'tiro_oblicuo.perfil.json'):
        comando.extend(['--add-data', str(BASE / archivo) + os.pathsep + '.'])
    comando.append(str(BASE / 'app_escritorio.py'))
    subprocess.run(comando, cwd=BASE, check=True)
    motor = APP / 'motor'
    librerias = motor / 'lib/ollama'
    librerias.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ollama / 'ollama.exe', motor)
    # Backend CPU portable: no incluye varios GB de CUDA/ROCm ni depende de GPU.
    for archivo in (ollama / 'lib/ollama').iterdir():
        if archivo.is_file():
            shutil.copy2(archivo, librerias)
    carpeta_modelos = APP / 'modelos'
    (carpeta_modelos / manifiesto).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(modelos / manifiesto, carpeta_modelos / manifiesto)
    blobs = carpeta_modelos / 'blobs'
    blobs.mkdir(exist_ok=True)
    for capa in [datos['config'], *datos['layers']]:
        nombre = capa['digest'].replace(':', '-')
        origen = modelos / 'blobs' / nombre
        # Verificar pesos antes de distribuir, sin copiar otros modelos del usuario.
        with origen.open('rb') as archivo:
            digest = hashlib.file_digest(archivo, 'sha256').hexdigest()
        if digest != capa['digest'].split(':')[1]:
            raise RuntimeError('Modelo corrupto: ' + nombre)
        shutil.copy2(origen, blobs / nombre)
    licencias = APP / 'licencias'
    licencias.mkdir(exist_ok=True)
    shutil.copy2(BASE / 'LICENCIA_OLLAMA.txt', licencias / 'Ollama.txt')
    for capa in datos['layers']:
        if capa['mediaType'] == 'application/vnd.ollama.image.license':
            shutil.copy2(blobs / capa['digest'].replace(':', '-'), licencias / 'Qwen.txt')
    for paquete in ('numpy', 'scipy', 'matplotlib', 'opencv-python', 'pypdf', 'pillow', 'pyinstaller'):
        dist = metadata.distribution(paquete)
        for archivo in dist.files or []:
            if 'license' in archivo.name.lower() or 'copying' in archivo.name.lower():
                origen = Path(dist.locate_file(archivo))
                if origen.is_file():
                    destino = licencias / paquete / str(archivo)
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(origen, destino)
    shutil.copy2(BASE / 'LEEME_PORTABLE.txt', APP / 'LEEME.txt')
    print('Aplicación preparada:', APP)


def comprimir():
    destino = DESTINO / 'Fisica-IA-Windows.zip'
    with zipfile.ZipFile(destino, 'w', compression=zipfile.ZIP_DEFLATED,
                         compresslevel=1, allowZip64=True) as archivo:
        for ruta in sorted(APP.rglob('*')):
            if ruta.is_file():
                if ruta.name in ('.env', 'api.env') or (ruta.suffix == '.py' and '_internal' not in ruta.relative_to(APP).parts):
                    raise RuntimeError('Archivo no distribuible: ' + str(ruta))
                archivo.write(ruta, ruta.relative_to(DESTINO))
    with zipfile.ZipFile(destino) as archivo:
        corrupto = archivo.testzip()
        if corrupto:
            raise RuntimeError('ZIP corrupto: ' + corrupto)
    print(f'ZIP verificado: {destino} ({destino.stat().st_size / 1024**3:.2f} GiB)')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--solo-zip', action='store_true')
    parser.add_argument('--sin-zip', action='store_true')
    args = parser.parse_args()
    DESTINO.mkdir(exist_ok=True)
    if not args.solo_zip:
        construir()
    if not args.sin_zip:
        comprimir()
