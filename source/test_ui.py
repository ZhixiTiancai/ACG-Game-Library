import json
import tempfile
import sys
from pathlib import Path
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QMenu
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage, QColor, QPainter
from PySide6.QtTest import QTest

from acg_core import Settings, inspect_installation
from main import Window, STYLE
from test_library import archive
from test_core import fixture
from library_store import UNCATEGORIZED
from appearance import THEMES, theme_palette
from library_ui import category_sort_key, Photo, CategoryPickerDialog, CategoryIconDialog
from updater import Release


class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setStyle('Fusion'); cls.app.setStyleSheet(STYLE)

    def test_category_icon_selection_and_sharing_sync_both_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings(root)
            local_icons = root / 'test-icons'
            settings.values['category_icon_source'] = str(local_icons)
            image = QImage(80, 80, QImage.Format.Format_RGB32)
            image.fill(QColor('#cb4350'))
            for game, name in [('SRMI', '演示'), ('ZZMI', '别的游戏')]:
                folder = local_icons / game / '头像'
                folder.mkdir(parents=True)
                self.assertTrue(image.save(str(folder / f'{name}__1.png')))

            w = Window(settings, scan=False)
            view = w.library_view
            category = w.store.add_category('SRMI', '测试分类')
            mod = w.store.import_zip('SRMI', archive(root / 'mod.zip'))
            view.refresh()
            w.show()
            self.app.processEvents()

            card = view.category_buttons[category['id']]
            card.customContextMenuRequested.emit(card.rect().center())
            menu = self.app.activePopupWidget()
            next(action for action in menu.actions() if action.text() == '选择图标…').trigger()
            menu.close()
            dialog = view.findChild(CategoryIconDialog)
            QTest.qWait(60)
            self.assertEqual(dialog.grid.count(), 1)
            item = dialog.grid.item(0)
            self.assertEqual(item.text(), '演示')
            QTest.mouseClick(dialog.grid.viewport(), Qt.MouseButton.LeftButton,
                             pos=dialog.grid.visualItemRect(item).center())
            self.assertFalse(dialog.isVisible())
            self.assertEqual(w.store.categories('SRMI')[1]['icon'], '头像/演示__1.png')
            self.assertEqual(len(w.store.categories('ZZMI')), 1)
            card = view.category_buttons[category['id']]
            self.assertTrue(any(label.pixmap() and not label.pixmap().isNull()
                                for label in card.findChildren(QLabel)))

            w.show_detail(mod['id'])
            w.detail.category_button.click()
            picker = w.detail.findChild(CategoryPickerDialog)
            chosen = next(picker.grid.item(i) for i in range(picker.grid.count())
                          if picker.grid.item(i).text() == '测试分类')
            self.assertEqual(chosen.icon().pixmap(32, 32).toImage().pixelColor(16, 16).name(), '#cb4350')
            picker.reject()
            sharing = root / 'share.json'
            w.store.set_category_icon('SRMI', UNCATEGORIZED, '头像/演示__1.png')
            w.store.add_category('SRMI', '第二分类')
            new_category = w.store.add_category('SRMI', '第三分类')
            w.store.set_category_icon('SRMI', new_category['id'], '头像/演示__1.png')
            with patch('main.QFileDialog.getSaveFileName', return_value=(str(sharing), '')):
                w.export_categories()
            document = json.loads(sharing.read_text(encoding='utf8'))
            self.assertEqual(set(document), {'format', 'version', 'categories', 'icons'})
            self.assertEqual(set(document['icons']['SRMI']), {'未分类', '测试分类', '第三分类'})
            self.assertNotIn('演示__1.png', sharing.read_text(encoding='utf8'))

            receiver_settings = Settings(root / 'fresh')
            receiver = Window(receiver_settings, scan=False)
            existing = receiver.store.add_category('SRMI', '测试分类')
            keep = receiver.store.add_category('SRMI', '第三分类')
            receiver.store.set_category_icon('SRMI', keep['id'], '头像/已有图标.png')
            with patch('main.QFileDialog.getOpenFileName', return_value=(str(sharing), '')):
                receiver.import_categories()
            categories = receiver.store.categories('SRMI')
            self.assertEqual([cat['name'] for cat in categories], ['未分类', '测试分类', '第三分类', '第二分类'])
            self.assertEqual(categories[1]['id'], existing['id'])
            self.assertEqual(categories[0]['icon'], categories[1]['icon'])
            self.assertEqual(categories[2]['icon'], '头像/已有图标.png')
            self.assertEqual(receiver.store.mods('SRMI'), [])
            self.assertEqual(receiver.store.import_categories(sharing), (0, 0, 3))
            receiver.close()
            receiver = Window(receiver_settings, scan=False)
            icon = receiver.category_icons.icon('SRMI', receiver.store.categories('SRMI')[1]['icon'])
            self.assertEqual(icon.pixmap(32, 32).toImage().pixelColor(16, 16).name(), '#cb4350')
            card = receiver.library_view.category_buttons[existing['id']]
            self.assertTrue(any(label.pixmap() and not label.pixmap().isNull()
                                for label in card.findChildren(QLabel)))
            receiver.close()

            reloaded = type(w.store)(w.store.base)
            self.assertEqual(reloaded.categories('SRMI')[1]['icon'], '头像/演示__1.png')
            view.reset_category_icon('SRMI', category['id'])
            self.assertNotIn('icon', w.store.categories('SRMI')[1])
            w.close()

    def test_global_preview_blur_renders_in_list_and_detail_and_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            w = Window(Settings(root), scan=False)
            original = root / 'stripes.png'
            stripes = QImage(180, 240, QImage.Format.Format_RGB32)
            stripes.fill(Qt.GlobalColor.black)
            painter = QPainter(stripes)
            for left in range(0, 180, 36):
                painter.fillRect(left, 0, 18, 240, QColor('white'))
            painter.end()
            self.assertTrue(stripes.save(str(original)))
            sample = archive(root / 'sample.zip')
            mods = {}
            for game in ['SRMI', 'ZZMI']:
                mod_id = w.store.import_zip(game, sample)['id']
                w.store.set_preview(game, mod_id, original)
                mods[game] = mod_id
            w.library_view.refresh()
            w.show()
            self.app.processEvents()

            def lightness_span(photo):
                image = photo.grab().toImage()
                levels = [image.pixelColor(x, image.height() // 2).lightness()
                          for x in range(image.width() // 4, image.width() * 3 // 4)]
                return max(levels) - min(levels)

            card = w.library_view.mod_buttons[mods['SRMI']].findChild(Photo)
            self.assertGreater(lightness_span(card), 200)
            w.navigate(1)
            w.preview_visibility.click()
            w.navigate(0)
            self.assertLess(lightness_span(card), 35)
            w.show_detail(mods['SRMI'])
            self.app.processEvents()
            self.assertLess(lightness_span(w.detail.photo), 35)
            w.select_game('ZZMI')
            other_card = w.library_view.mod_buttons[mods['ZZMI']].findChild(Photo)
            self.assertLess(lightness_span(other_card), 35)
            w.close()

            reopened = Window(Settings(root), scan=False)
            reopened.show()
            self.app.processEvents()
            self.assertFalse(reopened.preview_visibility.isChecked())
            card = reopened.library_view.mod_buttons[mods['ZZMI']].findChild(Photo)
            self.assertLess(lightness_span(card), 35)
            reopened.preview_visibility.click()
            self.assertGreater(lightness_span(card), 200)
            reopened.close()

    def test_category_sharing_buttons_and_context_menu(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            w = Window(Settings(root), scan=False)
            view = w.library_view
            category_id = w.store.add_category('SRMI', '原名称')['id']
            view.refresh()
            w.show()
            w.navigate(1)
            sharing_file = root / '分类.json'
            with patch('main.QFileDialog.getSaveFileName', return_value=(str(sharing_file), '')):
                w.category_export_button.click()
            self.assertTrue(sharing_file.is_file())
            w.navigate(0)
            view.select_category(category_id)
            view.category_buttons[category_id].customContextMenuRequested.emit(QPoint(10, 10))
            menu = self.app.activePopupWidget()
            self.assertIsInstance(menu, QMenu)
            with patch('library_ui.QInputDialog.getText', return_value=('改名后', True)):
                menu.actions()[0].trigger()
            menu.close()
            self.assertEqual(view.category_title.text(), '改名后')
            view.category_buttons[category_id].customContextMenuRequested.emit(QPoint(10, 10))
            menu = self.app.activePopupWidget()
            self.assertIsInstance(menu, QMenu)
            with patch('library_ui.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes):
                menu.actions()[1].trigger()
            menu.close()
            self.assertNotIn(category_id, view.category_buttons)
            self.assertEqual(view.category, UNCATEGORIZED)
            w.navigate(1)
            with patch('main.QFileDialog.getOpenFileName', return_value=(str(sharing_file), '')):
                w.category_import_button.click()
            self.assertEqual([cat['name'] for cat in w.store.categories('SRMI')], ['未分类', '原名称'])
            self.assertEqual(len(view.category_buttons), 2)
            w.close()

    def test_update_panel_check_download_and_install_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); w=Window(Settings(root),scan=False); w.show(); w.navigate(1)
            panel=w.update_panel
            def finished():
                for _ in range(100):
                    QTest.qWait(20)
                    if not panel.busy(): break
                self.app.processEvents(); self.assertFalse(panel.busy())
            with patch('update_ui.check_latest',return_value=None):
                panel.start_check(); finished()
            self.assertIn('暂未发布',panel.status.text()); self.assertFalse(panel.action_button.isEnabled())
            release=Release('9.0.0','https://github.com/ZhixiTiancai/ACG-Game-Library/releases/tag/v9.0.0','test.zip','',100,'a'*64,'','测试发行说明')
            with patch('update_ui.check_latest',return_value=release):
                QTest.mouseClick(panel.check_button,Qt.MouseButton.LeftButton); finished()
            self.assertTrue(panel.action_button.isEnabled()); self.assertIn('9.0.0',panel.status.text())
            self.assertEqual(panel.notes.text(),'测试发行说明')
            plan=root/'install-plan.json'; plan.write_text('{}')
            with patch('update_ui.download_release',return_value=plan):
                QTest.mouseClick(panel.action_button,Qt.MouseButton.LeftButton); finished()
            self.assertEqual(panel.action_button.text(),'安装并重启')
            self.assertEqual(panel.progress.value(),100)
            with patch.object(sys,'frozen',True,create=True), patch('update_ui.launch_installer') as install:
                QTest.mouseClick(panel.action_button,Qt.MouseButton.LeftButton)
                install.assert_called_once_with(plan)
            self.assertFalse(w.isVisible()); self.app.processEvents()

    def test_symbol_then_latin_then_han_category_sort(self):
        names = ['知更鸟','Alpha','三月七','UI','! 特别','[置顶]','NPC','beta']
        categories = [{'id':str(index),'name':name} for index,name in enumerate(names)]
        categories.append({'id':UNCATEGORIZED,'name':'未分类'})
        ordered = [cat['name'] for cat in sorted(categories,key=category_sort_key)]
        self.assertEqual(ordered,['未分类','! 特别','[置顶]','Alpha','beta','NPC','UI','三月七','知更鸟'])

    def test_theme_controls_background_transparency_and_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); w=Window(Settings(root),scan=False); w.show(); w.navigate(1); self.app.processEvents()
            backgrounds = []
            for key,(_,accent,_) in THEMES.items():
                QTest.mouseClick(w.theme_buttons[key],Qt.MouseButton.LeftButton); self.app.processEvents()
                self.assertEqual(w.settings.values['theme_color'],key)
                self.assertTrue(w.theme_buttons[key].isChecked())
                self.assertIn(accent,w.styleSheet())
                sample = w.library_view.refresh_button.grab().toImage().pixelColor(10,w.library_view.refresh_button.height()//2)
                self.assertEqual(sample.name(),accent)
                # This blank page margin must change with the full theme too.
                base = w.background_surface.grab().toImage().pixelColor(230,18)
                self.assertEqual(base.name(),theme_palette(key)['background'])
                backgrounds.append(base.name())
                if key == 'white': self.assertGreater(base.lightness(),230)
                if key == 'black': self.assertLess(base.lightness(),25)
            self.assertEqual(len(set(backgrounds)),7)
            w.set_theme_color('blue')
            image=QImage(700,400,QImage.Format.Format_RGB32); image.fill(QColor('#d8ac7a'))
            original=root/'original.png'; image.save(str(original)); original_bytes=original.read_bytes()
            self.assertTrue(w.set_background_file(original))
            copy=Path(w.settings.values['background_path'])
            self.assertNotEqual(copy,original); self.assertTrue(copy.is_file())
            self.assertEqual(original.read_bytes(),original_bytes)
            self.assertEqual(w.settings.values['theme_transparency'],40)
            self.assertFalse(w.background_surface.image.isNull())
            w.transparency_slider.setValue(75); QTest.qWait(200)
            self.assertEqual(w.background_surface.transparency,75)
            self.assertEqual(Settings(root).values['theme_transparency'],75)
            before=w.background_surface.grab().toImage().pixelColor(230,18)
            w.transparency_slider.setValue(0); QTest.qWait(200)
            opaque=w.background_surface.grab().toImage().pixelColor(230,18)
            self.assertGreater(before.lightness(),opaque.lightness())
            bad=root/'bad.png'; bad.write_bytes(b'bad image')
            self.assertFalse(w.set_background_file(bad)); self.assertEqual(w.settings.values['background_path'],str(copy))
            self.assertTrue(w.set_background_file(original)); replacement=Path(w.settings.values['background_path'])
            self.assertFalse(copy.exists()); self.assertTrue(replacement.exists())
            w.transparency_slider.setValue(55); w.close(); self.app.processEvents()
            restored=Window(Settings(root),scan=False)
            self.assertEqual(restored.settings.values['theme_color'],'blue')
            self.assertEqual(restored.background_surface.transparency,55)
            self.assertFalse(restored.background_surface.image.isNull())
            restored.clear_background()
            self.assertTrue(restored.background_surface.image.isNull()); self.assertFalse(replacement.exists())
            self.assertTrue(original.exists()); restored.close(); self.app.processEvents()

    def test_vertical_categories_pinyin_search_and_independent_mod_grid(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Window(Settings(Path(tmp)), scan=False); view = w.library_view
            named = {}
            for name in ['知更鸟', 'UI', '三月七', 'Saber', 'NPC']:
                named[name] = w.store.add_category('SRMI', name)['id']
            for index in range(20): w.store.add_category('SRMI', f'Z 分类 {index:02}')
            data = w.store.load('SRMI')
            for index in range(30):
                data['mods'].append({'id':f'test{index}', 'name':f'MOD {index}', 'folder':f'Mods/Test{index}',
                    'category_id':UNCATEGORIZED, 'favorite':False, 'preview':'', 'deployment':None})
            w.store.save('SRMI'); view.refresh(); w.show(); QTest.qWait(150)
            # Check Chinese/Latin order directly without the extra scrolling fixtures.
            order = [key for key in view.category_buttons if key == UNCATEGORIZED or key in named.values()]
            self.assertEqual(order, [UNCATEGORIZED,named['NPC'],named['Saber'],named['UI'],named['三月七'],named['知更鸟']])
            buttons = list(view.category_buttons.values())
            self.assertTrue(all(a.x() == b.x() and a.y() < b.y() for a,b in zip(buttons,buttons[1:])))
            self.assertGreater(view.categories_scroll.verticalScrollBar().maximum(), 0)
            mod_scroll = view.mod_scroll.verticalScrollBar().value()
            view.categories_scroll.verticalScrollBar().setValue(200); self.app.processEvents()
            self.assertEqual(view.mod_scroll.verticalScrollBar().value(), mod_scroll)
            view.category_search.setText('zgn'); self.app.processEvents()
            self.assertEqual(list(view.category_buttons), [named['知更鸟']])
            self.assertEqual(len(view.mod_buttons), 30)
            QTest.mouseClick(view.category_buttons[named['知更鸟']],Qt.MouseButton.LeftButton)
            self.assertEqual(view.category, named['知更鸟']); self.assertEqual(len(view.mod_buttons), 0)
            self.app.processEvents(); self.assertGreater(view.category_title.width(),100)
            view.category_search.setText('no such category'); self.app.processEvents()
            self.assertEqual(view.category_buttons, {})
            self.assertEqual(view.category, named['知更鸟'])
            view.category_search.clear(); view.select_category(UNCATEGORIZED)
            for width, expected in [(1120,2),(1320,3)]:
                w.resize(width,860); QTest.qWait(180)
                self.assertEqual(view.columns,expected)
                for button in view.mod_buttons.values():
                    card=button.parentWidget()
                    self.assertGreaterEqual(card.x(),0)
                    self.assertLessEqual(card.x()+card.width(),view.mod_scroll.viewport().width())
                self.assertEqual(view.mod_scroll.horizontalScrollBar().maximum(),0)
            w.close(); self.app.processEvents()

    def test_refresh_button_discovers_and_reloads_cover_and_startup_scans(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); settings = Settings(root)
            folder = Path(settings.values['library_root'])/'SRMI'/'Mods'/'手动模组'
            folder.mkdir(parents=True); (folder/'model.ini').write_text('[Constants]')
            w = Window(settings, scan=False); w.show(); self.app.processEvents()
            self.assertEqual(len(w.store.mods('SRMI')), 1)
            mod = w.store.mods('SRMI')[0]
            image = QImage(90,120,QImage.Format.Format_RGB32); image.fill(QColor('red')); image.save(str(folder/'preview.jpg'))
            QTest.mouseClick(w.library_view.refresh_button, Qt.MouseButton.LeftButton); self.app.processEvents()
            photo = w.library_view.mod_buttons[mod['id']].findChild(__import__('library_ui').Photo)
            self.assertGreater(photo.original.toImage().pixelColor(0,0).red(), 245)
            image.fill(QColor('blue')); image.save(str(folder/'preview.jpg'))
            QTest.mouseClick(w.library_view.refresh_button, Qt.MouseButton.LeftButton); self.app.processEvents()
            photo = w.library_view.mod_buttons[mod['id']].findChild(__import__('library_ui').Photo)
            self.assertGreater(photo.original.toImage().pixelColor(0,0).blue(), 245)
            # Footer launch stays at the bottom right, independently of the page.
            point = w.launch_button.mapTo(w, w.launch_button.rect().center())
            refresh_point = w.library_view.refresh_button.mapTo(w, w.library_view.refresh_button.rect().center())
            self.assertGreater(point.x(), w.width()-160); self.assertGreater(point.y(), w.height()-65)
            self.assertLess(refresh_point.y(), 150)
            w.close(); self.app.processEvents()

    def test_category_detail_round_trip_and_game_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); w = Window(Settings(root), scan=False)
            record = w.store.import_zip('SRMI', archive(root/'sample.zip'))
            w.library_view.refresh(); w.show(); self.app.processEvents()
            QTest.mouseClick(w.library_view.mod_buttons[record['id']], Qt.MouseButton.LeftButton)
            self.assertEqual(w.stack.currentIndex(), 2)
            w.detail.name.setText('知更鸟 · 测试名称'); QTest.mouseClick(w.detail.save_name_button, Qt.MouseButton.LeftButton)
            QTest.mouseClick(w.detail.favorite, Qt.MouseButton.LeftButton)
            category = w.store.add_category('SRMI', '角色测试')
            w.detail.show_mod('SRMI', record['id'])
            QTest.mouseClick(w.detail.category_button, Qt.MouseButton.LeftButton)
            dialog = w.detail.findChild(CategoryPickerDialog)
            self.assertTrue(dialog.isVisible())
            dialog.search.setText('角色测试')
            QTest.keyClick(dialog.search, Qt.Key.Key_Return)
            self.assertFalse(dialog.isVisible())
            self.assertIn('角色测试', w.detail.category_button.text())
            image = QImage(500, 300, QImage.Format.Format_RGB32); image.fill(QColor('#a29acb')); image_path=root/'test.png'; image.save(str(image_path))
            w.detail.set_preview_file(image_path)
            self.assertFalse(w.detail.photo.original.isNull())
            w.back_to_category()
            self.assertEqual(w.library_view.category, UNCATEGORIZED)
            self.assertNotIn(record['id'], w.library_view.mod_buttons)
            stored = w.store.get('SRMI', record['id'])
            self.assertEqual(stored['category_id'], category['id'])
            self.assertTrue(stored['favorite']); self.assertEqual(stored['name'], '知更鸟 · 测试名称')
            QTest.mouseClick(w.game_buttons['EFMI'], Qt.MouseButton.LeftButton)
            self.assertEqual(w.game, 'EFMI'); self.assertEqual(w.library_view.game, 'EFMI')
            self.assertEqual(w.store.mods('EFMI'), [])
            QTest.mouseClick(w.game_buttons['SRMI'], Qt.MouseButton.LeftButton)
            self.assertEqual(w.game, 'SRMI')
            self.assertFalse(w.game_buttons['SRMI'].icon().isNull())
            fixture(root / 'XXMI')
            w.settings.values['xxmi_root'] = str(root / 'XXMI')
            w.installation = inspect_installation(root / 'XXMI')
            for game in ['SRMI', 'ZZMI', 'EFMI']:
                w.select_game(game)
                with patch('main.open_xxmi') as launcher:
                    QTest.mouseClick(w.launch_button, Qt.MouseButton.LeftButton)
                    launcher.assert_called_once_with(w.installation, game)
            w.select_game('SRMI');w.library_view.category = category['id'];w.library_view.refresh()
            QTest.mouseClick(w.library_view.use_buttons[record['id']], Qt.MouseButton.LeftButton)
            self.assertEqual(w.stack.currentIndex(),0)
            self.assertTrue(w.store.is_enabled('SRMI',record['id']))
            self.assertEqual(w.library_view.use_buttons[record['id']].text(),'停用')
            photo=w.library_view.mod_buttons[record['id']].findChild(__import__('library_ui').Photo)
            self.assertEqual((photo.width(),photo.height()),(210,280))
            self.app.processEvents()
            self.assertGreaterEqual(w.library_view.mod_buttons[record['id']].height(),326)
            card = w.library_view.mod_buttons[record['id']].parentWidget()
            viewport = w.library_view.mod_scroll.viewport()
            self.assertLessEqual(card.mapTo(viewport,card.rect().bottomRight()).y(), viewport.height())
            QTest.mouseClick(w.library_view.use_buttons[record['id']], Qt.MouseButton.LeftButton)
            self.assertFalse(w.store.is_enabled('SRMI',record['id']))
            w.close(); self.app.processEvents()

    def test_reclassifying_from_a_scrolled_filtered_list_preserves_position(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            w = Window(Settings(root), scan=False)
            sample = archive(root / 'sample.zip')
            records = [w.store.import_zip('SRMI', sample) for _ in range(18)]
            for record in records:
                w.store.update('SRMI', record['id'], favorite=True)
            target = w.store.add_category('SRMI', '角色测试')
            for index in range(40):
                w.store.add_category('SRMI', f'分类 {index:02}')
            w.store.add_category('ZZMI', '角色测试异游戏')
            view = w.library_view
            view.search.setText(records[0]['name'])
            view.category_search.setText('未分类')
            view.set_favorites(True)
            w.show()
            QTest.qWait(100)
            scroll = view.mod_scroll.verticalScrollBar()
            scroll.setValue(500)
            self.assertEqual(scroll.value(), 500)
            moved = records[4]['id']
            w.show_detail(moved)
            QTest.mouseClick(w.detail.category_button, Qt.MouseButton.LeftButton)
            dialog = w.detail.findChild(CategoryPickerDialog)
            QTest.qWait(80)
            self.assertEqual(dialog.grid.count(), 42)
            self.assertGreater(dialog.grid.verticalScrollBar().maximum(), 0)
            first = dialog.grid.visualItemRect(dialog.grid.item(0))
            second = dialog.grid.visualItemRect(dialog.grid.item(1))
            self.assertGreater(second.x(), first.x())
            self.assertEqual(first.y(), second.y())
            dialog.search.setText('jscs')
            QTest.qWait(80)
            hits = [dialog.grid.item(row) for row in range(dialog.grid.count()) if not dialog.grid.isRowHidden(row)]
            self.assertEqual([item.text() for item in hits], ['角色测试'])
            pos = dialog.grid.visualItemRect(hits[0]).center()
            with patch.object(w.store, 'save', side_effect=OSError('disk full')):
                QTest.mouseClick(dialog.grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
                self.assertTrue(dialog.isVisible())
                self.assertIn('未能保存分类', dialog.status.text())
                self.assertEqual(w.store.get('SRMI', moved)['category_id'], UNCATEGORIZED)
            QTest.mouseClick(dialog.grid.viewport(), Qt.MouseButton.LeftButton, pos=pos)
            self.assertFalse(dialog.isVisible())
            self.assertEqual(w.store.get('SRMI', moved)['category_id'], target['id'])
            w.back_to_category()
            QTest.qWait(100)
            self.assertEqual(view.category, UNCATEGORIZED)
            self.assertEqual(view.search.text(), records[0]['name'])
            self.assertEqual(view.category_search.text(), '未分类')
            self.assertTrue(view.only_favorites)
            self.assertNotIn(moved, view.mod_buttons)
            self.assertEqual(len(view.mod_buttons), 17)
            self.assertEqual(scroll.value(), 500)
            w.close()


if __name__ == '__main__': unittest.main(verbosity=2)
