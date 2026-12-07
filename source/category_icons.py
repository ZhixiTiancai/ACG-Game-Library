"""Resolve category icons supplied by a local catalog."""
from base64 import b64decode, b64encode
from binascii import Error
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt
from PySide6.QtGui import QIcon, QImageReader, QPixmap

from acg_core import CATEGORY_ICON_TYPES

SHARED_ICON_FOLDER = '.acg-category-icons'
ICON_SIDE = 128
MAX_ENCODED_ICON = 128 * 1024


def decode_shared_icon(encoded):
    if not isinstance(encoded, str) or len(encoded) > MAX_ENCODED_ICON:
        raise ValueError('分类图标数据无效。')
    try:
        data = b64decode(encoded, validate=True)
    except (ValueError, Error) as error:
        raise ValueError('分类图标数据无效。') from error
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('分类图标必须是有效的 PNG。')
    buffer = QBuffer()
    buffer.setData(QByteArray(data))
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer, b'png')
    size = reader.size()
    if size.isEmpty() or max(size.width(), size.height()) > ICON_SIDE or reader.read().isNull():
        raise ValueError('分类图标必须是有效的小尺寸 PNG。')
    return data


class CategoryIcons:
    def __init__(self, *locations, library_root=None):
        self.roots = tuple(dict.fromkeys(Path(location) for location in locations if location))
        self.library_root = library_root
        self.cache = {}

    def resolve(self, game, reference):
        if not reference:
            return None
        relative = Path(reference)
        if relative.is_absolute() or relative.drive or len(relative.parts) != 2 or '..' in relative.parts:
            return None
        if relative.suffix.casefold() not in CATEGORY_ICON_TYPES:
            return None
        if relative.parts[0] == SHARED_ICON_FOLDER:
            if self.library_root is None:
                return None
            return self._resolve_in(self.library_root / game, relative)
        for root in self.roots:
            path = self._resolve_in(root / game, relative)
            if path is not None:
                return path
        return None

    @staticmethod
    def _resolve_in(base, relative):
        try:
            base = base.resolve()
            path = (base / relative).resolve()
            if path.is_relative_to(base) and path.is_file():
                return path
        except (OSError, RuntimeError, ValueError):
            pass
        return None

    def entries(self, game):
        entries = {}
        for root in self.roots:
            base = root / game
            for path in base.glob('*/*'):
                relative = path.relative_to(base)
                if path.suffix.casefold() in CATEGORY_ICON_TYPES and self._resolve_in(base, relative):
                    key = relative.as_posix()
                    entries.setdefault(key, (key, path.stem.split('__', 1)[0], path.parent.name))
        return [entries[key] for key in sorted(entries)]

    @staticmethod
    def _read_icon(path):
        reader = QImageReader(str(path))
        size = reader.size()
        if size.isValid() and max(size.width(), size.height()) > ICON_SIDE:
            size.scale(QSize(ICON_SIDE, ICON_SIDE), Qt.AspectRatioMode.KeepAspectRatio)
            reader.setScaledSize(size)
        return reader.read()

    def encode(self, game, reference):
        path = self.resolve(game, reference)
        if path is None:
            raise ValueError('找不到图标文件。')
        image = self._read_icon(path)
        output = QBuffer()
        output.open(QIODevice.OpenModeFlag.WriteOnly)
        if image.isNull() or not image.save(output, 'PNG'):
            raise ValueError('无法读取图标。')
        encoded = b64encode(bytes(output.data())).decode('ascii')
        if len(encoded) > MAX_ENCODED_ICON:
            raise ValueError('图标数据过大。')
        return encoded

    def icon(self, game, reference):
        path = self.resolve(game, reference)
        if path is None:
            return QIcon()
        if path not in self.cache:
            image = self._read_icon(path)
            self.cache[path] = QIcon(QPixmap.fromImage(image)) if not image.isNull() else QIcon()
        return self.cache[path]
