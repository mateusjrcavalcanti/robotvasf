"""Abre a interface SER na sessão gráfica Desktop, após o backend responder."""
import os
from pathlib import Path
import shutil
import time
import urllib.request


def exec_browser(arguments):
    status = Path('/proc/self/status').read_text()
    capabilities = {key: value.strip() for line in status.splitlines()
                    if ':' in line for key, value in [line.split(':', 1)]
                    if key in ('CapInh', 'CapPrm', 'CapEff', 'CapAmb')}
    if any(int(value, 16) for value in capabilities.values()):
        # PAM pode conceder capacidades à sessão Wayland. Elas não devem ser
        # herdadas pelo navegador: bubblewrap recusa processos com capacidades.
        print(f'SER UI: removendo capacidades herdadas {capabilities}', flush=True)
        os.execv('/usr/bin/setpriv', ['setpriv', '--inh-caps=-all', '--ambient-caps=-all', *arguments])
    else:
        os.execv(arguments[0], arguments)


def main():
    engine = os.environ.get('ROBOTVASF_SER_UI_ENGINE', 'cog')
    if engine not in ('cog', 'chromium'):
        raise SystemExit('ROBOTVASF_SER_UI_ENGINE deve ser cog ou chromium')
    browser = (os.environ.get('ROBOTVASF_SER_COG') or shutil.which('cog')) if engine == 'cog' else (shutil.which('chromium') or shutil.which('chromium-browser'))
    if not browser:
        raise SystemExit(f'{engine} ausente: execute a preparação SER')
    if engine == 'cog' and not os.environ.get('WAYLAND_DISPLAY'):
        raise SystemExit('Cog Desktop requer sessão Wayland ativa')
    deadline = time.monotonic() + 90
    while True:
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/', timeout=3) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise SystemExit('Interface SER indisponível no backend')
        time.sleep(1)
    if engine == 'cog':
        binary = Path(browser)
        if binary.parent.parent.name == 'usr' and binary.parent.parent.parent.name.startswith('cog-'):
            libraries = binary.parent.parent / 'lib/aarch64-linux-gnu'
            os.environ['LD_LIBRARY_PATH'] = str(libraries) + (':' + os.environ['LD_LIBRARY_PATH'] if os.environ.get('LD_LIBRARY_PATH') else '')
            os.environ['COG_MODULEDIR'] = str(libraries / 'cog/modules')
        # No Zero 2 W, o caminho EGL/VC4 falha ao exportar o primeiro quadro
        # para o labwc. Aplicar software em Cog E WebKit, não só no Skia.
        renderer = os.environ.get('ROBOTVASF_SER_UI_RENDERER', 'software')
        if renderer not in ('software', 'hardware'):
            raise SystemExit('ROBOTVASF_SER_UI_RENDERER deve ser software ou hardware')
        os.environ['LIBGL_ALWAYS_SOFTWARE'] = '1' if renderer == 'software' else '0'
        os.environ['WEBKIT_SKIA_ENABLE_CPU_RENDERING'] = '1' if renderer == 'software' else '0'
        os.environ['COG_PLATFORM_WL_VIEW_FULLSCREEN'] = '1'
        os.environ['XDG_DATA_HOME'] = str(Path.home() / '.local/share/robotvasf-ser/cog')
        os.environ['XDG_CACHE_HOME'] = str(Path.home() / '.cache/robotvasf-ser/cog')
        print(f'SER UI: cog, renderer={renderer}, pid={os.getpid()}', flush=True)
        arguments = [browser, '--platform=wl', '--webprocess-failure=exit',
                     '--enable-write-console-messages-to-stdout=true',
                     '--media-playback-requires-user-gesture=false']
        if os.environ.get('ROBOTVASF_SER_UI_DEBUG') == '1':
            os.environ['WEBKIT_INSPECTOR_HTTP_SERVER'] = '127.0.0.1:9223'
            arguments += ['--enable-developer-extras=true']
        exec_browser([*arguments, 'http://127.0.0.1:8000/'])
        return
    profile = Path.home() / '.local/share/robotvasf-ser/chromium'
    arguments = [browser, '--no-memcheck', f'--user-data-dir={profile}', '--no-first-run',
                      '--no-default-browser-check', '--noerrdialogs',
                      '--disable-extensions', '--disable-background-networking',
                      '--disable-component-update', '--disable-sync',
                      '--renderer-process-limit=1', '--num-raster-threads=1',
                      '--enable-logging=stderr',
                      '--autoplay-policy=no-user-gesture-required', '--kiosk']
    if os.environ.get('ROBOTVASF_SER_UI_DEBUG') == '1':
        arguments += ['--remote-debugging-address=127.0.0.1', '--remote-debugging-port=9222']
    if os.environ.get('ROBOTVASF_SER_UI_SOFTWARE_RENDERING') == '1':
        arguments += ['--disable-gpu']
    exec_browser([*arguments, 'http://127.0.0.1:8000/'])


if __name__ == '__main__':
    main()
