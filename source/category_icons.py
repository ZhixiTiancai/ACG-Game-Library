"""Resolve category icons supplied by a local catalog."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImageReader, QPixmap


from acg_core import CATEGORY_ICON_TYPES


class CategoryIcons:
    def __init__(self, *locations):
        self.roots = tuple(dict.fromkeys(Path(location) for location in locations if location))
        self.cache = {}

    def resolve(self, game, reference):
        if not reference:
            return None
        relative = Path(reference)
        if relative.is_absolute() or relative.drive or len(relative.parts) != 2 or '..' in relative.parts:
            return None
        if relative.suffix.casefold() not in CATEGORY_ICON_TYPES:
            return None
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

    def icon(self, game, reference):
        path = self.resolve(game, reference)
        if path is None:
            return QIcon()
        if path not in self.cache:
            reader = QImageReader(str(path))
            size = reader.size()
            if size.isValid() and max(size.width(), size.height()) > 128:
                size.scale(QSize(128, 128), Qt.AspectRatioMode.KeepAspectRatio)
                reader.setScaledSize(size)
            image = reader.read()
            self.cache[path] = QIcon(QPixmap.fromImage(image)) if not image.isNull() else QIcon()
        return self.cache[path]
