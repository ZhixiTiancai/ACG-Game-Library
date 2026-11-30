from pathlib import Path
from math import exp
from PySide6.QtCore import QSize, QRect, Qt
from PySide6.QtGui import QImageReader, QImage, QPainter, QColor


def soft_preview(source: QImage) -> QImage:
    """Blur the visible portrait on a small canvas before scaling it for display."""
    width, height = source.width(), source.height()
    if width * 4 > height * 3:
        crop_width = max(1, height * 3 // 4)
        source = source.copy((width - crop_width) // 2, 0, crop_width, height)
    else:
        crop_height = max(1, width * 4 // 3)
        source = source.copy(0, (height - crop_height) // 2, width, crop_height)
    width, height = 18, 24
    miniature = source.scaled(width, height, Qt.AspectRatioMode.IgnoreAspectRatio,
                              Qt.TransformationMode.SmoothTransformation)
    miniature = miniature.convertToFormat(QImage.Format.Format_RGBA8888_Premultiplied)
    # A separable Gaussian gives smooth transitions even on the detail page.
    radius = 8
    weights = [exp(-offset ** 2 / 18) for offset in range(-radius, radius + 1)]
    total = sum(weights)
    weights = [weight / total for weight in weights]
    pixels = miniature.bits()
    horizontal = bytearray(len(pixels))
    output = QImage(width, height, miniature.format())
    blurred = output.bits()
    stride = miniature.bytesPerLine()
    for y in range(height):
        for x in range(width):
            start = y * stride + x * 4
            neighbors = [y * stride + 4 * min(width - 1, max(0, x + offset))
                         for offset in range(-radius, radius + 1)]
            for channel in range(4):
                horizontal[start + channel] = round(sum(
                    pixels[neighbor + channel] * weight for neighbor, weight in zip(neighbors, weights)
                ))
    for y in range(height):
        rows = [stride * min(height - 1, max(0, y + offset))
                for offset in range(-radius, radius + 1)]
        for byte in range(stride):
            blurred[y * stride + byte] = round(sum(
                horizontal[row + byte] * weight for row, weight in zip(rows, weights)
            ))
    return output


def save_portrait(source: Path, destination: Path):
    """Apply EXIF orientation and center-crop to a 900x1200 portrait."""
    if source.stat().st_size > 40 * 1024**2:
        raise ValueError('请选择小于 40 MB 的图片。')
    reader = QImageReader(str(source)); reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid():
        size.scale(QSize(3000, 3000), Qt.AspectRatioMode.KeepAspectRatio)
        reader.setScaledSize(size)
    image = reader.read()
    if image.isNull():
        raise ValueError('图片无法读取，请选择 PNG、JPEG、WebP 或 BMP。')
    width, height = image.width(), image.height()
    if width * 4 > height * 3:
        crop_w, crop_h = max(1, height * 3 // 4), height
    else:
        crop_w, crop_h = width, max(1, width * 4 // 3)
    image = image.copy(QRect((width - crop_w) // 2, (height - crop_h) // 2, crop_w, crop_h))
    image = image.scaled(900, 1200, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.suffix.casefold() in {'.jpg', '.jpeg'}:
        canvas = QImage(900, 1200, QImage.Format.Format_RGB32)
        canvas.fill(QColor('#131722'))
        painter = QPainter(canvas); painter.drawImage(0, 0, image); painter.end()
        image = canvas
    if not image.save(str(destination), 'JPEG' if destination.suffix.casefold() in {'.jpg', '.jpeg'} else 'PNG', 95):
        raise OSError('无法保存裁剪后的预览图。')
