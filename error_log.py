"""Hibanapló: a hibák részletei a %APPDATA%\\ebevTool\\error.log fájlba.

A program ablakos .exe, ezért a váratlan hibák eddig sehol nem látszottak (nincs
konzol): egy elakadt művelet nyomtalanul maradt. Ide kerül minden hiba a teljes
hívási lánccal, így ha valakinél gond van, ez a fájl elküldhető.

A naplóba a feldolgozott adatok nem kerülnek, csak a hiba típusa, üzenete és a
programkód helye. Egy-egy hibaüzenet ritkán tartalmazhat nevet (pl. azonosító-
ütközésnél) vagy fájlútvonalat; a Firebase API-kulcsot kitakarjuk. A fájl a
felhasználó gépén marad, a program sehova nem küldi el.
"""
import logging
import logging.handlers
import os
import platform
import re
import sys
import threading
import traceback

import filename_utils
from version import __version__

LOG_NAME = 'error.log'
MAX_BYTES = 512_000   # ennyi után új fájl kezdődik (error.log.1, .2)
BACKUP_COUNT = 2

_KEY_RE = re.compile(r'(key=)[^&\s\'"]+')

_logger = None
_lock = threading.Lock()


def log_path():
    return os.path.join(filename_utils.user_data_dir(), LOG_NAME)


def get_logger():
    global _logger
    with _lock:
        if _logger is None:
            logger = logging.getLogger('ebevtool')
            logger.setLevel(logging.INFO)
            logger.propagate = False
            try:
                handler = logging.handlers.RotatingFileHandler(
                    log_path(), maxBytes=MAX_BYTES, backupCount=BACKUP_COUNT,
                    encoding='utf-8', delay=True)
                handler.setFormatter(logging.Formatter(
                    f'%(asctime)s v{__version__} %(levelname)s %(message)s'))
                logger.addHandler(handler)
            except Exception:
                # a napló hibája soha ne akassza meg a programot
                logger.addHandler(logging.NullHandler())
            _logger = logger
        return _logger


def scrub(text):
    """Az URL-ekben szereplő API-kulcs kitakarása."""
    return _KEY_RE.sub(r'\g<1>***', str(text))


def info(message):
    try:
        get_logger().info(scrub(message))
    except Exception:
        pass


def log_exception(context, exc):
    """Egy (elkapott vagy váratlan) hiba a teljes hívási lánccal."""
    try:
        details = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        get_logger().error(scrub(f'{context}: {type(exc).__name__}: {exc}\n{details.rstrip()}'))
    except Exception:
        pass


def install(on_unexpected=None):
    """A kezeletlen hibák naplózása (fő- és háttérszál).

    'on_unexpected(context, exc)': a felhasználó értesítése — háttérszálból is
    meghívódhat, ezért a hívónak kell a Tk főszálra továbbítania."""

    def notify(context, exc):
        log_exception(context, exc)
        if on_unexpected is not None:
            try:
                on_unexpected(context, exc)
            except Exception:
                pass

    def excepthook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        notify('Kezeletlen hiba', exc)

    def thread_excepthook(args):
        if args.exc_type is SystemExit:
            return
        name = args.thread.name if args.thread else '?'
        notify(f'Kezeletlen hiba a(z) {name} szálon', args.exc_value)

    sys.excepthook = excepthook
    threading.excepthook = thread_excepthook
    info(f'Indítás — Python {platform.python_version()}, {platform.platform()}')
