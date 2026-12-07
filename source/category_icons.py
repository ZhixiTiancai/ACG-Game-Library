"""Resolve category icons supplied by a local catalog."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QImageReader, QPixmap


IMAGE_TYPES = {'.png', '.webp', '.jpg', '.jpeg'}


class CategoryIcons:
    def __init__(self, location=''):
        self.root = Path(location) if location else None
        self.cache = {}

    def resolve(self, game, reference):
        if self.root is None or not reference:
            return None
        relative = Path(reference)
        if relative.is_absolute() or relative.drive or len(relative.parts) != 2 or '..' in relative.parts:
            return None
        if relative.suffix.casefold() not in IMAGE_TYPES:
            return None
        try:
            base = (self.root / game).resolve()
            path = (base / relative).resolve()
            if path.is_relative_to(base) and path.is_file():
                return path
        except (OSError, RuntimeError, ValueError):
            pass
        return None

    def entries(self, game):
        if self.root is None:
            return []
        base = self.root / game
        return [
            (path.relative_to(base).as_posix(), path.stem.split('__', 1)[0], path.parent.name)
            for path in sorted(base.glob('*/*'))
            if path.suffix.casefold() in IMAGE_TYPES and self.resolve(game, path.relative_to(base).as_posix())
        ]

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
