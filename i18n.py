# SPDX-FileCopyrightText: MyScreenDraw contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Startup locale selection and the complete UI string table.

设计约定
--------
1. **界面上出现的每一个字符串都必须在这里登记**，代码里不允许硬编码文案。
   界面文案的 key 完整性与 8 语言齐全性由 `tests/test_i18n_and_telemetry.py` 保证
   （各语言 key 集合一致、值非空）；「所有面向用户的字符串走 tr()」这一约定
   由代码审查保证（Qt 内建对话框按钮等系统文案由 Qt 自身翻译）。
2. `_BASE` 的每个值是一个 8 元组，顺序固定为 `_LANGS`：
   zh, en, fr, es, de, ru, ko, ja。
   模块导入时会校验长度，写少一项就会立刻抛错，而不是在界面上显示成 key。
3. 带占位符的文案用 `trf(key, **kwargs)` 取用，内部是 `str.format`，
   缺参数时回退到原始模板而不是崩溃——课堂上宁可显示得难看，也不能弹异常。
"""
from __future__ import annotations

from PyQt6.QtCore import QLocale

_LANGS = ("zh", "en", "fr", "es", "de", "ru", "ko", "ja")

SUPPORTED = {
    QLocale.Language.Chinese: "zh",
    QLocale.Language.English: "en",
    QLocale.Language.French: "fr",
    QLocale.Language.Spanish: "es",
    QLocale.Language.German: "de",
    QLocale.Language.Russian: "ru",
    QLocale.Language.Korean: "ko",
    QLocale.Language.Japanese: "ja",
}

# 顺序：zh, en, fr, es, de, ru, ko, ja
_BASE = {
    'settings_palm_eraser': ('手掌擦', 'Palm eraser', 'Gomme à la paume', 'Borrador con la palma', 'Handflächenradierer', 'Ластик ладонью', '손바닥 지우개', '手のひら消しゴム'),
    'palm_enabled': ('启用手掌擦', 'Enable palm eraser', 'Activer la gomme à la paume', 'Activar borrado con la palma', 'Handflächenradierer aktivieren', 'Включить стирание ладонью', '손바닥 지우개 켜기', '手のひら消しゴムを有効にする'),
    'palm_hint': ('用手掌擦除笔迹，抬手后继续书写。仅支持提供接触面积的触摸屏。', 'Erase with your palm, then lift to continue writing. Requires a touchscreen that reports contact area.', 'Effacez avec la paume, puis levez-la pour écrire. L’écran tactile doit fournir la surface de contact.', 'Borre con la palma y levántela para seguir escribiendo. La pantalla debe informar del área de contacto.', 'Mit der Handfläche radieren, dann zum Weiterschreiben anheben. Der Touchscreen muss die Kontaktfläche melden.', 'Сотрите ладонью и поднимите её, чтобы продолжить писать. Экран должен сообщать площадь касания.', '손바닥으로 지우고 손을 떼면 다시 쓸 수 있습니다. 접촉 면적을 제공하는 터치스크린이 필요합니다.', '手のひらで消し、手を離すと書き続けられます。接触面積を取得できるタッチ画面が必要です。'),
    'palm_area': ('感应面积', 'Contact area', 'Surface de contact', 'Área de contacto', 'Kontaktfläche', 'Площадь касания', '접촉 면적', '接触面積'),
    'palm_area_small': ('小', 'Small', 'Petite', 'Pequeña', 'Klein', 'Малая', '작게', '小'),
    'palm_area_medium': ('中', 'Medium', 'Moyenne', 'Mediana', 'Mittel', 'Средняя', '중간', '中'),
    'palm_area_large': ('大', 'Large', 'Grande', 'Grande', 'Groß', 'Большая', '크게', '大'),
    'palm_area_hint': ('所需接触面积：选“小”更容易触发，选“大”可减少误触。', 'Required contact size: Small triggers more easily; Large reduces accidental erasing.', 'Surface requise : Petite facilite le déclenchement ; Grande limite les effacements involontaires.', 'Tamaño requerido: Pequeña se activa más fácilmente; Grande reduce borrados accidentales.', 'Erforderliche Fläche: Klein löst leichter aus; Groß verringert versehentliches Radieren.', 'Нужная площадь: малая облегчает включение, большая уменьшает случайное стирание.', '필요한 접촉 면적입니다. 작게는 쉽게 작동하고, 크게는 실수로 지우는 일을 줄입니다.', '必要な接触面積です。「小」は反応しやすく、「大」は誤消去を減らします。'),
    'palm_sensitivity': ('感应灵敏度', 'Sensitivity', 'Sensibilité', 'Sensibilidad', 'Empfindlichkeit', 'Чувствительность', '감도', '感度'),
    'palm_sensitivity_low': ('低', 'Low', 'Faible', 'Baja', 'Niedrig', 'Низкая', '낮게', '低'),
    'palm_sensitivity_medium': ('中', 'Medium', 'Moyenne', 'Media', 'Mittel', 'Средняя', '중간', '中'),
    'palm_sensitivity_high': ('高', 'High', 'Élevée', 'Alta', 'Hoch', 'Высокая', '높게', '高'),
    'palm_sensitivity_hint': ('选“高”会更快开始擦除，选“低”需要多停留一会。', 'High starts erasing sooner; Low requires a longer hold.', 'Élevée démarre plus vite ; Faible demande un appui plus long.', 'Alta comienza antes; Baja requiere mantener la palma más tiempo.', 'Hoch beginnt schneller; Niedrig erfordert längeres Auflegen.', 'Высокая начинает быстрее, низкая требует подержать ладонь дольше.', '높게는 더 빨리 지우기 시작하고, 낮게는 조금 더 오래 대야 합니다.', '「高」は早く消し始め、「低」は少し長く手を置く必要があります。'),
    'palm_preview': ('试擦区', 'Try erasing', 'Zone d’essai', 'Zona de prueba', 'Radieren ausprobieren', 'Пробное стирание', '지우기 체험', '消しゴムの試用'),
    'palm_preview_hint': ('先开启，再用手掌稍稍移动试擦。鼠标只能模拟擦除效果，不代表手掌识别成功；这里不会修改你的文档。', 'Enable first, then move your palm slightly to try. Mouse dragging only simulates erasing, not palm detection. Your document is unaffected.', 'Activez, puis bougez légèrement la paume. La souris simule l’effacement, pas la détection de paume. Votre document reste intact.', 'Active primero y mueva un poco la palma. El ratón solo simula el borrado, no detecta la palma. Su documento no cambia.', 'Aktivieren und die Handfläche leicht bewegen. Die Maus simuliert nur das Radieren, keine Handflächenerkennung. Ihr Dokument bleibt unverändert.', 'Включите и слегка двигайте ладонью. Мышь только имитирует стирание, а не проверяет распознавание ладони. Документ не меняется.', '먼저 켠 뒤 손바닥을 살짝 움직여 보세요. 마우스는 지우기 효과만 보여 주며 손바닥 인식을 확인하지 않습니다. 문서는 바뀌지 않습니다.', '有効にして手のひらを少し動かしてください。マウスは消去効果の模擬で、手のひら認識の確認にはなりません。文書には影響しません。'),
    'palm_restore': ('恢复示例笔迹', 'Restore sample ink', 'Rétablir les traits d’essai', 'Restaurar trazos de ejemplo', 'Beispielstriche wiederherstellen', 'Восстановить образец', '예제 필기 복원', 'サンプルの筆跡を戻す'),
    'palm_sparse': ('疏', 'Sparse', 'Espacés', 'Dispersos', 'Locker', 'Редко', '성김', '疎'),
    'palm_medium': ('中', 'Medium', 'Moyens', 'Medios', 'Mittel', 'Средне', '중간', '中'),
    'palm_dense': ('密', 'Dense', 'Serrés', 'Densos', 'Dicht', 'Густо', '촘촘함', '密'),
    'palm_disabled': ('手掌擦已关闭', 'Palm eraser is off', 'La gomme à la paume est désactivée', 'El borrado con la palma está desactivado', 'Handflächenradierer ist aus', 'Стирание ладонью выключено', '손바닥 지우개가 꺼져 있습니다', '手のひら消しゴムはオフです'),
    'palm_ready': ('请在试擦区放下手掌并稍稍移动', 'Place your palm here and move slightly', 'Posez la paume ici et bougez légèrement', 'Apoye aquí la palma y muévala un poco', 'Handfläche hier auflegen und leicht bewegen', 'Положите ладонь сюда и слегка двигайте', '이곳에 손바닥을 대고 살짝 움직이세요', 'ここに手のひらを置き、少し動かしてください'),
    'palm_wait': ('正在确认，请稍稍移动手掌', 'Confirming: move your palm slightly', 'Vérification : bougez légèrement la paume', 'Confirmando: mueva la palma un poco', 'Wird geprüft: Handfläche leicht bewegen', 'Проверка: слегка двигайте ладонью', '확인 중: 손바닥을 살짝 움직이세요', '確認中：手のひらを少し動かしてください'),
    'palm_erasing': ('已识别手掌，正在擦除', 'Palm detected: erasing', 'Paume détectée : effacement', 'Palma detectada: borrando', 'Handfläche erkannt: Radieren', 'Ладонь распознана: стирание', '손바닥 감지: 지우는 중', '手のひらを認識：消去中'),
    'palm_missing_area': ('未收到接触面积，此设备暂不能识别手掌', 'No contact area reported; palm detection is unavailable', 'Surface de contact indisponible ; détection de paume impossible', 'Sin datos del área de contacto; no se puede detectar la palma', 'Keine Kontaktfläche gemeldet; Handflächenerkennung nicht verfügbar', 'Нет данных о площади касания; распознавание ладони недоступно', '접촉 면적이 없어 손바닥을 인식할 수 없습니다', '接触面積を取得できないため、手のひらを認識できません'),
    'palm_conflict': ('多指或笔输入时暂停手掌擦，请抬手重试', 'Palm erasing paused for multiple contacts or pen input; lift and retry', 'Pause avec plusieurs doigts ou un stylet ; levez la main et réessayez', 'Pausa por varios dedos o un lápiz; levante la mano y reintente', 'Bei mehreren Kontakten oder Stifteingabe pausiert; Hand anheben und erneut versuchen', 'Пауза из-за нескольких касаний или пера; поднимите руку и повторите', '여러 손가락이나 펜 입력 중에는 멈춥니다. 손을 떼고 다시 해보세요', '複数の指やペン入力中は停止します。手を離してやり直してください'),
    'palm_small_contact': ('接触面积不足或本次触摸已结束，请抬手重试', 'Contact too small or sequence ended; lift and retry', 'Contact trop petit ou séquence terminée ; levez la main et réessayez', 'Contacto pequeño o secuencia finalizada; levante la mano y reintente', 'Kontakt zu klein oder Berührung beendet; Hand anheben und erneut versuchen', 'Касание слишком мало или закончено; поднимите руку и повторите', '접촉 면적이 작거나 터치가 끝났습니다. 손을 떼고 다시 해보세요', '接触面積が小さいか、この操作は終了しました。手を離してやり直してください'),
    'palm_simulation': ('鼠标模拟擦除（未验证手掌识别）', 'Mouse simulation (palm detection not tested)', 'Simulation à la souris (détection de paume non testée)', 'Simulación con ratón (detección de palma sin probar)', 'Maussimulation (Handflächenerkennung nicht geprüft)', 'Имитация мышью (распознавание ладони не проверено)', '마우스 모의 지우기 (손바닥 인식은 확인하지 않음)', 'マウスで模擬消去（手のひら認識は未確認）'),
    'palm_finished': ('本次试擦结束，可抬手后再次尝试', 'Trial finished; lift before trying again', 'Essai terminé ; levez la main avant de réessayer', 'Prueba terminada; levante la mano antes de reintentar', 'Versuch beendet; vor dem nächsten Versuch Hand anheben', 'Проба завершена; поднимите руку перед новой попыткой', '체험이 끝났습니다. 손을 뗀 뒤 다시 해보세요', '試用が終了しました。手を離してから再試行してください'),
    'settings_categories': ('设置分类', 'Settings categories', 'Catégories des réglages', 'Categorías de ajustes', 'Einstellungskategorien', 'Категории настроек', '설정 분류', '設定の分類'),
    'settings_sidebar_collapse': ('收起左侧菜单', 'Collapse sidebar', 'Replier le menu latéral', 'Contraer el menú lateral', 'Seitenleiste einklappen', 'Свернуть боковое меню', '왼쪽 메뉴 접기', 'サイドメニューを折りたたむ'),
    'settings_sidebar_expand': ('展开左侧菜单', 'Expand sidebar', 'Déplier le menu latéral', 'Expandir el menú lateral', 'Seitenleiste ausklappen', 'Развернуть боковое меню', '왼쪽 메뉴 펼치기', 'サイドメニューを展開'),
    'settings_group_interface': ('界面', 'Interface', 'Interface', 'Interfaz', 'Oberfläche', 'Интерфейс', '인터페이스', 'インターフェース'),
    'settings_group_writing': ('书写与工具', 'Writing & tools', 'Écriture et outils', 'Escritura y herramientas', 'Schreiben und Werkzeuge', 'Письмо и инструменты', '필기 및 도구', '筆記とツール'),
    'settings_group_classroom': ('课堂', 'Classroom', 'Classe', 'Aula', 'Unterricht', 'Урок', '수업', '授業'),
    'settings_group_system': ('系统与维护', 'System & maintenance', 'Système et maintenance', 'Sistema y mantenimiento', 'System und Wartung', 'Система и обслуживание', '시스템 및 유지 관리', 'システムと保守'),
    'settings_general': ('通用', 'General', 'Général', 'General', 'Allgemein', 'Общие', '일반', '全般'),
    'settings_pen_defaults': ('默认笔形', 'Pen defaults', 'Stylets par défaut', 'Plumas predeterminadas', 'Stiftvorgaben', 'Настройки перьев', '펜 기본값', 'ペンの既定値'),
    'settings_protection': ('软件保护', 'Software protection', 'Protection logicielle', 'Protección de software', 'Softwareschutz', 'Защита программ', '소프트웨어 보호', 'ソフトウェア保護'),
    'settings_handwriting': ('手写识别', 'Handwriting recognition', 'Reconnaissance manuscrite', 'Reconocimiento de escritura', 'Handschrifterkennung', 'Распознавание рукописи', '필기 인식', '手書き認識'),
    'settings_classisland': ('ClassIsland 联动', 'ClassIsland integration', 'Intégration ClassIsland', 'Integración ClassIsland', 'ClassIsland-Integration', 'Интеграция ClassIsland', 'ClassIsland 연동', 'ClassIsland 連携'),
    'settings_startup': ('启动', 'Startup', 'Démarrage', 'Inicio', 'Start', 'Запуск', '시작', '起動'),
    'settings_updates': ('更新', 'Updates', 'Mises à jour', 'Actualizaciones', 'Updates', 'Обновления', '업데이트', '更新'),
    'ppt_mouse': ('鼠标', 'Mouse', 'Souris', 'Ratón', 'Maus', 'Мышь', '마우스', 'マウス'),
    'ppt_more': ('更多', 'More', 'Plus', 'Más', 'Mehr', 'Ещё', '더 보기', 'その他'),
    'ppt_end': ('结束放映', 'End show', 'Terminer', 'Terminar', 'Beenden', 'Завершить', '쇼 종료', '上映終了'),
    'ppt_preview': ('预览', 'Preview', 'Aperçu', 'Vista previa', 'Vorschau', 'Просмотр', '미리 보기', 'プレビュー'),
    'ppt_slide': ('幻灯片', 'Slide', 'Diapositive', 'Diapositiva', 'Folie', 'Слайд', '슬라이드', 'スライド'),
    'ppt_presentations': ('PPT 演示', 'PPT presentations', 'Présentations PPT', 'Presentaciones PPT', 'PPT-Präsentationen', 'Презентации PPT', 'PPT 프레젠테이션', 'PPT プレゼンテーション'),
    'ppt_choose_target': ('选择放映', 'Choose show', 'Choisir un diaporama', 'Elegir presentación', 'Vorführung wählen', 'Выбрать показ', '쇼 선택', '上映を選択'),
    'ppt_return_board': ('返回白板', 'Return to board', 'Retour au tableau', 'Volver a la pizarra', 'Zur Tafel', 'К доске', '보드로 돌아가기', 'ボードに戻る'),
    'ppt_retry_save': ('重试保存批注', 'Retry saving ink', 'Réessayer d’enregistrer les annotations', 'Reintentar guardar anotaciones', 'Anmerkungen erneut speichern', 'Повторить сохранение заметок', '주석 저장 재시도', '注釈の保存を再試行'),
    'ppt_ink_retry_needed': ('批注保存或恢复未完成，请重试', 'Ink saving or recovery is incomplete; retry', 'Enregistrement ou récupération des annotations incomplet ; réessayez', 'El guardado o la recuperación de anotaciones no se completó; reintente', 'Speichern oder Wiederherstellen der Anmerkungen unvollständig; erneut versuchen', 'Сохранение или восстановление заметок не завершено; повторите попытку', '주석 저장 또는 복구가 완료되지 않았습니다. 다시 시도하세요', '注釈の保存または復旧が未完了です。再試行してください'),
    'ppt_unavailable': ('无法连接放映，请重新选择', 'Show unavailable; select again', 'Diaporama indisponible ; sélectionnez à nouveau', 'Presentación no disponible; seleccione otra vez', 'Vorführung nicht verfügbar; erneut wählen', 'Показ недоступен; выберите снова', '쇼에 연결할 수 없습니다. 다시 선택하세요', '上映に接続できません。再選択してください'),
    'ppt_ink_save_failed': ('批注暂未保存，已保留可恢复副本', 'Ink not saved; a recovery copy is retained', 'Annotations non enregistrées ; copie de récupération conservée', 'Anotaciones no guardadas; copia recuperable conservada', 'Tinte nicht gespeichert; Wiederherstellungskopie vorhanden', 'Заметки не сохранены; копия для восстановления оставлена', '주석을 저장하지 못했습니다. 복구 사본을 보관했습니다', '注釈は未保存です。復旧用コピーを保持しています'),

    'settings_document': ('项目与教学', 'Document & classroom', 'Document et classe', 'Documento y aula', 'Dokument und Unterricht', 'Документ и урок', '문서 및 수업', '文書と授業'),
    'preserve_original_images': ('保留原图', 'Keep original images', 'Conserver les images originales', 'Conservar imágenes originales', 'Originalbilder behalten', 'Сохранять исходные изображения', '원본 이미지 유지', '元の画像を保持'),
    'preserve_original_images_hint': ('擦除和清空保留原图；关闭后可调整图片。', 'Erase or clear annotations while keeping images. Turn off to edit images.', 'Effacez les annotations en conservant les images. Désactivez pour modifier les images.', 'Borra las anotaciones y conserva las imágenes. Desactiva para editar imágenes.', 'Beim Radieren und Leeren bleiben Bilder erhalten. Zum Bearbeiten ausschalten.', 'При стирании и очистке изображения остаются. Отключите для их изменения.', '지우기와 전체 지우기에서 이미지를 유지합니다. 이미지를 편집하려면 끄세요.', '消去や全消去でも画像を保持します。画像の編集時はオフにしてください。'),
    'autosave_interval': ('自动保存间隔', 'Autosave interval', 'Intervalle de sauvegarde', 'Intervalo de guardado', 'Autospeicherintervall', 'Интервал автосохранения', '자동 저장 간격', '自動保存の間隔'),
    'seconds_value': ('{value} 秒', '{value} seconds', '{value} secondes', '{value} segundos', '{value} Sekunden', '{value} секунд', '{value}초', '{value}秒'),
    'seconds_suffix': (' 秒', ' s', ' s', ' s', ' s', ' с', '초', '秒'),
    'custom_interval': ('自定义…', 'Custom…', 'Personnalisé…', 'Personalizado…', 'Benutzerdefiniert…', 'Другое…', '사용자 지정…', 'カスタム…'),
    'autosave_interval_hint': ('只保存修改后的内容；建议间隔至少 30 秒。', 'Saves changed content only. Use an interval of at least 30 seconds.', 'Enregistre uniquement les modifications. Intervalle conseillé : 30 s minimum.', 'Guarda solo los cambios. Se recomienda un intervalo de al menos 30 s.', 'Speichert nur Änderungen. Empfohlenes Intervall: mindestens 30 Sekunden.', 'Сохраняет только изменения. Рекомендуемый интервал — от 30 секунд.', '변경된 내용만 저장합니다. 간격은 30초 이상을 권장합니다.', '変更した内容のみ保存します。間隔は30秒以上を推奨します。'),
    'page_copy_placement': ('复制页面的插入位置', 'Insert duplicated page', 'Insérer la copie', 'Insertar página duplicada', 'Kopie einfügen', 'Куда вставить копию', '복제 페이지 삽입 위치', '複製ページの挿入位置'),
    'copy_after': ('原页后面（默认）', 'After source (default)', 'Après l’original (défaut)', 'Después del original (predeterminado)', 'Nach Original (Standard)', 'После исходной (по умолчанию)', '원본 뒤 (기본값)', '元ページの後（既定）'),
    'copy_before': ('原页前面', 'Before source', 'Avant l’original', 'Antes del original', 'Vor Original', 'Перед исходной', '원본 앞', '元ページの前'),
    'copy_first': ('最前面', 'At beginning', 'Au début', 'Al principio', 'Am Anfang', 'В начало', '맨 앞', '先頭'),
    'copy_last': ('最后面', 'At end', 'À la fin', 'Al final', 'Am Ende', 'В конец', '맨 뒤', '最後'),
    'annotation_monitor': ('批注显示器', 'Annotation display', 'Écran d’annotation', 'Pantalla de anotación', 'Anmerkungsbildschirm', 'Экран для рисования', '주석 모니터', '注釈用ディスプレイ'),
    'annotation_monitor_hint': ('可直接选择批注屏幕；断开后暂用主屏。', 'Choose the annotation display. Uses the main display if disconnected.', 'Choisissez l’écran d’annotation. L’écran principal sert de repli.', 'Elija la pantalla de anotación. Si se desconecta, se usa la principal.', 'Bildschirm für Anmerkungen wählen. Bei Trennung wird der Hauptbildschirm verwendet.', 'Выберите экран для рисования. При отключении используется основной.', '주석 화면을 선택합니다. 연결이 끊기면 기본 화면을 사용합니다.', '描画する画面を選択します。切断時はメイン画面を使います。'),
    'monitor_auto': ('跟随画布（自动）', 'Follow canvas (automatic)', 'Suivre le canevas (auto)', 'Seguir lienzo (automático)', 'Zeichenfläche folgen (Auto)', 'Следовать холсту (авто)', '캔버스 따라가기 (자동)', 'キャンバスに追従（自動）'),
    'monitor_label': ('{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}', '{index} · {name} · {width}×{height}'),
    'monitor_unavailable': ('已选屏幕未连接（暂用主屏）', 'Selected display disconnected (primary fallback)', 'Écran choisi déconnecté (principal)', 'Pantalla elegida desconectada (principal)', 'Ausgewählter Bildschirm getrennt (Hauptbildschirm)', 'Выбранный экран отключён (основной)', '선택한 모니터 연결 끊김 (주 모니터 사용)', '選択した画面は未接続（主画面を使用）'),
    'timer_alarm_volume': ('计时结束音量：{value}%', 'Timer alarm volume: {value}%', 'Volume de fin : {value}%', 'Volumen al finalizar: {value}%', 'Timer-Lautstärke: {value}%', 'Громкость таймера: {value}%', '타이머 종료 음량: {value}%', 'タイマー終了音量：{value}%'),
    'timer_volume_hint': ('0 为静音；仍受系统音量和静音设置影响。', '0 mutes the alarm. System volume and mute settings still apply.', '0 coupe l’alarme. Le volume et le mode muet du système s’appliquent.', '0 silencia la alarma. También se aplica el volumen y silencio del sistema.', '0 schaltet den Alarm stumm. Systemlautstärke und Stummschaltung gelten weiterhin.', '0 отключает звук. Громкость и отключение звука в системе также действуют.', '0은 무음입니다. 시스템 음량과 음소거 설정도 적용됩니다.', '0は消音です。システムの音量とミュート設定も適用されます。'),

    'copy_page': ('复制', 'Duplicate', 'Dupliquer', 'Duplicar', 'Duplizieren', 'Копировать', '복제', '複製'),
    'rename_page': ('重命名', 'Rename', 'Renommer', 'Renombrar', 'Umbenennen', 'Переименовать', '이름 변경', '名前の変更'),
    'page_name': ('页面名称（最多256字）', 'Page name (up to 256 characters)', 'Nom de page (256 caractères maximum)', 'Nombre (máximo 256 caracteres)', 'Seitenname (max. 256 Zeichen)', 'Имя страницы (до 256 знаков)', '페이지 이름 (최대 256자)', 'ページ名（最大256文字）'),
    'page_copy_name': ('{name}（副本）', '{name} (copy)', '{name} (copie)', '{name} (copia)', '{name} (Kopie)', '{name} (копия)', '{name} (복사본)', '{name}（コピー）'),
    'page_limit': ('最多支持 {count} 页，请先保存并新建项目。', 'A document supports up to {count} pages. Save before starting another project.', 'Un document accepte au maximum {count} pages. Enregistrez avant un autre projet.', 'Máximo {count} páginas. Guarde antes de iniciar otro proyecto.', 'Maximal {count} Seiten. Vor einem neuen Projekt speichern.', 'Не более {count} страниц. Сохраните проект.', '최대 {count}페이지입니다. 새 프로젝트 전에 저장하세요.', '最大{count}ページです。別のプロジェクトを始める前に保存してください。'),

    "unsaved_changes_prompt": ("当前项目有未保存的修改。是否先保存？选择不保存会丢弃这些修改。", "This project has unsaved changes. Save first? Discard will lose these changes.", "Ce projet contient des modifications non enregistrées. Enregistrer ? Ignorer les perdra.", "Hay cambios sin guardar. ¿Guardar primero? Descartar los perderá.", "Dieses Projekt enthält ungespeicherte Änderungen. Zuerst speichern? Verwerfen löscht sie.", "В проекте есть несохранённые изменения. Сохранить? Отказ от сохранения приведёт к их потере.", "저장하지 않은 변경 사항이 있습니다. 먼저 저장할까요? 버리면 변경 사항이 사라집니다.", "未保存の変更があります。先に保存しますか？破棄すると変更は失われます。"),
    "pen_options_reset": ("重置此笔参数", "Reset pen options", "Réinitialiser le stylo", "Restablecer pluma", "Stift zurücksetzen", "Сбросить параметры", "펜 설정 초기화", "ペン設定をリセット"),
    "pen_option_taper": ("起收锋长度: {value}%", "Taper length: {value}%", "Effilement : {value}%", "Afinado: {value}%", "Verjüngung: {value}%", "Сужение: {value}%", "끝 가늘기 길이: {value}%", "先細り長さ: {value}%"),
    "pen_option_pressure": ("压感强度: {value}%", "Pressure response: {value}%", "Pression : {value}%", "Presión: {value}%", "Druckstärke: {value}%", "Чувствительность: {value}%", "필압 반응: {value}%", "筆圧反応: {value}%"),
    "pen_option_nib_aspect": ("扁尖宽度: {value}%", "Flat nib width: {value}%", "Largeur de plume : {value}%", "Ancho de punta: {value}%", "Federbreite: {value}%", "Ширина пера: {value}%", "납작촉 너비: {value}%", "平筆の幅: {value}%"),
    "pen_option_density": ("颗粒覆盖率: {value}%", "Grain coverage: {value}%", "Densité du grain : {value}%", "Densidad: {value}%", "Körnungsdichte: {value}%", "Плотность зерна: {value}%", "입자 밀도: {value}%", "粒子密度: {value}%"),
    "pen_option_opacity": ("笔迹浓度: {value}%", "Ink opacity: {value}%", "Opacité : {value}%", "Opacidad: {value}%", "Deckkraft: {value}%", "Непрозрачность: {value}%", "잉크 불투명도: {value}%", "インク濃度: {value}%"),
    "pen_option_glow_size": ("光晕宽度: {value}%", "Glow width: {value}%", "Largeur du halo : {value}%", "Ancho del brillo: {value}%", "Leuchtbreite: {value}%", "Ширина свечения: {value}%", "광채 너비: {value}%", "発光幅: {value}%"),
    "pen_option_glow_strength": ("光晕强度: {value}%", "Glow strength: {value}%", "Intensité du halo : {value}%", "Intensidad: {value}%", "Leuchtstärke: {value}%", "Сила свечения: {value}%", "광채 강도: {value}%", "発光強度: {value}%"),
    "pen_option_dash_length": ("虚线段长 (1/10 笔宽): {value}", "Dash length (1/10 width): {value}", "Tiret (1/10 largeur) : {value}", "Trazo (1/10 ancho): {value}", "Strich (1/10 Breite): {value}", "Штрих (1/10 ширины): {value}", "점선 길이 (너비/10): {value}", "破線長 (幅/10): {value}"),
    "pen_option_dash_gap": ("虚线间隔 (1/10 笔宽): {value}", "Dash gap (1/10 width): {value}", "Espace (1/10 largeur) : {value}", "Espacio (1/10 ancho): {value}", "Lücke (1/10 Breite): {value}", "Пробел (1/10 ширины): {value}", "점선 간격 (너비/10): {value}", "破線間隔 (幅/10): {value}"),
    "pen_option_hue_speed": ("变色速度 (°/100px): {value}", "Hue speed (°/100px): {value}", "Vitesse (°/100px) : {value}", "Velocidad (°/100px): {value}", "Farbwechsel (°/100px): {value}", "Смена цвета (°/100px): {value}", "색 변화 속도 (°/100px): {value}", "変色速度 (°/100px): {value}"),
    "pen_option_saturation": ("颜色饱和度: {value}%", "Saturation: {value}%", "Saturation : {value}%", "Saturación: {value}%", "Sättigung: {value}%", "Насыщенность: {value}%", "채도: {value}%", "彩度: {value}%"),
    "pen_option_head_size": ("箭头大小: {value}", "Arrowhead size: {value}", "Taille de flèche : {value}", "Tamaño de punta: {value}", "Pfeilspitze: {value}", "Размер стрелки: {value}", "화살촉 크기: {value}", "矢じりサイズ: {value}"),
    "pen_option_head_angle": ("箭头张角 (单侧): {value}°", "Arrow half-angle: {value}°", "Demi-angle : {value}°", "Medio ángulo: {value}°", "Halbwinkel: {value}°", "Полуугол: {value}°", "화살촉 반각: {value}°", "矢じり半角: {value}°"),
    # ---------- 应用与主工具栏 ----------
    "app": ("教学批注", "Screen Annotation", "Annotation", "Anotación", "Bildschirmannotation", "Аннотация", "화면 주석", "画面注釈"),
    "pen": ("普通笔", "Pen", "Stylo", "Pluma", "Stift", "Перо", "펜", "ペン"),
    "marker": ("荧光笔", "Highlighter", "Surligneur", "Resaltador", "Textmarker", "Маркер", "형광펜", "蛍光ペン"),
    "laser": ("激光笔", "Laser", "Laser", "Láser", "Laser", "Лазер", "레이저", "レーザー"),
    "pen_fountain": ("钢笔", "Fountain pen", "Plume", "Pluma estilográfica", "Füller", "Перьевая ручка", "만년필", "万年筆"),
    "pen_brush": ("毛笔", "Brush", "Pinceau", "Pincel", "Pinsel", "Кисть", "붓", "筆"),
    "pen_calligraphy": ("书法笔", "Calligraphy", "Calligraphie", "Caligrafía", "Kalligrafie", "Каллиграфия", "캘리그래피", "カリグラフィー"),
    "pen_pencil": ("铅笔", "Pencil", "Crayon à papier", "Lápiz", "Bleistift", "Карандаш", "연필", "鉛筆"),
    "pen_crayon": ("蜡笔", "Crayon", "Craie grasse", "Crayón", "Wachsmalstift", "Восковой мелок", "크레용", "クレヨン"),
    "pen_chalk": ("粉笔", "Chalk", "Craie", "Tiza", "Kreide", "Мел", "분필", "チョーク"),
    "pen_neon": ("霓虹笔", "Neon", "Néon", "Neón", "Neon", "Неон", "네온", "ネオン"),
    "pen_dashed": ("虚线笔", "Dashed", "Pointillés", "Discontinuo", "Gestrichelt", "Пунктир", "점선", "破線"),
    "pen_rainbow": ("彩虹笔", "Rainbow", "Arc-en-ciel", "Arcoíris", "Regenbogen", "Радуга", "무지개", "レインボー"),
    "pen_arrow": ("箭头笔", "Arrow", "Flèche", "Flecha", "Pfeil", "Стрелка", "화살표", "矢印"),
    "nib_angle_value": ("笔尖角度: {value}°", "Nib angle: {value}°", "Angle de plume : {value}°", "Ángulo de plumilla: {value}°", "Federwinkel: {value}°", "Угол пера: {value}°", "펜촉 각도: {value}°", "ペン先の角度: {value}°"),
    "eraser": ("橡皮", "Eraser", "Gomme", "Borrador", "Radierer", "Ластик", "지우개", "消しゴム"),
    "select": ("框选", "Select", "Sélection", "Seleccionar", "Auswählen", "Выбор", "선택", "選択"),
    "text": ("文本框", "Text", "Texte", "Texto", "Text", "Текст", "텍스트", "テキスト"),
    "shape": ("图形", "Shapes", "Formes", "Formas", "Formen", "Фигуры", "도형", "図形"),
    "tools": ("工具", "Tools", "Outils", "Herramientas", "Werkzeuge", "Инструменты", "도구", "ツール"),
    "undo": ("撤销", "Undo", "Annuler", "Deshacer", "Rückgängig", "Отменить", "실행 취소", "元に戻す"),
    "redo": ("重做", "Redo", "Rétablir", "Rehacer", "Wiederholen", "Повторить", "다시 실행", "やり直す"),
    "clear": ("清屏", "Clear", "Effacer", "Borrar", "Löschen", "Очистить", "지우기", "クリア"),
    "annotate": ("批注", "Annotate", "Annoter", "Anotar", "Annotieren", "Аннотация", "주석", "注釈"),
    "mouse": ("鼠标", "Mouse", "Souris", "Ratón", "Maus", "Мышь", "마우스", "マウス"),
    "passthrough": ("鼠标", "Mouse", "Souris", "Ratón", "Maus", "Мышь", "마우스", "マウス"),
    "drawing_mode": ("绘图模式", "Drawing Mode", "Mode dessin", "Modo dibujo", "Zeichenmodus", "Режим рисования", "그리기 모드", "描画モード"),
    "exit": ("退出软件", "Exit", "Quitter", "Salir", "Beenden", "Выход", "종료", "終了"),
    # 「关闭软件」= 转入后台驻留（托盘图标还在）；「退出软件」= 彻底结束进程。
    # 两者必须用不同的词，否则用户点了「关闭」发现进程还在，会以为程序没退干净。
    "close_software": ("关闭软件", "Close", "Fermer", "Cerrar", "Schließen", "Закрыть", "닫기", "閉じる"),
    "logo_tip": ("单击折叠/展开，按住拖动", "Click to fold, drag to move", "Clic : replier ; glisser : déplacer", "Clic para plegar, arrastrar para mover", "Klicken zum Einklappen, ziehen zum Verschieben", "Клик — свернуть, перетащить — переместить", "클릭하여 접기, 끌어서 이동", "クリックで折りたたみ、ドラッグで移動"),
    "show_main_ui": ("显示主界面", "Show window", "Afficher", "Mostrar ventana", "Fenster zeigen", "Показать окно", "창 표시", "ウィンドウ表示"),
    "hide_main_ui": ("隐藏主界面", "Hide window", "Masquer", "Ocultar ventana", "Fenster ausblenden", "Скрыть окно", "창 숨기기", "ウィンドウ非表示"),
    "open_settings": ("打开设置", "Settings", "Paramètres", "Ajustes", "Einstellungen", "Настройки", "설정", "設定"),
    "restart_software": ("重启软件", "Restart", "Redémarrer", "Reiniciar", "Neu starten", "Перезапустить", "다시 시작", "再起動"),
    "restart_app": ("重启软件", "Restart", "Redémarrer", "Reiniciar", "Neu starten", "Перезапустить", "다시 시작", "再起動"),  # 别名
    "close_app": ("关闭软件", "Close", "Fermer", "Cerrar", "Schließen", "Закрыть", "닫기", "閉じる"),
    "exit_software": ("退出软件", "Quit", "Quitter", "Salir", "Beenden", "Выход", "종료", "終了"),
    "quit_app": ("退出软件", "Quit", "Quitter", "Salir", "Beenden", "Выход", "종료", "終了"),  # 别名
    "show_main_ui": ("显示主界面", "Show Main UI", "Afficher l'interface", "Mostrar interfaz", "Hauptoberfläche anzeigen", "Показать интерфейс", "메인 UI 표시", "メインUIを表示"),
    "hide_main_ui": ("隐藏主界面", "Hide Main UI", "Masquer l'interface", "Ocultar interfaz", "Hauptoberfläche ausblenden", "Скрыть интерфейс", "메인 UI 숨기기", "メインUIを非表示"),
    "exit_title": ("确认退出", "Confirm Exit", "Confirmer la sortie", "Confirmar salida", "Beenden bestätigen", "Подтвердить выход", "종료 확인", "終了確認"),
    "exit_prompt": ("是否保存当前项目？", "Save current project?", "Sauvegarder le projet actuel?", "¿Guardar proyecto actual?", "Aktuelles Projekt speichern?", "Сохранить текущий проект?", "현재 프로젝트를 저장하시겠습니까?", "現在のプロジェクトを保存しますか？"),
    "exit_cancel": ("不再退出", "Cancel", "Annuler", "Cancelar", "Abbrechen", "Отмена", "취소", "キャンセル"),
    "exit_no_save": ("直接退出", "Quit Without Saving", "Quitter sans sauvegarder", "Salir sin guardar", "Ohne Speichern beenden", "Выйти без сохранения", "저장하지 않고 종료", "保存せずに終了"),
    "exit_save": ("保存并退出", "Save and Quit", "Sauvegarder et quitter", "Guardar y salir", "Speichern und beenden", "Сохранить и выйти", "저장하고 종료", "保存して終了"),
    "quit_app": ("退出软件", "Quit", "Quitter", "Salir", "Beenden", "Выход", "종료", "終了"),  # 别名
    # ---------- 退出确认 ----------
    "exit_title": ("退出软件", "Quit", "Quitter", "Salir", "Beenden", "Выход", "종료", "終了"),
    "exit_prompt": ("是否保存当前项目？", "Save the current project?", "Enregistrer le projet ?", "¿Guardar el proyecto?", "Projekt speichern?", "Сохранить проект?", "현재 프로젝트를 저장할까요?", "現在のプロジェクトを保存しますか？"),
    "exit_cancel": ("不再退出", "Don't quit", "Ne pas quitter", "No salir", "Nicht beenden", "Не выходить", "종료 취소", "終了しない"),
    "exit_no_save": ("直接退出", "Quit without saving", "Quitter sans enregistrer", "Salir sin guardar", "Ohne Speichern beenden", "Выйти без сохранения", "저장 없이 종료", "保存せず終了"),
    "exit_save": ("保存退出", "Save and quit", "Enregistrer et quitter", "Guardar y salir", "Speichern und beenden", "Сохранить и выйти", "저장 후 종료", "保存して終了"),
    "restart_failed": ("重启失败，已保留当前窗口。", "Restart failed; the current window was kept.", "Échec du redémarrage ; la fenêtre actuelle a été conservée.", "No se pudo reiniciar; se mantuvo la ventana actual.", "Neustart fehlgeschlagen; das aktuelle Fenster bleibt geöffnet.", "Не удалось перезапустить; текущее окно сохранено.", "다시 시작하지 못했습니다. 현재 창을 유지했습니다.", "再起動できませんでした。現在のウィンドウを維持します。"),
    "open": ("打开", "Open", "Ouvrir", "Abrir", "Öffnen", "Открыть", "열기", "開く"),
    "save": ("保存", "Save", "Enregistrer", "Guardar", "Speichern", "Сохранить", "저장", "保存"),
    "cancel": ("取消", "Cancel", "Annuler", "Cancelar", "Abbrechen", "Отмена", "취소", "キャンセル"),
    "logo_hint": ("单击折叠/展开，按住拖动", "Click to collapse/expand, drag to move", "Cliquer pour réduire/développer, glisser pour déplacer", "Clic para contraer/expandir, arrastrar para mover", "Klicken zum Ein-/Ausklappen, Ziehen zum Verschieben", "Щелчок — свернуть/развернуть, перетаскивание — переместить", "클릭하여 접기/펼치기, 드래그하여 이동", "クリックで折りたたみ/展開、ドラッグで移動"),
    "rotate": ("旋转", "Rotate", "Pivoter", "Girar", "Drehen", "Повернуть", "회전", "回転"),

    # ---------- 白板 ----------
    "first_page": ("此是第一页", "This is the first page", "C’est la première page", "Esta es la primera página", "Dies ist die erste Seite", "Это первая страница", "첫 페이지입니다", "最初のページです"),
    "last_page": ("此是最后一页", "This is the last page", "C’est la dernière page", "Esta es la última página", "Dies ist die letzte Seite", "Это последняя страница", "마지막 페이지입니다", "最後のページです"),
    "delete_page": ("删除", "Delete", "Supprimer", "Eliminar", "Löschen", "Удалить", "삭제", "削除"),
    "delete_named_page_confirm": ("确定删除页面“{name}”？此操作不可撤销。", "Delete page “{name}”? This cannot be undone.", "Supprimer la page « {name} » ? Cette action est irréversible.", "¿Eliminar la página «{name}»? No se puede deshacer.", "Seite „{name}“ löschen? Dies kann nicht rückgängig gemacht werden.", "Удалить страницу «{name}»? Это действие нельзя отменить.", "‘{name}’ 페이지를 삭제할까요? 이 작업은 취소할 수 없습니다.", "ページ「{name}」を削除しますか？この操作は取り消せません。"),
    "delete_page_confirm": ("确定删除第 {index} 页？此操作不可撤销。", "Delete page {index}? This cannot be undone.", "Supprimer la page {index} ? Cette action est irréversible.", "¿Eliminar la página {index}? No se puede deshacer.", "Seite {index} löschen? Dies kann nicht rückgängig gemacht werden.", "Удалить страницу {index}? Это действие нельзя отменить.", "{index} 페이지를 삭제할까요? 이 작업은 취소할 수 없습니다.", "{index} ページを削除しますか？この操作は取り消せません。"),
    "whiteboard": ("进入白板", "Whiteboard", "Tableau blanc", "Pizarra", "Whiteboard", "Доска", "화이트보드", "ホワイトボード"),
    "exit_whiteboard": ("退出白板", "Exit Whiteboard", "Quitter le tableau", "Salir de pizarra", "Whiteboard beenden", "Выйти с доски", "화이트보드 종료", "ホワイトボード終了"),
    "prev": ("上页", "Previous", "Précédent", "Anterior", "Zurück", "Назад", "이전", "前へ"),
    "next": ("下页", "Next", "Suivant", "Siguiente", "Weiter", "Вперёд", "다음", "次へ"),
    "new_page": ("新页", "New Page", "Nouvelle page", "Página nueva", "Neue Seite", "Новая страница", "새 페이지", "新しいページ"),
    "board": ("黑板", "Blackboard", "Tableau noir", "Pizarra negra", "Tafel", "Чёрная доска", "칠판", "黒板"),
    "board_white": ("白板", "Whiteboard", "Tableau blanc", "Pizarra", "Whiteboard", "Белая доска", "화이트보드", "ホワイトボード"),
    "page_label": ("第 {index} 页", "Page {index}", "Page {index}", "Página {index}", "Seite {index}", "Стр. {index}", "{index} 페이지", "{index} ページ"),
    "page_list": ("页面列表", "Pages", "Pages", "Páginas", "Seiten", "Страницы", "페이지 목록", "ページ一覧"),
    "close_panel": ("关闭面板", "Close panel", "Fermer le panneau", "Cerrar panel", "Bedienfeld schließen", "Закрыть панель", "패널 닫기", "パネルを閉じる"),
    "page_of": ("页面 {value}", "Page {value}", "Page {value}", "Página {value}", "Seite {value}", "Страница {value}", "페이지 {value}", "ページ {value}"),

    # ---------- 主题 ----------
    "theme": ("主题", "Theme", "Thème", "Tema", "Thema", "Тема", "테마", "テーマ"),
    "dark_theme": ("暗色主题", "Dark Theme", "Thème sombre", "Tema oscuro", "Dunkles Thema", "Тёмная тема", "어두운 테마", "ダークテーマ"),
    "light_theme": ("亮色主题", "Light Theme", "Thème clair", "Tema claro", "Helles Thema", "Светлая тема", "밝은 테마", "ライトテーマ"),

    # ---------- 设置页（5.5.0）----------
    "settings": ("设置", "Settings", "Réglages", "Ajustes", "Einstellungen", "Настройки", "설정", "設定"),
    "color_scheme": ("界面配色", "UI color scheme", "Palette de l’interface", "Colores de la interfaz", "Oberflächenfarben", "Цветовая схема интерфейса", "인터페이스 색상", "UI 配色"),
    "color_scheme_classic": ("经典", "Classic", "Classique", "Clásica", "Klassisch", "Классическая", "클래식", "クラシック"),
    "color_scheme_graphite_teal": ("A · 石墨青绿", "A · Graphite Teal", "A · Graphite et turquoise", "A · Grafito y verde azulado", "A · Graphit und Türkis", "A · Графит и бирюза", "A · 흑연 청록", "A · グラファイト・ティール"),
    "color_scheme_slate_blue": ("B · 冷灰钢蓝", "B · Cool Gray Steel Blue", "B · Gris froid et bleu acier", "B · Gris frío y azul acero", "B · Kühles Grau und Stahlblau", "B · Холодный серый и стальной синий", "B · 쿨 그레이 스틸 블루", "B · クールグレー・スチールブルー"),
    "color_scheme_warm_indigo": ("C · 暖灰靛蓝", "C · Warm Gray Indigo", "C · Gris chaud et indigo", "C · Gris cálido e índigo", "C · Warmes Grau und Indigo", "C · Тёплый серый и индиго", "C · 웜 그레이 인디고", "C · ウォームグレー・インディゴ"),
    "settings_appearance": ("外观", "Appearance", "Apparence", "Apariencia", "Darstellung", "Внешний вид", "모양", "外観"),
    "settings_panel_group": ("主面板", "Main panel", "Panneau principal", "Panel principal", "Hauptleiste", "Главная панель", "메인 패널", "メインパネル"),
    "settings_drawing": ("绘制", "Drawing", "Dessin", "Dibujo", "Zeichnen", "Рисование", "그리기", "描画"),
    "settings_system": ("系统", "System", "Système", "Sistema", "System", "Система", "시스템", "システム"),
    "settings_about": ("关于", "About", "À propos", "Acerca de", "Über", "О программе", "정보", "情報"),
    "about_version": ("MyScreenDraw {value}\n开源软件，GPL-3.0 许可证",
                      "MyScreenDraw {value}\nOpen source, GPL-3.0 licence",
                      "MyScreenDraw {value}\nLogiciel libre, licence GPL-3.0",
                      "MyScreenDraw {value}\nCódigo abierto, licencia GPL-3.0",
                      "MyScreenDraw {value}\nOpen Source, GPL-3.0-Lizenz",
                      "MyScreenDraw {value}\nОткрытый код, лицензия GPL-3.0",
                      "MyScreenDraw {value}\n오픈 소스, GPL-3.0 라이선스",
                      "MyScreenDraw {value}\nオープンソース、GPL-3.0 ライセンス"),
    "orientation": ("工具栏方向", "Toolbar direction", "Sens de la barre", "Dirección de barra", "Leistenrichtung", "Направление панели", "도구 모음 방향", "ツールバー方向"),
    "orient_portrait": ("竖版", "Vertical", "Vertical", "Vertical", "Vertikal", "Вертикально", "세로", "縦型"),
    "orient_landscape": ("横版", "Horizontal", "Horizontal", "Horizontal", "Horizontal", "Горизонтально", "가로", "横型"),
    "radius_value": ("圆角: {value}", "Corner radius: {value}", "Arrondi : {value}", "Redondeo: {value}", "Eckenradius: {value}", "Скругление: {value}", "모서리: {value}", "角丸: {value}"),
    "opacity_hint": ("只影响操作界面，不影响画好的墨迹",
                     "Affects the panels only, never your ink",
                     "N'affecte que les panneaux, jamais votre encre",
                     "Solo afecta a los paneles, nunca a su tinta",
                     "Betrifft nur die Bedienleisten, nie Ihre Zeichnung",
                     "Влияет только на панели, не на ваши чернила",
                     "패널에만 적용되며 필기 내용은 그대로입니다",
                     "パネルのみに適用され、書いた線には影響しません"),
    "submenu_animations": ("子菜单动画", "Submenu animations", "Animations des sous-menus",
                            "Animaciones de submenús", "Untermenü-Animationen",
                            "Анимация подменю", "하위 메뉴 애니메이션", "サブメニューのアニメーション"),
    "submenu_animations_hint": (
        "子菜单弹出时淡入并轻微滑动。Windows 关闭界面动画时将自动停用。",
        "Submenus fade and slide slightly when opened. This is disabled automatically when Windows interface animations are off.",
        "Les sous-menus apparaissent avec un léger fondu et glissement. Cette option est désactivée automatiquement si les animations Windows le sont.",
        "Los submenús aparecen con un ligero fundido y deslizamiento. Se desactiva automáticamente si las animaciones de Windows están desactivadas.",
        "Untermenüs werden beim Öffnen leicht eingeblendet und verschoben. Bei deaktivierten Windows-Animationen wird dies automatisch abgeschaltet.",
        "Подменю при открытии слегка сдвигаются и плавно появляются. Если анимация интерфейса Windows отключена, эффект отключается автоматически.",
        "하위 메뉴를 열 때 살짝 이동하며 서서히 나타납니다. Windows 인터페이스 애니메이션이 꺼져 있으면 자동으로 비활성화됩니다.",
        "サブメニューは開くときに少し移動しながらフェードインします。Windows の画面アニメーションが無効な場合は自動的に無効になります。",
    ),
    "multitouch_on": ("多指同时书写：开", "Multi-touch writing: ON", "Écriture multi-doigts : ON", "Escritura multitáctil: ON", "Mehrfinger-Schreiben: EIN", "Многопальцевое письмо: ВКЛ", "멀티터치 필기: 켜짐", "マルチタッチ筆記: オン"),
    "multitouch_off": ("多指同时书写：关", "Multi-touch writing: OFF", "Écriture multi-doigts : OFF", "Escritura multitáctil: OFF", "Mehrfinger-Schreiben: AUS", "Многопальцевое письмо: ВЫКЛ", "멀티터치 필기: 꺼짐", "マルチタッチ筆記: オフ"),
    "speed_width_on": ("笔速影响粗细：开", "Speed-based width: ON", "Épaisseur selon vitesse : ON", "Grosor por velocidad: ON", "Geschwindigkeitsstärke: EIN", "Толщина от скорости: ВКЛ", "속도 기반 굵기: 켜짐", "速度で太さ変化: オン"),
    "speed_width_off": ("笔速影响粗细：关", "Speed-based width: OFF", "Épaisseur selon vitesse : OFF", "Grosor por velocidad: OFF", "Geschwindigkeitsstärke: AUS", "Толщина от скорости: ВЫКЛ", "속도 기반 굵기: 꺼짐", "速度で太さ変化: オフ"),

    # ---------- 开机自启 ----------
    "autostart_on": ("开机自动启动：开", "Start with Windows: ON", "Démarrer avec Windows : ON", "Iniciar con Windows: ON", "Mit Windows starten: EIN", "Запуск с Windows: ВКЛ", "Windows 시작 시 실행: 켜짐", "Windows 起動時に実行: オン"),
    "autostart_off": ("开机自动启动：关", "Start with Windows: OFF", "Démarrer avec Windows : OFF", "Iniciar con Windows: OFF", "Mit Windows starten: AUS", "Запуск с Windows: ВЫКЛ", "Windows 시작 시 실행: 꺼짐", "Windows 起動時に実行: オフ"),
    "autostart_hint": ('登录 Windows 时自动启动。', 'Starts automatically when you sign in to Windows.', 'Démarre à l’ouverture de session Windows.', 'Se inicia al entrar en Windows.', 'Startet bei der Windows-Anmeldung.', 'Запускается при входе в Windows.', 'Windows에 로그인하면 자동으로 시작합니다.', 'Windowsへのサインイン時に起動します。'),
    "autostart_saved": ("已设置，下次开机自动启动", "Saved. It will start with Windows.", "Enregistré. Démarrera avec Windows.", "Guardado. Se iniciará con Windows.", "Gespeichert. Startet mit Windows.", "Сохранено. Запустится вместе с Windows.", "저장되었습니다. 다음 부팅 시 실행됩니다.", "保存しました。次回起動時に自動実行されます。"),
    "autostart_failed": ("设置失败：注册表可能被管理员策略锁定",
                         "Could not save: the registry may be locked by policy",
                         "Échec : le registre est peut-être verrouillé par une stratégie",
                         "No se pudo guardar: el registro puede estar bloqueado por directiva",
                         "Fehlgeschlagen: Registry ist möglicherweise per Richtlinie gesperrt",
                         "Не удалось сохранить: реестр может быть заблокирован политикой",
                         "저장 실패: 정책으로 레지스트리가 잠겨 있을 수 있습니다",
                         "保存できません: ポリシーでレジストリがロックされている可能性があります"),

    # ---------- 检查更新（默认关闭）----------
    "update_source": ("更新线路", "Update source", "Source des mises à jour", "Origen de actualizaciones", "Update-Quelle", "Источник обновлений", "업데이트 경로", "更新元"),
    "update_source_github": ("国外线路（GitHub）", "International (GitHub)", "International (GitHub)", "Internacional (GitHub)", "International (GitHub)", "Международный (GitHub)", "해외 경로 (GitHub)", "海外回線（GitHub）"),
    "update_source_gitcode": ("国内线路（GitCode）", "China (GitCode)", "Chine (GitCode)", "China (GitCode)", "China (GitCode)", "Китай (GitCode)", "중국 경로 (GitCode)", "中国国内回線（GitCode）"),
    "update_channel_stable": ("正式版", "Stable release", "Version stable", "Versión estable", "Stabile Version", "Стабильная версия", "안정 버전", "安定版"),
    "update_channel_preview": ("预览版", "Preview release", "Version preview", "Versión preliminar", "Vorschauversion", "Предварительная версия", "미리보기 버전", "プレビュー版"),
    "update_download": ("下载更新", "Download update", "Télécharger la mise à jour", "Descargar actualización", "Update herunterladen", "Скачать обновление", "업데이트 다운로드", "更新をダウンロード"),
    "update_downloading": ("正在下载… {received} / {total} MiB（{percent}%）", "Downloading… {received} / {total} MiB ({percent}%)", "Téléchargement… {received} / {total} MiB ({percent} %)", "Descargando… {received} / {total} MiB ({percent} %)", "Download läuft… {received} / {total} MiB ({percent} %)", "Загрузка… {received} / {total} MiB ({percent} %)", "다운로드 중… {received} / {total} MiB ({percent}%)", "ダウンロード中… {received} / {total} MiB（{percent}%）"),
    "update_downloading_unknown": ("正在下载… 已接收 {received} MiB", "Downloading… {received} MiB received", "Téléchargement… {received} MiB reçus", "Descargando… {received} MiB recibidos", "Download läuft… {received} MiB empfangen", "Загрузка… получено {received} MiB", "다운로드 중… {received} MiB 수신됨", "ダウンロード中… {received} MiB 受信済み"),
    "update_cancel_download": ("取消下载", "Cancel download", "Annuler le téléchargement", "Cancelar descarga", "Download abbrechen", "Отменить загрузку", "다운로드 취소", "ダウンロードをキャンセル"),
    "update_cancelling": ("正在取消… 等待网络响应", "Cancelling… waiting for network response", "Annulation… en attente de la réponse réseau", "Cancelando… esperando respuesta de la red", "Abbruch läuft… warte auf Netzwerkantwort", "Отмена… ожидание ответа сети", "취소 중… 네트워크 응답 대기 중", "キャンセル中… ネットワークの応答を待っています"),
    "update_download_cancelled": ("下载已取消", "Download cancelled", "Téléchargement annulé", "Descarga cancelada", "Download abgebrochen", "Загрузка отменена", "다운로드가 취소되었습니다", "ダウンロードをキャンセルしました"),
    "update_verifying": ("正在校验更新…", "Verifying update…", "Vérification de la mise à jour…", "Verificando actualización…", "Update wird überprüft…", "Проверка обновления…", "업데이트 검증 중…", "更新を検証中…"),
    "update_installing": ("正在安装… 应用即将关闭并自动重启", "Installing… the app will close shortly and restart automatically", "Installation… l’application va se fermer et redémarrer automatiquement", "Instalando… la aplicación se cerrará en breve y se reiniciará automáticamente", "Installation läuft… die Anwendung wird gleich geschlossen und automatisch neu gestartet", "Установка… приложение скоро закроется и автоматически перезапустится", "설치 중… 앱이 곧 종료된 후 자동으로 다시 시작됩니다", "インストール中… アプリはまもなく終了し、自動で再起動します"),
    "update_install_cancelled": ("安装已取消", "Installation cancelled", "Installation annulée", "Instalación cancelada", "Installation abgebrochen", "Установка отменена", "설치가 취소되었습니다", "インストールをキャンセルしました"),
    "update_source_install_unsupported": ("当前为源码目录，无法在应用内安装。请下载便携包手动升级。", "Running from a source directory; in-app installation is unavailable. Download the portable package to update manually.", "Exécution depuis le code source : installation intégrée indisponible. Téléchargez le paquet portable pour une mise à jour manuelle.", "En ejecución desde el código fuente; no se puede instalar desde la aplicación. Descarga el paquete portátil para actualizar manualmente.", "Ausführung aus einem Quellcodeverzeichnis; Installation in der Anwendung nicht möglich. Laden Sie das portable Paket für ein manuelles Update herunter.", "Приложение запущено из каталога исходного кода; установка внутри приложения недоступна. Скачайте портативный пакет и обновите вручную.", "소스 코드 폴더에서 실행 중이므로 앱 내 설치가 불가능합니다. 포터블 패키지를 다운로드하여 수동으로 업데이트하세요.", "ソースコードのフォルダーから実行中のため、アプリ内ではインストールできません。ポータブル版をダウンロードして手動で更新してください。"),
    "update_installed": ("已更新至 {value}", "Updated to {value}", "Mise à jour vers {value} terminée", "Actualizado a {value}", "Auf {value} aktualisiert", "Обновлено до {value}", "{value} 버전으로 업데이트되었습니다", "{value} に更新しました"),
    "update_install_prompt": ("下载完成。现在重启应用以安装吗？设置和用户数据不会被覆盖。", "Download complete. Restart now to install? Settings and user data will be preserved.", "Téléchargement terminé. Redémarrer pour installer ? Les réglages et données seront conservés.", "Descarga completa. ¿Reiniciar para instalar? Se conservarán los ajustes y datos.", "Download abgeschlossen. Jetzt zur Installation neu starten? Einstellungen und Daten bleiben erhalten.", "Загрузка завершена. Перезапустить для установки? Настройки и данные сохранятся.", "다운로드 완료. 설치를 위해 지금 다시 시작할까요? 설정과 사용자 데이터는 보존됩니다.", "ダウンロード完了。インストールのため再起動しますか？設定とユーザーデータは保持されます。"),
    "update_channel_hint": ("选择正式版或预览版；仅在你点击检查时联网。", "Choose stable or preview releases; network access occurs only when you check.", "Choisissez stable ou preview ; le réseau n'est utilisé qu'à la vérification.", "Elige versiones estables o preliminares; solo se conecta al comprobar.", "Wählen Sie stabile oder Vorschauversionen; Verbindung nur beim Prüfen.", "Выберите стабильные или предварительные версии; сеть используется только при проверке.", "안정 또는 미리보기 버전을 선택하며 확인할 때만 연결합니다.", "安定版またはプレビュー版を選択し、確認時のみ通信します。"),
    "update_check_on": ("允许检查更新：开", "Allow update checks: ON", "Vérification des MAJ : ON", "Buscar actualizaciones: ON", "Updateprüfung: EIN", "Проверка обновлений: ВКЛ", "업데이트 확인 허용: 켜짐", "更新確認を許可: オン"),
    "update_check_off": ("允许检查更新：关", "Allow update checks: OFF", "Vérification des MAJ : OFF", "Buscar actualizaciones: OFF", "Updateprüfung: AUS", "Проверка обновлений: ВЫКЛ", "업데이트 확인 허용: 꺼짐", "更新確認を許可: オフ"),
    "check_update_now": ("立即检查更新", "Check now", "Vérifier maintenant", "Buscar ahora", "Jetzt prüfen", "Проверить сейчас", "지금 확인", "今すぐ確認"),
    "update_checking": ("正在检查…", "Checking…", "Vérification…", "Buscando…", "Prüfe…", "Проверка…", "확인 중…", "確認中…"),
    "update_current": ("已是最新版本", "You are up to date", "Vous êtes à jour", "Está actualizado", "Sie sind aktuell", "У вас последняя версия", "최신 버전입니다", "最新版です"),
    "update_available": ("发现新版本 {value}", "New version {value} available", "Nouvelle version {value}", "Nueva versión {value}", "Neue Version {value}", "Доступна версия {value}", "새 버전 {value}", "新しいバージョン {value}"),
    "update_open_page": ("准备下载新版本 {value}。确认后将在应用内下载，安装时保留设置和用户数据。", "Download version {value} inside the app? Settings and user data will be preserved during installation.", "Télécharger la version {value} dans l'application ? Les réglages et données seront conservés.", "¿Descargar la versión {value} dentro de la aplicación? Se conservarán ajustes y datos.", "Version {value} in der Anwendung herunterladen? Einstellungen und Daten bleiben erhalten.", "Скачать версию {value} внутри приложения? Настройки и данные будут сохранены.", "앱 안에서 버전 {value}을(를) 다운로드할까요? 설정과 사용자 데이터는 보존됩니다.", "バージョン {value}をアプリ内でダウンロードしますか？設定とユーザーデータは保持されます。"),
    "update_failed": ("检查失败：{detail}", "Check failed: {detail}", "Échec : {detail}", "Error: {detail}", "Fehlgeschlagen: {detail}", "Ошибка: {detail}", "확인 실패: {detail}", "確認失敗: {detail}"),
    "update_rate_limited": ("查询次数超限，过一会儿再试（同一网络出口共用配额）",
                            "Too many checks from this network; try again later (the quota is shared per network)",
                            "Trop de vérifications depuis ce réseau ; réessayez plus tard (quota partagé par réseau)",
                            "Demasiadas consultas desde esta red; inténtelo más tarde (la cuota se comparte por red)",
                            "Zu viele Abfragen aus diesem Netzwerk; später erneut versuchen (Kontingent pro Netzwerk)",
                            "Слишком много запросов из этой сети; повторите позже (квота общая для сети)",
                            "이 네트워크에서 확인 요청이 너무 많습니다. 잠시 후 다시 시도하세요(할당량은 네트워크 단위로 공유됩니다)",
                            "このネットワークからの確認が多すぎます。しばらくしてから再試行してください（割り当ては回線単位で共有されます）"),
    "update_hint": ('启动时自动检查；下载和安装均需确认。', 'Checks on startup. Downloads and installation each require confirmation.', 'Vérifie au démarrage. Téléchargement et installation nécessitent chacun une confirmation.', 'Comprueba al iniciar. La descarga y la instalación requieren confirmación.', 'Prüft beim Start. Download und Installation erfordern jeweils eine Bestätigung.', 'Проверяет при запуске. Загрузка и установка требуют подтверждения.', '시작할 때 확인합니다. 다운로드와 설치는 각각 확인이 필요합니다.', '起動時に確認します。ダウンロードとインストールには確認が必要です。'),

    "feedback": ("反馈", "Feedback", "Donner un avis", "Enviar comentarios", "Feedback", "Обратная связь", "의견 보내기", "フィードバック"),

    # ---------- 更新日志与 Release 说明 ----------
    "update_history": ("更新日志", "Update history", "Historique des mises à jour", "Historial de actualizaciones", "Updateverlauf", "История обновлений", "업데이트 기록", "更新履歴"),
    "update_history_hint": ("仅记录启用此功能后成功运行的已安装版本；更早的安装历史无法恢复。", "Only installed versions that ran successfully after this feature was enabled are recorded; earlier installation history cannot be recovered.", "Seules les versions installées qui ont été exécutées avec succès après l’activation de cette fonction sont enregistrées ; l’historique des installations antérieures ne peut pas être récupéré.", "Solo se registran las versiones instaladas que se hayan ejecutado correctamente tras activar esta función; no se puede recuperar el historial de instalaciones anteriores.", "Es werden nur installierte Versionen erfasst, die nach Aktivierung dieser Funktion erfolgreich ausgeführt wurden; frühere Installationsverläufe können nicht wiederhergestellt werden.", "Записываются только установленные версии, успешно запущенные после включения этой функции; более раннюю историю установок восстановить невозможно.", "이 기능을 활성화한 후 정상적으로 실행된 설치 버전만 기록됩니다. 이전 설치 기록은 복구할 수 없습니다.", "この機能を有効にした後、正常に実行されたインストール済みバージョンのみ記録されます。それ以前のインストール履歴は復元できません。"),
    "update_history_current": ("当前版本：{value}", "Current version: {value}", "Version actuelle : {value}", "Versión actual: {value}", "Aktuelle Version: {value}", "Текущая версия: {value}", "현재 버전: {value}", "現在のバージョン：{value}"),
    "update_history_seen": ("首次运行：{value}", "First run: {value}", "Première exécution : {value}", "Primera ejecución: {value}", "Erster Start: {value}", "Первый запуск: {value}", "최초 실행: {value}", "初回実行：{value}"),
    "update_history_empty": ("尚无已安装版本记录，可查看当前版本的 Release 说明。", "No installed versions have been recorded yet. You can view the release notes for the current version.", "Aucune version installée n’a encore été enregistrée. Vous pouvez consulter les notes de publication de la version actuelle.", "Aún no hay registros de versiones instaladas. Puede consultar las notas de la versión actual.", "Es wurden noch keine installierten Versionen erfasst. Sie können die Versionshinweise zur aktuellen Version ansehen.", "Установленные версии пока не записаны. Можно просмотреть примечания к текущему выпуску.", "아직 설치된 버전 기록이 없습니다. 현재 버전의 릴리스 노트를 확인할 수 있습니다.", "インストール済みバージョンの記録はまだありません。現在のバージョンのリリースノートを確認できます。"),
    "update_history_read_failed": ("读取更新日志失败：{detail}", "Failed to read update history: {detail}", "Échec de la lecture de l’historique des mises à jour : {detail}", "Error al leer el historial de actualizaciones: {detail}", "Updateverlauf konnte nicht gelesen werden: {detail}", "Не удалось прочитать историю обновлений: {detail}", "업데이트 기록을 읽지 못했습니다: {detail}", "更新履歴の読み込みに失敗しました：{detail}"),
    "update_history_write_failed": ("更新日志保存失败：{detail}", "Failed to save update history: {detail}", "Échec de l’enregistrement de l’historique des mises à jour : {detail}", "Error al guardar el historial de actualizaciones: {detail}", "Updateverlauf konnte nicht gespeichert werden: {detail}", "Не удалось сохранить историю обновлений: {detail}", "업데이트 기록을 저장하지 못했습니다: {detail}", "更新履歴の保存に失敗しました：{detail}"),
    "update_notes_title": ("本次更新内容 · {value}", "What’s new · {value}", "Nouveautés · {value}", "Novedades · {value}", "Neuerungen · {value}", "Что нового · {value}", "이번 업데이트 내용 · {value}", "今回の更新内容 · {value}"),
    "update_notes_loading": ("正在获取 Release 说明…", "Fetching release notes…", "Récupération des notes de publication…", "Obteniendo notas de la versión…", "Versionshinweise werden abgerufen…", "Получение примечаний к выпуску…", "릴리스 노트를 가져오는 중…", "リリースノートを取得中…"),
    "update_notes_failed": ("获取 Release 说明失败：{detail}", "Failed to fetch release notes: {detail}", "Échec de la récupération des notes de publication : {detail}", "Error al obtener las notas de la versión: {detail}", "Versionshinweise konnten nicht abgerufen werden: {detail}", "Не удалось получить примечания к выпуску: {detail}", "릴리스 노트를 가져오지 못했습니다: {detail}", "リリースノートの取得に失敗しました：{detail}"),
    "update_notes_empty": ("该 Release 未提供更新说明。", "No release notes were provided for this release.", "Aucune note de publication n’a été fournie pour cette version.", "No se proporcionaron notas para esta versión.", "Für diese Veröffentlichung wurden keine Versionshinweise bereitgestellt.", "Для этого выпуска примечания не предоставлены.", "이 릴리스에는 업데이트 내용이 제공되지 않았습니다.", "このリリースには更新内容の説明がありません。"),
    "update_notes_retry": ("重新获取", "Fetch again", "Récupérer à nouveau", "Volver a obtener", "Erneut abrufen", "Получить снова", "다시 가져오기", "再取得"),
    "update_notes_unavailable": ("当前环境不允许联网获取 Release 说明。", "The current environment does not allow network access to fetch release notes.", "L’environnement actuel n’autorise pas l’accès au réseau pour récupérer les notes de publication.", "El entorno actual no permite acceder a la red para obtener las notas de la versión.", "Die aktuelle Umgebung erlaubt keinen Netzwerkzugriff zum Abrufen der Versionshinweise.", "В текущей среде доступ к сети для получения примечаний к выпуску запрещён.", "현재 환경에서는 릴리스 노트를 가져오기 위한 네트워크 접근이 허용되지 않습니다.", "現在の環境では、リリースノートを取得するためのネットワークアクセスが許可されていません。"),
    "update_notes_not_found": ("未找到该版本的 Release（HTTP 404）；此版本可能尚未发布。", "No release was found for this version (HTTP 404); it may not have been published yet.", "Aucune publication trouvée pour cette version (HTTP 404) ; elle n’a peut-être pas encore été publiée.", "No se encontró una publicación para esta versión (HTTP 404); es posible que aún no se haya publicado.", "Für diese Version wurde kein Release gefunden (HTTP 404); sie wurde möglicherweise noch nicht veröffentlicht.", "Выпуск для этой версии не найден (HTTP 404); возможно, она ещё не опубликована.", "이 버전의 릴리스를 찾을 수 없습니다(HTTP 404). 아직 게시되지 않은 버전일 수 있습니다.", "このバージョンのリリースが見つかりません（HTTP 404）。まだ公開されていない可能性があります。"),
    "update_notes_bad_response": ("Release 响应格式错误或版本不匹配。", "The release response is malformed or the version does not match.", "La réponse de publication est mal formée ou la version ne correspond pas.", "La respuesta de la publicación tiene un formato incorrecto o la versión no coincide.", "Die Release-Antwort ist fehlerhaft formatiert oder die Version stimmt nicht überein.", "Неверный формат ответа о выпуске или несовпадение версии.", "릴리스 응답 형식이 잘못되었거나 버전이 일치하지 않습니다.", "リリースの応答形式が不正か、バージョンが一致しません。"),
    "update_notes_too_large": ("Release 说明超过大小限制。", "The release notes exceed the size limit.", "Les notes de publication dépassent la taille limite.", "Las notas de la versión superan el límite de tamaño.", "Die Versionshinweise überschreiten die Größenbeschränkung.", "Примечания к выпуску превышают допустимый размер.", "릴리스 노트가 크기 제한을 초과했습니다.", "リリースノートがサイズ制限を超えています。"),
    "update_notes_network": ("网络连接失败或超时。", "The network connection failed or timed out.", "La connexion réseau a échoué ou a expiré.", "La conexión de red falló o agotó el tiempo de espera.", "Die Netzwerkverbindung ist fehlgeschlagen oder hat das Zeitlimit überschritten.", "Сбой сетевого подключения или истекло время ожидания.", "네트워크 연결에 실패했거나 시간이 초과되었습니다.", "ネットワーク接続に失敗したか、タイムアウトしました。"),

    # ---------- 通用参数标签 ----------
    "width": ("粗细", "Width", "Épaisseur", "Grosor", "Stärke", "Толщина", "굵기", "太さ"),
    "opacity": ("透明度", "Opacity", "Opacité", "Opacidad", "Deckkraft", "Прозрачность", "투명도", "不透明度"),
    "sensitivity": ("感应", "Sensitivity", "Sensibilité", "Sensibilidad", "Empfindlichkeit", "Чувствительность", "감도", "感度"),
    "width_value": ("粗细: {value}", "Width: {value}", "Épaisseur : {value}", "Grosor: {value}", "Stärke: {value}", "Толщина: {value}", "굵기: {value}", "太さ: {value}"),
    "opacity_value": ("透明度: {value}%", "Opacity: {value}%", "Opacité : {value} %", "Opacidad: {value}%", "Deckkraft: {value}%", "Прозрачность: {value}%", "투명도: {value}%", "不透明度: {value}%"),
    "sensitivity_value": ("感应: {value}", "Sensitivity: {value}", "Sensibilité : {value}", "Sensibilidad: {value}", "Empfindlichkeit: {value}", "Чувствительность: {value}", "감도: {value}", "感度: {value}"),

    # ---------- 批注设置 ----------
    "choose_annotate_tool": ("选择批注工具", "Choose annotation tool", "Choisir l'outil", "Elegir herramienta", "Werkzeug wählen", "Выберите инструмент", "주석 도구 선택", "注釈ツールを選択"),
    "annotate_hint": ("点选笔形即可打开对应设置", "Tap a pen to open its settings", "Touchez un stylo pour ses réglages", "Toque una pluma para ver sus ajustes", "Stift antippen für Einstellungen", "Нажмите перо для настройки", "펜을 누르면 설정이 열립니다", "ペンをタップすると設定が開きます"),
    "smart_shapes_on": ("智能识别图形：开", "Smart shapes: ON", "Formes auto : ON", "Formas auto: ON", "Formerkennung: EIN", "Распознавание фигур: ВКЛ", "도형 인식: 켜짐", "図形認識: オン"),
    "smart_shapes_off": ("智能识别图形：关", "Smart shapes: OFF", "Formes auto : OFF", "Formas auto: OFF", "Formerkennung: AUS", "Распознавание фигур: ВЫКЛ", "도형 인식: 꺼짐", "図形認識: オフ"),
    "smart_shapes_hint": ("停笔即转标准图形\n连画 3 段短线成虚线", "Hold still to snap to a shape\n3 short collinear strokes make a dashed line", "Maintenez pour convertir en forme\n3 traits alignés = ligne pointillée", "Mantenga para convertir en forma\n3 trazos alineados = línea discontinua", "Halten zum Umwandeln in Form\n3 kurze Striche = gestrichelte Linie", "Задержите для превращения в фигуру\n3 коротких штриха = пунктир", "멈추면 표준 도형으로 변환\n짧은 선 3개는 점선", "止めると図形に変換\n短い線3本で破線"),

    # ---------- 激光笔 ----------
    "laser_color": ("激光笔颜色", "Laser colour", "Couleur du laser", "Color del láser", "Laserfarbe", "Цвет лазера", "레이저 색상", "レーザーの色"),
    "laser_dot": ("光点: {value}", "Dot: {value}", "Point : {value}", "Punto: {value}", "Punkt: {value}", "Точка: {value}", "점 크기: {value}", "光点: {value}"),
    "laser_hint": ("仅指示·不落墨\n不触发智能图形", "Pointer only — leaves no ink\nnever triggers shape recognition", "Pointeur seulement — sans encre\naucune reconnaissance", "Solo puntero — sin tinta\nsin reconocimiento", "Nur Zeiger — keine Tinte\nkeine Formerkennung", "Только указатель — без чернил\nбез распознавания", "표시만 하며 잉크 없음\n도형 인식 안 함", "指示のみ・インクなし\n図形認識なし"),
    "choose_laser_color": ("选择激光笔颜色", "Choose laser colour", "Couleur du laser", "Color del láser", "Laserfarbe wählen", "Выбор цвета лазера", "레이저 색상 선택", "レーザーの色を選択"),

    # ---------- 荧光笔 ----------
    "choose_marker_color": ("选择荧光笔颜色", "Choose highlighter colour", "Couleur du surligneur", "Color del resaltador", "Textmarkerfarbe wählen", "Цвет маркера", "형광펜 색상 선택", "蛍光ペンの色を選択"),

    # ---------- 橡皮 ----------
    "eraser_circle": ("圆形擦", "Area", "Zone", "Área", "Fläche", "Область", "영역 지우개", "範囲消し"),
    "eraser_stroke": ("线条擦", "Stroke", "Trait", "Trazo", "Strich", "Штрих", "선 지우개", "線消し"),

    # ---------- 放大镜 ----------
    "magnifier": ("放大镜", "Magnifier", "Loupe", "Lupa", "Lupe", "Лупа", "확대경", "拡大鏡"),
    "zoom_value": ("倍率: {value}%", "Zoom: {value}%", "Zoom : {value} %", "Zoom: {value}%", "Zoom: {value}%", "Увеличение: {value}%", "배율: {value}%", "倍率: {value}%"),
    "zoom_step": ("每档 50%", "50% per step", "50 % par cran", "50% por paso", "50% pro Schritt", "Шаг 50%", "단계당 50%", "1段階 50%"),
    "lens_value": ("镜面: {value}", "Lens: {value}", "Lentille : {value}", "Lente: {value}", "Linse: {value}", "Линза: {value}", "렌즈: {value}", "レンズ: {value}"),
    "refresh_frame": ("刷新画面", "Refresh frame", "Rafraîchir", "Actualizar", "Aktualisieren", "Обновить кадр", "화면 새로 고침", "画面を更新"),
    "wheel_zoom_hint": ("滚轮也可缩放", "Mouse wheel also zooms", "La molette zoome aussi", "La rueda también amplía", "Mausrad zoomt ebenfalls", "Колесо тоже меняет масштаб", "휠로도 확대/축소", "ホイールでも拡大縮小"),
    "spotlight": ("聚光灯", "Spotlight", "Projecteur", "Foco", "Spotlight", "Прожектор", "집중 조명", "スポットライト"),

    # ---------- 图形工具 ----------
    "shape_line": ("直线", "Line", "Ligne", "Línea", "Linie", "Линия", "직선", "直線"),
    "shape_dashed_line": ("虚线", "Dashed line", "Pointillés", "Discontinua", "Gestrichelt", "Пунктир", "점선", "破線"),
    "shape_triangle": ("三角形", "Triangle", "Triangle", "Triángulo", "Dreieck", "Треугольник", "삼각형", "三角形"),
    "shape_rect": ("矩形", "Rectangle", "Rectangle", "Rectángulo", "Rechteck", "Прямоугольник", "직사각형", "長方形"),
    "shape_parallelogram": ("平行四边形", "Parallelogram", "Parallélogramme", "Paralelogramo", "Parallelogramm", "Параллелограмм", "평행사변형", "平行四辺形"),
    "shape_trapezoid": ("梯形", "Trapezoid", "Trapèze", "Trapecio", "Trapez", "Трапеция", "사다리꼴", "台形"),
    "shape_diamond": ("菱形", "Rhombus", "Losange", "Rombo", "Raute", "Ромб", "마름모", "ひし形"),
    "shape_angle": ("角", "Angle", "Angle", "Ángulo", "Winkel", "Угол", "각", "角"),
    "shape_circle": ("圆形+圆心", "Circle + centre", "Cercle + centre", "Círculo + centro", "Kreis + Mittelpunkt", "Круг + центр", "원 + 중심", "円 + 中心"),
    "shape_ellipse": ("椭圆形", "Ellipse", "Ellipse", "Elipse", "Ellipse", "Эллипс", "타원", "楕円"),
    "shape_cuboid": ("长方体", "Cuboid", "Pavé droit", "Prisma", "Quader", "Параллелепипед", "직육면체", "直方体"),
    "shape_cube": ("正方体", "Cube", "Cube", "Cubo", "Würfel", "Куб", "정육면체", "立方体"),
    "shape_cylinder": ("圆柱体", "Cylinder", "Cylindre", "Cilindro", "Zylinder", "Цилиндр", "원기둥", "円柱"),
    "shape_cone": ("圆锥体", "Cone", "Cône", "Cono", "Kegel", "Конус", "원뿔", "円錐"),
    "hint_drag_draw": ("拖拽绘制", "Drag to draw", "Glisser pour dessiner", "Arrastre para dibujar", "Ziehen zum Zeichnen", "Перетащите для рисования", "드래그하여 그리기", "ドラッグで描画"),
    "hint_two_endpoints": ("点 2 个端点·可吸附", "Tap 2 endpoints · snaps", "2 extrémités · magnétisme", "2 extremos · imantado", "2 Endpunkte · Einrasten", "2 конца · привязка", "끝점 2개 · 스냅", "端点2つ・スナップ"),
    "hint_three_vertices": ("点 3 个顶点", "Tap 3 vertices", "3 sommets", "3 vértices", "3 Eckpunkte", "3 вершины", "꼭짓점 3개", "頂点3つ"),
    "hint_two_corners": ("点对角 2 点", "Tap 2 opposite corners", "2 coins opposés", "2 esquinas opuestas", "2 gegenüberliegende Ecken", "2 противоположных угла", "대각 2점", "対角2点"),
    "hint_three_adjacent": ("点相邻 3 顶点", "Tap 3 adjacent vertices", "3 sommets adjacents", "3 vértices adyacentes", "3 benachbarte Ecken", "3 смежные вершины", "인접 꼭짓점 3개", "隣接する頂点3つ"),
    "hint_trapezoid": ("下底 2 点+上底 2 点", "2 base points + 2 top points", "2 points base + 2 points haut", "2 base + 2 superior", "2 Basis- + 2 Deckpunkte", "2 нижних + 2 верхних", "아랫변 2점 + 윗변 2점", "下底2点＋上底2点"),
    "hint_circle": ("圆心+圆周 1 点", "Centre + 1 point on the circle", "Centre + 1 point", "Centro + 1 punto", "Mittelpunkt + 1 Punkt", "Центр + 1 точка", "중심 + 원 위 1점", "中心＋円周1点"),
    "hint_ellipse": ("中心+外缘 1 点", "Centre + 1 edge point", "Centre + 1 point du bord", "Centro + 1 punto del borde", "Mittelpunkt + 1 Randpunkt", "Центр + 1 точка края", "중심 + 가장자리 1점", "中心＋外縁1点"),
    "hint_diamond": ("对角 2 点+侧点定宽", "2 diagonal points + 1 side point", "2 points diagonaux + 1 latéral", "2 diagonales + 1 lateral", "2 Diagonalpunkte + 1 Seitenpunkt", "2 точки диагонали + боковая", "대각 2점 + 측면 1점", "対角2点＋側点"),
    "hint_angle": ("顶点+两边端点各 1 点", "Vertex + 1 point on each arm", "Sommet + 1 point par côté", "Vértice + 1 punto por lado", "Scheitel + je 1 Punkt", "Вершина + по точке на сторонах", "꼭짓점 + 두 변에 각 1점", "頂点＋両辺に1点ずつ"),
    "cancel_points": ("取消取点", "Cancel points", "Annuler les points", "Cancelar puntos", "Punkte verwerfen", "Отменить точки", "점 취소", "点をキャンセル"),
    "shape_hint_suffix": ("{hint} · 右键或「取消取点」撤销", "{hint} · right-click or “Cancel points” to undo", "{hint} · clic droit ou « Annuler les points »", "{hint} · clic derecho o «Cancelar puntos»", "{hint} · Rechtsklick oder „Punkte verwerfen“", "{hint} · ПКМ или «Отменить точки»", "{hint} · 우클릭 또는 「점 취소」", "{hint} · 右クリックまたは「点をキャンセル」"),
    "shape_hint_default": ("点击取点 · 右键或「取消取点」撤销", "Tap to place points · right-click or “Cancel points” to undo", "Touchez pour placer · clic droit pour annuler", "Toque para colocar · clic derecho para cancelar", "Antippen zum Setzen · Rechtsklick zum Verwerfen", "Нажмите для точек · ПКМ для отмены", "탭하여 점 찍기 · 우클릭으로 취소", "タップで点を置く・右クリックで取消"),

    # ---------- 选中面板 ----------
    "selection_none": ("未选择对象", "Nothing selected", "Aucune sélection", "Nada seleccionado", "Nichts ausgewählt", "Ничего не выбрано", "선택 없음", "選択なし"),
    "selection_count": ("已选择: {count}", "Selected: {count}", "Sélectionné : {count}", "Seleccionado: {count}", "Ausgewählt: {count}", "Выбрано: {count}", "선택됨: {count}", "選択中: {count}"),
    "duplicate": ("复", "Copy", "Copie", "Copia", "Kopie", "Копия", "복사", "複製"),
    "delete": ("删", "Del", "Suppr", "Borrar", "Löschen", "Удал.", "삭제", "削除"),
    "more": ("⋯", "⋯", "⋯", "⋯", "⋯", "⋯", "⋯", "⋯"),
    "duplicate_tip": ("复制：副本贴在旁边并选中", "Duplicate: the copy lands beside it and stays selected", "Dupliquer : la copie apparaît à côté", "Duplicar: la copia queda al lado", "Duplizieren: Kopie erscheint daneben", "Дублировать: копия рядом", "복제: 복사본이 옆에 생성됨", "複製: 隣にコピーを作成"),
    "delete_tip": ("删除选中对象", "Delete the selected objects", "Supprimer la sélection", "Eliminar la selección", "Auswahl löschen", "Удалить выбранное", "선택 항목 삭제", "選択項目を削除"),
    "more_tip": ("更多几何操作（平面图形）", "More geometry operations (2-D shapes)", "Plus d'opérations (formes 2D)", "Más operaciones (formas 2D)", "Weitere Geometrie (2-D)", "Больше построений (2D)", "추가 기하 작업 (평면 도형)", "その他の作図（平面図形）"),
    "change_color": ("改色", "Colour", "Couleur", "Color", "Farbe", "Цвет", "색상", "色変更"),
    "choose_object_color": ("选择对象颜色", "Choose object colour", "Couleur de l'objet", "Color del objeto", "Objektfarbe wählen", "Цвет объекта", "개체 색상 선택", "オブジェクトの色"),
    "choose_custom_color": ("选择自定义颜色", "Choose a custom colour", "Couleur personnalisée", "Color personalizado", "Eigene Farbe wählen", "Свой цвет", "사용자 색상 선택", "カスタム色を選択"),

    # ---------- 几何构造 ----------
    "op_circumcircle": ("外接圆", "Circumcircle", "Cercle circonscrit", "Circunferencia circunscrita", "Umkreis", "Описанная окружность", "외접원", "外接円"),
    "op_incircle": ("内切圆", "Incircle", "Cercle inscrit", "Circunferencia inscrita", "Inkreis", "Вписанная окружность", "내접원", "内接円"),
    "op_medians": ("三条中线", "Medians", "Médianes", "Medianas", "Seitenhalbierende", "Медианы", "중선", "中線"),
    "op_altitudes": ("三条高", "Altitudes", "Hauteurs", "Alturas", "Höhen", "Высоты", "수선", "高さ"),
    "op_midsegment": ("中位线三角形", "Midsegment triangle", "Triangle des milieux", "Triángulo medial", "Mittendreieck", "Срединный треугольник", "중점 삼각형", "中点三角形"),
    "op_diagonals": ("对角线", "Diagonals", "Diagonales", "Diagonales", "Diagonalen", "Диагонали", "대각선", "対角線"),
    "op_center": ("中心点", "Centre point", "Centre", "Centro", "Mittelpunkt", "Центр", "중심점", "中心点"),
    "op_height": ("高", "Height", "Hauteur", "Altura", "Höhe", "Высота", "높이", "高さ"),
    "op_diameter": ("直径", "Diameter", "Diamètre", "Diámetro", "Durchmesser", "Диаметр", "지름", "直径"),
    "op_radius": ("半径", "Radius", "Rayon", "Radio", "Radius", "Радиус", "반지름", "半径"),
    "op_inscribed_square": ("内接正方形", "Inscribed square", "Carré inscrit", "Cuadrado inscrito", "Einbeschriebenes Quadrat", "Вписанный квадрат", "내접 정사각형", "内接正方形"),
    "op_circumscribed_square": ("外切正方形", "Circumscribed square", "Carré circonscrit", "Cuadrado circunscrito", "Umbeschriebenes Quadrat", "Описанный квадрат", "외접 정사각형", "外接正方形"),
    "op_inscribed_triangle": ("内接等边三角形", "Inscribed equilateral triangle", "Triangle équilatéral inscrit", "Triángulo equilátero inscrito", "Einbeschriebenes gleichseitiges Dreieck", "Вписанный равносторонний треугольник", "내접 정삼각형", "内接正三角形"),
    "op_axes": ("长轴与短轴", "Major and minor axes", "Grand et petit axes", "Ejes mayor y menor", "Haupt- und Nebenachse", "Большая и малая оси", "장축과 단축", "長軸と短軸"),
    "op_foci": ("两个焦点", "Both foci", "Les deux foyers", "Ambos focos", "Beide Brennpunkte", "Оба фокуса", "두 초점", "2つの焦点"),
    "op_midpoint": ("中点标记", "Midpoint marker", "Marque du milieu", "Marca del punto medio", "Mittelpunktmarke", "Отметка середины", "중점 표시", "中点マーク"),
    "op_perp_bisector": ("垂直平分线", "Perpendicular bisector", "Médiatrice", "Mediatriz", "Mittelsenkrechte", "Серединный перпендикуляр", "수직이등분선", "垂直二等分線"),
    "angle_current": ("当前角度：{value}°", "Current angle: {value}°", "Angle actuel : {value}°", "Ángulo actual: {value}°", "Aktueller Winkel: {value}°", "Текущий угол: {value}°", "현재 각도: {value}°", "現在の角度: {value}°"),
    "angle_plus": ("角度 +5°", "Angle +5°", "Angle +5°", "Ángulo +5°", "Winkel +5°", "Угол +5°", "각도 +5°", "角度 +5°"),
    "angle_minus": ("角度 −5°", "Angle −5°", "Angle −5°", "Ángulo −5°", "Winkel −5°", "Угол −5°", "각도 −5°", "角度 −5°"),
    "angle_preset": ("设为常用角", "Set to a common angle", "Angle courant", "Ángulo común", "Gängiger Winkel", "Типовой угол", "자주 쓰는 각도", "よく使う角度"),
    "angle_bisector": ("作角平分线", "Draw angle bisector", "Tracer la bissectrice", "Trazar bisectriz", "Winkelhalbierende zeichnen", "Построить биссектрису", "각의 이등분선", "角の二等分線"),

    # ---------- 教具 ----------
    "aids": ("辅助作图", "Drawing Aids", "Outils de dessin", "Reglas", "Zeichenhilfen", "Чертёжные инструменты", "그리기 도구", "作図ツール"),
    "aid_ruler": ("直尺", "Ruler", "Règle", "Regla", "Lineal", "Линейка", "자", "定規"),
    "aid_set_square_45": ("三角板45°", "45° set square", "Équerre 45°", "Escuadra 45°", "45°-Dreieck", "Угольник 45°", "45° 삼각자", "45°三角定規"),
    "aid_set_square_30": ("三角板30°", "30° set square", "Équerre 30°", "Escuadra 30°", "30°-Dreieck", "Угольник 30°", "30° 삼각자", "30°三角定規"),
    "aid_protractor": ("量角器", "Protractor", "Rapporteur", "Transportador", "Winkelmesser", "Транспортир", "각도기", "分度器"),
    "aid_clear_all": ("清除全部教具", "Remove all aids", "Retirer tous les outils", "Quitar todas las reglas", "Alle Hilfen entfernen", "Убрать все инструменты", "모든 도구 제거", "すべての作図ツールを削除"),
    "aid_hint": (
        "直尺悬停读 mm/cm，滚轮改变量程，Ctrl+滚轮改宽度\n量角器悬停读角，Shift 吸附整度\n青绿点旋转，橙色点缩放/量程，紫色方块调宽\n红色 ✕ 移除（触屏用它；鼠标右键同样可移除）",
        "Hover the ruler for mm/cm; wheel changes length, Ctrl+wheel changes width\nHover the protractor for the angle; hold Shift to snap to whole degrees\nTeal dot rotates, orange dot scales, purple square sets width\nRed ✕ removes it (use this on touch; right-click also works)",
        "Survolez la règle pour mm/cm ; molette = longueur, Ctrl+molette = largeur\nSurvolez le rapporteur pour l'angle ; Maj = degrés entiers\nPoint turquoise : rotation, orange : échelle, carré violet : largeur\n✕ rouge pour retirer (tactile ; clic droit aussi)",
        "Pase sobre la regla para mm/cm; rueda = longitud, Ctrl+rueda = ancho\nPase sobre el transportador para el ángulo; Mayús = grados enteros\nPunto turquesa: girar, naranja: escalar, cuadrado morado: ancho\n✕ rojo para quitar (táctil; clic derecho también)",
        "Lineal überfahren für mm/cm; Rad = Länge, Strg+Rad = Breite\nWinkelmesser überfahren für den Winkel; Umschalt = ganze Grad\nTürkiser Punkt dreht, oranger skaliert, violettes Quadrat = Breite\nRotes ✕ entfernt (für Touch; Rechtsklick geht auch)",
        "Наведите на линейку для мм/см; колесо — длина, Ctrl+колесо — ширина\nНаведите на транспортир для угла; Shift — целые градусы\nБирюзовая точка вращает, оранжевая масштабирует, фиолетовый квадрат — ширина\nКрасный ✕ убирает (для сенсора; ПКМ тоже)",
        "자에 올리면 mm/cm 표시, 휠로 길이, Ctrl+휠로 폭 조절\n각도기에 올리면 각도 표시, Shift로 정수 각도 스냅\n청록 점 회전, 주황 점 크기, 보라 사각형 폭\n빨간 ✕ 제거 (터치용, 우클릭도 가능)",
        "定規にホバーで mm/cm、ホイールで長さ、Ctrl+ホイールで幅\n分度器にホバーで角度、Shift で整数度スナップ\n青緑の点は回転、橙は拡大縮小、紫の四角は幅\n赤い ✕ で削除（タッチ用・右クリックも可）",
    ),
    "ruler_scale_dpi": ("直尺比例：DPI 估算", "Ruler scale: estimated from DPI", "Échelle : estimée via DPI", "Escala: estimada por DPI", "Maßstab: aus DPI geschätzt", "Масштаб: оценка по DPI", "자 배율: DPI 추정", "定規倍率: DPI 推定"),
    "calibrated_source": ("已校准", "calibrated", "calibré", "calibrado", "kalibriert", "откалибровано", "보정됨", "校正済み"),
    "dpi_source": ("DPI 估算", "DPI estimate", "estimation DPI", "estimación DPI", "DPI-Schätzung", "оценка по DPI", "DPI 추정", "DPI 推定"),
    "ruler_scale_value": ("直尺比例：{source} · {ratio} px/mm", "Ruler scale: {source} · {ratio} px/mm", "Échelle : {source} · {ratio} px/mm", "Escala: {source} · {ratio} px/mm", "Maßstab: {source} · {ratio} px/mm", "Масштаб: {source} · {ratio} px/mm", "자 배율: {source} · {ratio} px/mm", "定規倍率: {source} · {ratio} px/mm"),
    "calibrate_screen": ("校准当前屏幕", "Calibrate this screen", "Calibrer cet écran", "Calibrar esta pantalla", "Diesen Bildschirm kalibrieren", "Калибровать этот экран", "이 화면 보정", "この画面を校正"),
    "reset_to_dpi": ("恢复 DPI 估算", "Reset to DPI estimate", "Revenir à l'estimation DPI", "Volver a estimación DPI", "Auf DPI-Schätzung zurücksetzen", "Вернуть оценку по DPI", "DPI 추정으로 복원", "DPI 推定に戻す"),
    "calibration_title": ("校准当前屏幕直尺", "Calibrate the on-screen ruler", "Calibrer la règle à l'écran", "Calibrar la regla en pantalla", "Bildschirmlineal kalibrieren", "Калибровка экранной линейки", "화면 자 보정", "画面定規の校正"),
    "calibration_reference": ("实体参考长度：", "Physical reference length:", "Longueur de référence :", "Longitud de referencia:", "Referenzlänge:", "Эталонная длина:", "실제 기준 길이:", "実物の基準長:"),
    "calibration_hint": ("将实体直尺的 0 和参考长度分别对准上方两个圆点，拖动圆点后点击应用。", "Line a real ruler's 0 mark and the reference length up with the two dots above, then apply.", "Alignez le 0 d'une règle réelle et la longueur de référence sur les deux points, puis appliquez.", "Alinee el 0 de una regla real y la longitud de referencia con los dos puntos y aplique.", "Richten Sie die 0 eines echten Lineals und die Referenzlänge an den beiden Punkten aus und übernehmen Sie.", "Совместите 0 настоящей линейки и эталонную длину с двумя точками, затем примените.", "실제 자의 0과 기준 길이를 위 두 점에 맞춘 뒤 적용하세요.", "実物の定規の 0 と基準長を上の 2 点に合わせて適用してください。"),
    "calibration_apply": ("应用校准", "Apply calibration", "Appliquer", "Aplicar", "Übernehmen", "Применить", "보정 적용", "校正を適用"),
    "calibration_guide": ("屏幕校准参考线", "Screen calibration guide", "Repère de calibration", "Guía de calibración", "Kalibrierungslinie", "Линия калибровки", "화면 보정 기준선", "画面校正の基準線"),
    "calibration_length": ("当前线长：{value} Qt 像素", "Current length: {value} Qt pixels", "Longueur : {value} pixels Qt", "Longitud: {value} píxeles Qt", "Länge: {value} Qt-Pixel", "Длина: {value} пикс. Qt", "현재 길이: {value} Qt 픽셀", "現在の長さ: {value} Qt ピクセル"),
    "ruler_length_mm": ("直尺 {value} mm", "Ruler {value} mm", "Règle {value} mm", "Regla {value} mm", "Lineal {value} mm", "Линейка {value} мм", "자 {value} mm", "定規 {value} mm"),
    "timer_preset_min": ("{value}分", "{value} min", "{value} min", "{value} min", "{value} Min", "{value} мин", "{value}분", "{value}分"),
    "calc_state_error": ("错误", "Error", "Erreur", "Error", "Fehler", "Ошибка", "오류", "エラー"),
    "calc_state_overflow": ("溢出", "Overflow", "Dépassement", "Desbordamiento", "Überlauf", "Переполнение", "오버플로", "オーバーフロー"),
    "roster_import_title": ("导入人员名单", "Import a name list", "Importer une liste", "Importar lista", "Namensliste importieren", "Импорт списка имён", "명단 가져오기", "名簿を読み込む"),
    "calibration_invalid": ("校准无效", "Invalid calibration", "Calibration invalide", "Calibración inválida", "Ungültige Kalibrierung", "Неверная калибровка", "잘못된 보정", "キャリブレーション無効"),
    "calibration_invalid_msg": ("参考线长度与实体长度计算出的比例无效，请重新校准。", "The measured ratio is invalid. Please recalibrate.", "Le rapport mesuré est invalide. Veuillez recalibrer.", "La proporción medida no es válida. Vuelva a calibrar.", "Das gemessene Verhältnis ist ungültig. Bitte neu kalibrieren.", "Измеренное соотношение недействительно. Повторите калибровку.", "측정된 비율이 유효하지 않습니다. 다시 보정하세요.", "測定比率が無効です。再キャリブレーションしてください。"),

    # ---------- 计时器 ----------
    "timer": ("计时器", "Timer", "Minuteur", "Temporizador", "Timer", "Таймер", "타이머", "タイマー"),
    "timer_up": ("正计时", "Count up", "Chronomètre", "Cronómetro", "Aufwärts", "Секундомер", "스톱워치", "カウントアップ"),
    "timer_down": ("倒计时", "Count down", "Compte à rebours", "Cuenta atrás", "Abwärts", "Обратный отсчёт", "카운트다운", "カウントダウン"),
    "timer_start": ("开始", "Start", "Démarrer", "Iniciar", "Start", "Старт", "시작", "開始"),
    "timer_pause": ("暂停", "Pause", "Pause", "Pausa", "Pause", "Пауза", "일시정지", "一時停止"),
    "timer_reset": ("重置", "Reset", "Réinitialiser", "Reiniciar", "Zurücksetzen", "Сброс", "초기화", "リセット"),

    # ---------- 点名 ----------
    "roster": ("随机点名", "Random Name", "Nom aléatoire", "Nombre aleatorio", "Zufallsname", "Случайное имя", "무작위 이름", "ランダム名簿"),
    "roster_draw": ("点名", "Draw", "Tirer", "Sortear", "Ziehen", "Выбрать", "뽑기", "抽選"),
    "roster_reset": ("重置已点", "Reset drawn", "Réinitialiser", "Reiniciar sorteados", "Gezogene zurücksetzen", "Сбросить выбранных", "뽑은 기록 초기화", "抽選済みをリセット"),
    "roster_import": ("导入名单", "Import list", "Importer", "Importar lista", "Liste importieren", "Импорт списка", "명단 가져오기", "名簿を読み込む"),
    "roster_add": ("添加", "Add", "Ajouter", "Añadir", "Hinzufügen", "Добавить", "추가", "追加"),
    "roster_delete": ("删除", "Delete", "Supprimer", "Eliminar", "Löschen", "Удалить", "삭제", "削除"),
    "roster_start_hint": ("点击「点名」开始", "Tap “Draw” to start", "Touchez « Tirer »", "Toque «Sortear»", "„Ziehen“ antippen", "Нажмите «Выбрать»", "「뽑기」를 누르세요", "「抽選」を押してください"),
    "roster_stats": ("名单 {total} 人 · 已点 {drawn}", "{total} names · {drawn} drawn", "{total} noms · {drawn} tirés", "{total} nombres · {drawn} sorteados", "{total} Namen · {drawn} gezogen", "Имён: {total} · выбрано: {drawn}", "{total}명 · {drawn}명 뽑음", "{total} 名 · 抽選済み {drawn}"),
    "roster_empty": ("请先导入名单", "Import a list first", "Importez d'abord une liste", "Importe una lista primero", "Zuerst eine Liste importieren", "Сначала импортируйте список", "먼저 명단을 가져오세요", "先に名簿を読み込んでください"),
    "roster_reset_done": ("已重置", "Reset", "Réinitialisé", "Reiniciado", "Zurückgesetzt", "Сброшено", "초기화됨", "リセットしました"),
    "roster_file_hint": ("支持 txt/csv\n一行一个姓名", "txt / csv supported\none name per line", "txt / csv acceptés\nun nom par ligne", "txt / csv admitidos\nun nombre por línea", "txt / csv möglich\nein Name pro Zeile", "txt / csv\nпо одному имени в строке", "txt / csv 지원\n한 줄에 한 명", "txt / csv 対応\n1 行に 1 名"),
    "roster_add_title": ("添加姓名", "Add a name", "Ajouter un nom", "Añadir nombre", "Name hinzufügen", "Добавить имя", "이름 추가", "名前を追加"),
    "roster_add_label": ("姓名：", "Name:", "Nom :", "Nombre:", "Name:", "Имя:", "이름:", "名前:"),
    "roster_imported": ("已导入 {count} 人", "Imported {count} names", "{count} noms importés", "Se importaron {count}", "{count} Namen importiert", "Импортировано: {count}", "{count}명 가져옴", "{count} 名を読み込みました"),

    # ---------- 计算器 ----------
    "calculator": ("计算器", "Calculator", "Calculatrice", "Calculadora", "Rechner", "Калькулятор", "계산기", "電卓"),
    "copy_result": ("复制结果", "Copy result", "Copier", "Copiar resultado", "Ergebnis kopieren", "Копировать результат", "결과 복사", "結果をコピー"),
    "calc_invalid": ("表达式无效", "Invalid expression", "Expression invalide", "Expresión no válida", "Ungültiger Ausdruck", "Неверное выражение", "잘못된 수식", "無効な式"),
    "calc_too_long": ("表达式过长", "Expression too long", "Expression trop longue", "Expresión demasiado larga", "Ausdruck zu lang", "Выражение слишком длинное", "수식이 너무 깁니다", "式が長すぎます"),
    "calc_overflow": ("结果溢出", "Result out of range", "Résultat hors limites", "Resultado fuera de rango", "Ergebnis außerhalb des Bereichs", "Результат вне диапазона", "결과 범위 초과", "結果が範囲外です"),
    "calc_error": ("计算错误", "Calculation error", "Erreur de calcul", "Error de cálculo", "Rechenfehler", "Ошибка вычисления", "계산 오류", "計算エラー"),
    "calc_unsupported": ("不支持的表达式", "Unsupported expression", "Expression non prise en charge", "Expresión no admitida", "Nicht unterstützter Ausdruck", "Неподдерживаемое выражение", "지원하지 않는 수식", "サポートされない式"),
    "calc_too_large": ("数值过大", "Number too large", "Nombre trop grand", "Número demasiado grande", "Zahl zu groß", "Слишком большое число", "숫자가 너무 큽니다", "数値が大きすぎます"),
    "calc_invalid_number": ("数值无效", "Invalid number", "Nombre invalide", "Número no válido", "Ungültige Zahl", "Недопустимое число", "잘못된 숫자", "無効な数値"),
    "calc_arithmetic": ("计算错误", "Calculation error", "Erreur de calcul", "Error de cálculo", "Rechenfehler", "Ошибка вычисления", "계산 오류", "計算エラー"),
    "calc_domain": ("数值超出函数定义域", "Value outside the function domain", "Valeur hors du domaine de la fonction", "Valor fuera del dominio de la función", "Wert außerhalb des Funktionsbereichs", "Значение вне области определения", "함수 정의역을 벗어난 값", "関数の定義域外の値です"),
    "calc_arity": ("函数参数数量错误", "Wrong number of function arguments", "Nombre incorrect d’arguments", "Número incorrecto de argumentos", "Falsche Anzahl von Funktionsargumenten", "Неверное число аргументов функции", "함수 인수 개수가 잘못되었습니다", "関数の引数の数が正しくありません"),
    "calc_invalid_mode": ("计算模式无效", "Invalid calculator mode", "Mode de calcul invalide", "Modo de cálculo no válido", "Ungültiger Rechnermodus", "Недопустимый режим калькулятора", "잘못된 계산기 모드", "無効な計算モード"),
    "calc_empty": ("请输入内容", "Enter a value", "Saisissez une valeur", "Introduzca un valor", "Wert eingeben", "Введите значение", "값을 입력하세요", "値を入力してください"),
    "calc_too_many_values": ("统计数据过多", "Too many statistics values", "Trop de valeurs statistiques", "Demasiados valores estadísticos", "Zu viele Statistikwerte", "Слишком много статистических значений", "통계 값이 너무 많습니다", "統計データが多すぎます"),
    "calc_invalid_item": ("统计数据中有无效项", "Statistics data contains an invalid item", "Les données contiennent une valeur invalide", "Los datos contienen un valor no válido", "Die Statistikdaten enthalten einen ungültigen Wert", "В статистических данных есть недопустимое значение", "통계 데이터에 잘못된 항목이 있습니다", "統計データに無効な項目があります"),
    "calc_invalid_unit": ("单位无效", "Invalid unit", "Unité invalide", "Unidad no válida", "Ungültige Einheit", "Недопустимая единица", "잘못된 단위", "無効な単位"),
    "calc_invalid_base": ("进制无效", "Invalid number base", "Base numérique invalide", "Base numérica no válida", "Ungültiges Zahlensystem", "Недопустимая система счисления", "잘못된 진법", "無効な進数"),
    "calc_invalid_digit": ("数字与所选进制不匹配", "Digit does not match the selected base", "Le chiffre ne correspond pas à la base", "El dígito no coincide con la base", "Ziffer passt nicht zum Zahlensystem", "Цифра не соответствует выбранной системе", "숫자가 선택한 진법과 맞지 않습니다", "数字が選択した進数と一致しません"),

    "calculator_mode_basic": ("基础", "Basic", "Base", "Básica", "Standard", "Обычный", "기본", "基本"),
    "calculator_mode_scientific": ("科学", "Scientific", "Scientifique", "Científica", "Wissenschaftlich", "Инженерный", "공학", "関数"),
    "calculator_mode_unit": ("单位", "Units", "Unités", "Unidades", "Einheiten", "Единицы", "단위", "単位"),
    "calculator_mode_statistics": ("统计", "Statistics", "Statistiques", "Estadística", "Statistik", "Статистика", "통계", "統計"),
    "calculator_mode_base": ("进制", "Bases", "Bases", "Bases", "Zahlensysteme", "Системы", "진법", "進数"),
    "calculator_history": ("历史", "History", "Historique", "Historial", "Verlauf", "История", "기록", "履歴"),
    "calculator_unit_use_source": ("用所选单位继续换算", "Use selected as source", "Utiliser la sélection comme source", "Usar selección como origen", "Auswahl als Quelle verwenden", "Выбрать исходной единицей", "선택한 단위를 원본으로 사용", "選択した単位を変換元にする"),
    "calculator_invalid_item": ("第 {index} 项数据无效", "Invalid data item {index}", "Valeur {index} invalide", "Dato {index} no válido", "Ungültiger Datenwert {index}", "Недопустимое значение № {index}", "{index}번째 데이터가 잘못되었습니다", "{index}番目のデータが無効です"),
    "calculator_copy_input": ("复制输入", "Copy input", "Copier l’entrée", "Copiar entrada", "Eingabe kopieren", "Копировать ввод", "입력 복사", "入力をコピー"),
    "calculator_copy_equation": ("复制算式与结果", "Copy equation and result", "Copier le calcul et le résultat", "Copiar operación y resultado", "Ausdruck und Ergebnis kopieren", "Копировать выражение и результат", "수식과 결과 복사", "式と結果をコピー"),
    "calculator_save_result": ("保存结果", "Save result", "Enregistrer le résultat", "Guardar resultado", "Ergebnis speichern", "Сохранить результат", "결과 저장", "結果を保存"),
    "calculator_calculate": ("计算", "Calculate", "Calculer", "Calcular", "Berechnen", "Вычислить", "계산", "計算"),
    "calculator_statistics_placeholder": ("输入数字；可用空格、换行、分号或逗号分隔", "Enter numbers separated by spaces, lines, semicolons, or commas", "Saisissez des nombres séparés par des espaces, lignes, points-virgules ou virgules", "Introduzca números separados por espacios, líneas, punto y coma o comas", "Zahlen durch Leerzeichen, Zeilen, Semikolon oder Komma trennen", "Введите числа через пробел, новую строку, точку с запятой или запятую", "숫자를 공백, 줄바꿈, 세미콜론 또는 쉼표로 구분하세요", "数値を空白、改行、セミコロン、またはカンマで区切って入力"),
    "calculator_unit_length": ("长度", "Length", "Longueur", "Longitud", "Länge", "Длина", "길이", "長さ"),
    "calculator_unit_area": ("面积", "Area", "Surface", "Área", "Fläche", "Площадь", "넓이", "面積"),
    "calculator_unit_volume": ("体积", "Volume", "Volume", "Volumen", "Volumen", "Объём", "부피", "体積"),
    "calculator_unit_mass": ("质量", "Mass", "Masse", "Masa", "Masse", "Масса", "질량", "質量"),
    "calculator_unit_temperature": ("温度", "Temperature", "Température", "Temperatura", "Temperatur", "Температура", "온도", "温度"),
    "calculator_unit_time": ("时间", "Time", "Temps", "Tiempo", "Zeit", "Время", "시간", "時間"),
    "calculator_unit_speed": ("速度", "Speed", "Vitesse", "Velocidad", "Geschwindigkeit", "Скорость", "속도", "速度"),
    "calculator_unit_angle": ("角度", "Angle", "Angle", "Ángulo", "Winkel", "Угол", "각도", "角度"),
    "calculator_stat_count": ("数量", "Count", "Nombre", "Cantidad", "Anzahl", "Количество", "개수", "個数"),
    "calculator_stat_sum": ("总和", "Sum", "Somme", "Suma", "Summe", "Сумма", "합계", "合計"),
    "calculator_stat_mean": ("均值", "Mean", "Moyenne", "Media", "Mittelwert", "Среднее", "평균", "平均"),
    "calculator_stat_median": ("中位数", "Median", "Médiane", "Mediana", "Median", "Медиана", "중앙값", "中央値"),
    "calculator_stat_minimum": ("最小值", "Minimum", "Minimum", "Mínimo", "Minimum", "Минимум", "최솟값", "最小値"),
    "calculator_stat_maximum": ("最大值", "Maximum", "Maximum", "Máximo", "Maximum", "Максимум", "최댓값", "最大値"),
    "calculator_stat_range": ("极差", "Range", "Étendue", "Rango", "Spannweite", "Размах", "범위", "範囲"),
    "calculator_stat_variance": ("总体方差", "Population variance", "Variance de population", "Varianza poblacional", "Populationsvarianz", "Дисперсия совокупности", "모분산", "母分散"),
    "calculator_stat_stddev": ("总体标准差", "Population standard deviation", "Écart type de population", "Desviación estándar poblacional", "Populationsstandardabweichung", "Стандартное отклонение совокупности", "모표준편차", "母標準偏差"),
    "calculator_history_search": ("搜索历史", "Search history", "Rechercher dans l’historique", "Buscar en el historial", "Verlauf durchsuchen", "Поиск в истории", "기록 검색", "履歴を検索"),
    "calculator_history_all": ("全部模式", "All modes", "Tous les modes", "Todos los modos", "Alle Modi", "Все режимы", "모든 모드", "すべてのモード"),
    "calculator_history_restore": ("恢复", "Restore", "Restaurer", "Restaurar", "Wiederherstellen", "Восстановить", "복원", "復元"),
    "calculator_history_delete": ("删除", "Delete", "Supprimer", "Eliminar", "Löschen", "Удалить", "삭제", "削除"),
    "calculator_history_clear": ("清空历史", "Clear history", "Effacer l’historique", "Borrar historial", "Verlauf löschen", "Очистить историю", "기록 지우기", "履歴を消去"),
    "calculator_history_read_error": ("历史文件损坏；在明确清空前不会覆盖", "History file is damaged and will not be overwritten until you clear it", "Le fichier d’historique est endommagé et ne sera pas remplacé avant son effacement", "El archivo de historial está dañado y no se sobrescribirá hasta que lo borre", "Die Verlaufsdatei ist beschädigt und wird erst nach dem Löschen überschrieben", "Файл истории повреждён и не будет перезаписан до очистки", "기록 파일이 손상되어 명시적으로 지우기 전에는 덮어쓰지 않습니다", "履歴ファイルが破損しています。明示的に消去するまで上書きしません"),
    "calculator_history_write_error": ("无法保存计算历史", "Could not save calculator history", "Impossible d’enregistrer l’historique", "No se pudo guardar el historial", "Rechnerverlauf konnte nicht gespeichert werden", "Не удалось сохранить историю калькулятора", "계산 기록을 저장할 수 없습니다", "計算履歴を保存できません"),
    "calculator_settings": ("计算器设置", "Calculator settings", "Paramètres de la calculatrice", "Ajustes de la calculadora", "Rechnereinstellungen", "Настройки калькулятора", "계산기 설정", "電卓の設定"),
    "calculator_history_retention": ("历史保存周期", "History retention", "Conservation de l’historique", "Conservación del historial", "Aufbewahrung des Verlaufs", "Срок хранения истории", "기록 보관 기간", "履歴の保存期間"),
    "calculator_history_retention_hint": ('默认仅保留本次会话历史。', 'Keeps this session’s history by default.', 'Conserve l’historique de cette session par défaut.', 'Conserva el historial de esta sesión por defecto.', 'Standardmäßig bleibt nur der Verlauf dieser Sitzung.', 'По умолчанию сохраняет историю только этой сессии.', '기본적으로 이번 세션의 기록만 유지합니다.', '既定では今回のセッション履歴のみ保持します。'),
    "calculator_retention_session": ("本次会话", "This session", "Cette session", "Esta sesión", "Diese Sitzung", "Текущий сеанс", "현재 세션", "現在のセッション"),
    "calculator_retention_1d": ("1 天", "1 day", "1 jour", "1 día", "1 Tag", "1 день", "1일", "1 日"),
    "calculator_retention_7d": ("7 天", "7 days", "7 jours", "7 días", "7 Tage", "7 дней", "7일", "7 日"),
    "calculator_retention_30d": ("30 天", "30 days", "30 jours", "30 días", "30 Tage", "30 дней", "30일", "30 日"),
    "calculator_retention_forever": ("永久", "Forever", "Toujours", "Siempre", "Unbegrenzt", "Всегда", "영구", "無期限"),

    # ---------- 文本 ----------
    "text_input_title": ("输入文字", "Enter text", "Saisir le texte", "Escribir texto", "Text eingeben", "Введите текст", "텍스트 입력", "テキストを入力"),
    "text_input_label": ("文字内容：", "Text:", "Texte :", "Texto:", "Text:", "Текст:", "내용:", "内容:"),
    "text_editor_title": ("文字 / 公式", "Text / formula", "Texte / formule", "Texto / fórmula",
                          "Text / Formel", "Текст / формула", "텍스트 / 수식", "テキスト / 数式"),
    "text_done": ("完成", "Done", "Terminé", "Listo", "Fertig", "Готово", "완료", "完了"),
    "text_newline": ("换行", "New line", "Nouvelle ligne", "Nueva línea",
                     "Neue Zeile", "Новая строка", "줄 바꿈", "改行"),
    "text_backspace": ("退格", "Backspace", "Retour", "Retroceso",
                       "Rücktaste", "Забой", "백스페이스", "後退"),
    "text_keyboard": ("键盘", "Keyboard", "Clavier", "Teclado",
                      "Tastatur", "Клавиатура", "키보드", "キーボード"),
    "text_keyboard_missing": ("Windows 屏幕键盘没有出现，可以重试。", "The Windows on-screen keyboard did not appear. Try again.",
                              "Le clavier visuel Windows ne s’est pas affiché. Réessayez.",
                              "No apareció el teclado en pantalla de Windows. Inténtalo de nuevo.",
                              "Die Windows-Bildschirmtastatur ist nicht erschienen. Versuchen Sie es erneut.",
                              "Экранная клавиатура Windows не появилась. Повторите попытку.",
                              "Windows 화상 키보드가 나타나지 않았습니다. 다시 시도하세요.",
                              "Windows のスクリーンキーボードが表示されませんでした。もう一度お試しください。"),
    "text_keyboard_no_touch": ("本机无触摸屏，系统不弹出触摸键盘；已尝试屏幕键盘",
                               "No touch screen: Windows withholds the touch keyboard. Tried the On-Screen Keyboard instead.",
                               "Pas d'écran tactile : Windows retient le clavier tactile. Clavier visuel essayé à la place.",
                               "Sin pantalla táctil: Windows retiene el teclado táctil. Se intentó el teclado en pantalla.",
                               "Kein Touchscreen: Windows hält die Touch-Tastatur zurück. Bildschirmtastatur versucht.",
                               "Нет сенсорного экрана: Windows не показывает сенсорную клавиатуру. Использована экранная.",
                               "터치 스크린이 없어 Windows가 터치 키보드를 표시하지 않습니다. 화상 키보드를 시도했습니다.",
                               "タッチスクリーンがないため、Windows はタッチキーボードを表示しません。スクリーンキーボードを試しました。"),
    "sym_group_greek": ("希腊字母", "Greek", "Grec", "Griego", "Griechisch",
                        "Греческие", "그리스 문자", "ギリシャ文字"),
    "sym_group_operator": ("运算符", "Operators", "Opérateurs", "Operadores",
                           "Operatoren", "Операторы", "연산자", "演算子"),
    "sym_group_relation": ("集合与逻辑", "Sets & logic", "Ensembles et logique",
                           "Conjuntos y lógica", "Mengen & Logik",
                           "Множества и логика", "집합과 논리", "集合と論理"),
    "sym_group_calculus": ("微积分", "Calculus", "Analyse", "Cálculo",
                           "Analysis", "Анализ", "미적분", "微積分"),
    "sym_group_structure": ("公式结构", "Structures", "Structures", "Estructuras",
                            "Strukturen", "Структуры", "구조", "構造"),

    # ---------- 文件 ----------
    "file": ("文件", "File", "Fichier", "Archivo", "Datei", "Файл", "파일", "ファイル"),
    "project_group": ("项目", "Project", "Projet", "Proyecto", "Projekt", "Проект", "프로젝트", "プロジェクト"),
    "import_group": ("导入", "Import", "Importer", "Importar", "Import", "Импорт", "가져오기", "読み込み"),
    "export_group": ("导出", "Export", "Exporter", "Exportar", "Export", "Экспорт", "내보내기", "書き出し"),
    "save_project_as": ("另存为", "Save As", "Enregistrer sous", "Guardar como", "Speichern unter", "Сохранить как", "다른 이름으로 저장", "名前を付けて保存"),

    # ---------- 导入 / 导出 ----------
    "export": ("导出", "Export", "Exporter", "Exportar", "Exportieren", "Экспорт", "내보내기", "エクスポート"),
    "export_format": ("选择导出格式", "Choose export format", "Choisir le format", "Elegir formato", "Exportformat wählen", "Формат экспорта", "내보내기 형식", "形式を選択"),
    "export_png": ("PNG 图片", "PNG Image", "Image PNG", "Imagen PNG", "PNG-Bild", "PNG-изображение", "PNG 이미지", "PNG 画像"),
    "export_pdf": ("PDF 文档", "PDF Document", "Document PDF", "Documento PDF", "PDF-Dokument", "PDF-документ", "PDF 문서", "PDF 文書"),
    "export_svg": ("SVG 矢量图", "SVG Vector", "Vectoriel SVG", "Vector SVG", "SVG-Vektor", "SVG-вектор", "SVG 벡터", "SVG ベクター"),
    "export_eps": ("EPS 矢量图", "EPS Vector", "Vectoriel EPS", "Vector EPS", "EPS-Vektor", "EPS-вектор", "EPS 벡터", "EPS ベクター"),
    "export_done": ("导出完成", "Export complete", "Export terminé", "Exportación completa", "Export abgeschlossen", "Экспорт завершён", "내보내기 완료", "エクスポート完了"),
    "export_failed": ("导出失败", "Export failed", "Échec de l'export", "Error al exportar", "Export fehlgeschlagen", "Ошибка экспорта", "내보내기 실패", "エクスポート失敗"),
    "export_png_summary": ("已导出 {count} 张 PNG\n{path}", "Exported {count} PNG file(s)\n{path}", "{count} PNG exporté(s)\n{path}", "Se exportaron {count} PNG\n{path}", "{count} PNG exportiert\n{path}", "Экспортировано PNG: {count}\n{path}", "PNG {count}개 내보냄\n{path}", "PNG {count} 件を出力\n{path}"),
    "export_pdf_summary": ("已导出 {count} 页 PDF\n{path}", "Exported {count}-page PDF\n{path}", "PDF de {count} page(s) exporté\n{path}", "PDF de {count} página(s)\n{path}", "{count}-seitiges PDF exportiert\n{path}", "PDF на {count} стр.\n{path}", "{count}페이지 PDF 내보냄\n{path}", "{count} ページの PDF を出力\n{path}"),
    "export_svg_summary": ("已导出 {count} 个 SVG\n{path}", "Exported {count} SVG file(s)\n{path}", "{count} SVG exporté(s)\n{path}", "Se exportaron {count} SVG\n{path}", "{count} SVG exportiert\n{path}", "Экспортировано SVG: {count}\n{path}", "SVG {count}개 내보냄\n{path}", "SVG {count} 件を出力\n{path}"),
    "export_eps_summary": ("已导出 {count} 个 EPS\n{path}", "Exported {count} EPS file(s)\n{path}", "{count} EPS exporté(s)\n{path}", "Se exportaron {count} EPS\n{path}", "{count} EPS exportiert\n{path}", "Экспортировано EPS: {count}\n{path}", "EPS {count}개 내보냄\n{path}", "EPS {count} 件を出力\n{path}"),
    "export_hint": ("白板：逐页导出（含页码）\n批注：截取屏幕\nSVG/EPS 为矢量，可再编辑", "Whiteboard: page by page (with numbers)\nAnnotate: screen capture\nSVG/EPS are vector and stay editable", "Tableau : page par page (numérotées)\nAnnotation : capture\nSVG/EPS restent vectoriels", "Pizarra: página a página (numeradas)\nAnotar: captura\nSVG/EPS son vectoriales", "Whiteboard: seitenweise (nummeriert)\nAnnotieren: Screenshot\nSVG/EPS bleiben vektoriell", "Доска: постранично (с номерами)\nАннотация: снимок\nSVG/EPS — вектор", "화이트보드: 페이지별 (번호 포함)\n주석: 화면 캡처\nSVG/EPS는 벡터", "ホワイトボード: ページごと (番号付き)\n注釈: 画面キャプチャ\nSVG/EPS はベクター"),
    "export_whiteboard_only": (
        "SVG/EPS 矢量导出仅支持白板模式（逐页）。\n批注模式请使用 PNG / PDF（屏幕截屏导出）。",
        "SVG/EPS vector export is only available in whiteboard mode (page by page).\nFor annotation mode use PNG / PDF (screen capture).",
        "L'export vectoriel SVG/EPS n'est disponible qu'en mode tableau (page par page).\nEn mode annotation, utilisez PNG / PDF (capture d'écran).",
        "La exportación vectorial SVG/EPS solo está disponible en modo pizarra (página a página).\nEn modo anotación use PNG / PDF (captura de pantalla).",
        "SVG/EPS-Vektor-Export nur im Whiteboard-Modus (seitenweise) verfügbar.\nIm Annotationsmodus PNG / PDF verwenden (Bildschirmaufnahme).",
        "Векторный экспорт SVG/EPS доступен только в режиме доски (постранично).\nВ режиме аннотаций используйте PNG / PDF (снимок экрана).",
        "SVG/EPS 벡터 내보내기는 화이트보드 모드(페이지별)에서만 가능합니다.\n주석 모드에서는 PNG / PDF(화면 캡처)를 사용하세요.",
        "SVG/EPS ベクター書き出しはホワイトボードモード（ページごと）のみ可能です。\n注釈モードでは PNG / PDF（画面キャプチャ）をご利用ください。",
    ),
    "import_media": ("导入图片/PDF", "Import image / PDF", "Importer image / PDF", "Importar imagen / PDF", "Bild / PDF importieren", "Импорт изображения / PDF", "이미지/PDF 가져오기", "画像/PDF を読み込む"),
    "import_media_filter": ("图片与 PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;图片 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF 文档 (*.pdf);;所有文件 (*.*)", "Images and PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;All files (*.*)", "Images et PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Images (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;Tous (*.*)", "Imágenes y PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Imágenes (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;Todos (*.*)", "Bilder und PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Bilder (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;Alle (*.*)", "Изображения и PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;Изображения (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;Все файлы (*.*)", "이미지 및 PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;이미지 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;모든 파일 (*.*)", "画像と PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;画像 (*.png *.jpg *.jpeg *.bmp *.gif *.webp);;PDF (*.pdf);;すべて (*.*)"),
    "import_done": ("导入完成", "Import complete", "Import terminé", "Importación completa", "Import abgeschlossen", "Импорт завершён", "가져오기 완료", "読み込み完了"),
    "import_failed": ("导入失败", "Import failed", "Échec de l'import", "Error al importar", "Import fehlgeschlagen", "Ошибка импорта", "가져오기 실패", "インポート失敗"),
    "import_image_summary": ("已插入图片：{name}", "Inserted image: {name}", "Image insérée : {name}", "Imagen insertada: {name}", "Bild eingefügt: {name}", "Вставлено изображение: {name}", "이미지 삽입됨: {name}", "画像を挿入: {name}"),
    "import_pdf_summary": ("已导入 PDF {count} 页：{name}", "Imported {count} PDF page(s): {name}", "{count} page(s) PDF importée(s) : {name}", "Se importaron {count} páginas PDF: {name}", "{count} PDF-Seite(n) importiert: {name}", "Импортировано страниц PDF: {count} — {name}", "PDF {count}페이지 가져옴: {name}", "PDF {count} ページを読み込み: {name}"),
    "import_pdf_unsupported": ("当前环境缺少 PyQt6 的 QtPdf 模块，无法导入 PDF。可改为先把 PDF 导出成图片再导入。", "This build has no QtPdf module, so PDF import is unavailable. Export the PDF to images first.", "Ce build n'a pas QtPdf : import PDF indisponible. Convertissez d'abord le PDF en images.", "Esta compilación no incluye QtPdf: no se puede importar PDF. Conviértalo a imágenes primero.", "Dieser Build hat kein QtPdf-Modul, daher kein PDF-Import. Wandeln Sie das PDF zuerst in Bilder um.", "В этой сборке нет модуля QtPdf, импорт PDF недоступен. Сначала преобразуйте PDF в изображения.", "이 빌드에는 QtPdf 모듈이 없어 PDF를 가져올 수 없습니다. 먼저 이미지로 변환하세요.", "このビルドには QtPdf がないため PDF を読み込めません。先に画像へ変換してください。"),
    "import_pdf_pages_limited": ("PDF 页数较多，仅导入前 {count} 页。", "The PDF is long; only the first {count} pages were imported.", "PDF long : seules les {count} premières pages ont été importées.", "El PDF es largo; solo se importaron las primeras {count} páginas.", "Das PDF ist lang; nur die ersten {count} Seiten wurden importiert.", "PDF большой: импортированы первые {count} страниц.", "PDF가 길어 처음 {count}페이지만 가져왔습니다.", "PDF が長いため最初の {count} ページのみ読み込みました。"),

    # ---------- 项目文件 ----------
    "save_project": ("保存项目", "Save project", "Enregistrer le projet", "Guardar proyecto", "Projekt speichern", "Сохранить проект", "프로젝트 저장", "プロジェクトを保存"),
    "open_project": ("打开项目", "Open project", "Ouvrir un projet", "Abrir proyecto", "Projekt öffnen", "Открыть проект", "프로젝트 열기", "プロジェクトを開く"),
    "project_filter_save": ("MyScreenDraw 项目 (*.msd);;JSON 文件 (*.json)", "MyScreenDraw project (*.msd);;JSON file (*.json)", "Projet MyScreenDraw (*.msd);;Fichier JSON (*.json)", "Proyecto MyScreenDraw (*.msd);;Archivo JSON (*.json)", "MyScreenDraw-Projekt (*.msd);;JSON-Datei (*.json)", "Проект MyScreenDraw (*.msd);;Файл JSON (*.json)", "MyScreenDraw 프로젝트 (*.msd);;JSON 파일 (*.json)", "MyScreenDraw プロジェクト (*.msd);;JSON ファイル (*.json)"),
    "project_filter_open": ("MyScreenDraw 项目 (*.msd *.json)", "MyScreenDraw project (*.msd *.json)", "Projet MyScreenDraw (*.msd *.json)", "Proyecto MyScreenDraw (*.msd *.json)", "MyScreenDraw-Projekt (*.msd *.json)", "Проект MyScreenDraw (*.msd *.json)", "MyScreenDraw 프로젝트 (*.msd *.json)", "MyScreenDraw プロジェクト (*.msd *.json)"),
    "roster_filter": ("文本/CSV (*.txt *.csv);;所有文件 (*.*)", "Text / CSV (*.txt *.csv);;All files (*.*)", "Texte / CSV (*.txt *.csv);;Tous (*.*)", "Texto / CSV (*.txt *.csv);;Todos (*.*)", "Text / CSV (*.txt *.csv);;Alle (*.*)", "Текст / CSV (*.txt *.csv);;Все файлы (*.*)", "텍스트/CSV (*.txt *.csv);;모든 파일 (*.*)", "テキスト/CSV (*.txt *.csv);;すべて (*.*)"),

    # ---------- 错误与提示 ----------
    "save_failed": ("保存失败", "Save failed", "Échec de l'enregistrement", "Error al guardar", "Speichern fehlgeschlagen", "Ошибка сохранения", "저장 실패", "保存に失敗"),
    "open_failed": ("打开失败", "Open failed", "Échec de l'ouverture", "Error al abrir", "Öffnen fehlgeschlagen", "Ошибка открытия", "열기 실패", "開くに失敗"),
    "restore_failed": ("恢复失败", "Restore failed", "Échec de la restauration", "Error al restaurar", "Wiederherstellen fehlgeschlagen", "Ошибка восстановления", "복원 실패", "復元失敗"),
    "restore_autosave": ("恢复自动保存", "Restore autosave", "Restaurer la sauvegarde auto", "Restaurar autoguardado", "Autosave wiederherstellen", "Восстановить автосохранение", "자동 저장 복원", "自動保存を復元"),
    "no_screen": ("没有可用的屏幕用于截图", "No screen available for capture", "Aucun écran disponible", "No hay pantalla disponible", "Kein Bildschirm verfügbar", "Нет экрана для захвата", "캡처할 화면이 없습니다", "キャプチャできる画面がありません"),

    # 具体错误原因：给用户可执行的下一步，而不是抛 Python 异常文本
    "err_file_missing": ("找不到文件：\n{path}\n\n它可能已被移动、重命名或删除。", "File not found:\n{path}\n\nIt may have been moved, renamed or deleted.", "Fichier introuvable :\n{path}\n\nIl a pu être déplacé, renommé ou supprimé.", "Archivo no encontrado:\n{path}\n\nPuede haberse movido, renombrado o eliminado.", "Datei nicht gefunden:\n{path}\n\nSie wurde evtl. verschoben, umbenannt oder gelöscht.", "Файл не найден:\n{path}\n\nВозможно, он перемещён, переименован или удалён.", "파일을 찾을 수 없습니다:\n{path}\n\n이동, 이름 변경 또는 삭제되었을 수 있습니다.", "ファイルが見つかりません:\n{path}\n\n移動・改名・削除された可能性があります。"),
    "err_permission": ("没有权限访问：\n{path}\n\n请把程序或文件放到有写入权限的位置（例如桌面或 D 盘），\n避免使用 C:\\Program Files。", "Permission denied:\n{path}\n\nPut the program or file somewhere writable (Desktop or another drive)\nrather than C:\\Program Files.", "Accès refusé :\n{path}\n\nPlacez le programme ou le fichier dans un dossier accessible en écriture,\npas dans C:\\Program Files.", "Permiso denegado:\n{path}\n\nColoque el programa o archivo en una ubicación con permiso de escritura,\nno en C:\\Program Files.", "Zugriff verweigert:\n{path}\n\nLegen Sie Programm oder Datei an einen beschreibbaren Ort,\nnicht nach C:\\Program Files.", "Отказано в доступе:\n{path}\n\nПоместите программу или файл в доступную для записи папку,\nа не в C:\\Program Files.", "권한이 없습니다:\n{path}\n\n쓰기 가능한 위치(바탕화면 등)에 두세요.\nC:\\Program Files는 피하세요.", "アクセスできません:\n{path}\n\n書き込み可能な場所に置いてください。\nC:\\Program Files は避けてください。"),
    "err_disk_full": ("磁盘空间不足，无法写入：\n{path}", "Not enough disk space to write:\n{path}", "Espace disque insuffisant :\n{path}", "Espacio en disco insuficiente:\n{path}", "Nicht genug Speicherplatz:\n{path}", "Недостаточно места на диске:\n{path}", "디스크 공간이 부족합니다:\n{path}", "ディスク容量が不足しています:\n{path}"),
    "err_io": ("读写文件时出错：\n{path}\n\n{detail}", "Error while reading or writing:\n{path}\n\n{detail}", "Erreur de lecture/écriture :\n{path}\n\n{detail}", "Error de lectura/escritura:\n{path}\n\n{detail}", "Fehler beim Lesen/Schreiben:\n{path}\n\n{detail}", "Ошибка чтения/записи:\n{path}\n\n{detail}", "읽기/쓰기 오류:\n{path}\n\n{detail}", "読み書きエラー:\n{path}\n\n{detail}"),
    "err_bad_json": ("文件格式不正确，无法解析：\n{path}\n\n它可能不是 MyScreenDraw 项目文件，或已损坏。", "This file is not valid and cannot be parsed:\n{path}\n\nIt may not be a MyScreenDraw project, or it is damaged.", "Fichier illisible :\n{path}\n\nCe n'est peut-être pas un projet MyScreenDraw, ou il est endommagé.", "Archivo no válido:\n{path}\n\nPuede no ser un proyecto MyScreenDraw o estar dañado.", "Datei ungültig:\n{path}\n\nEvtl. kein MyScreenDraw-Projekt oder beschädigt.", "Файл повреждён или не читается:\n{path}\n\nВозможно, это не проект MyScreenDraw.", "파일을 해석할 수 없습니다:\n{path}\n\nMyScreenDraw 프로젝트가 아니거나 손상되었습니다.", "ファイルを解析できません:\n{path}\n\nMyScreenDraw のプロジェクトでないか破損しています。"),
    "err_invalid_project": ("项目内容不合法：\n{detail}\n\n为避免载入损坏的数据，本次打开已取消。", "The project contents are invalid:\n{detail}\n\nOpening was cancelled so no damaged data is loaded.", "Contenu de projet invalide :\n{detail}\n\nOuverture annulée.", "Contenido de proyecto no válido:\n{detail}\n\nSe canceló la apertura.", "Projektinhalt ungültig:\n{detail}\n\nÖffnen abgebrochen.", "Недопустимое содержимое проекта:\n{detail}\n\nОткрытие отменено.", "프로젝트 내용이 올바르지 않습니다:\n{detail}\n\n열기를 취소했습니다.", "プロジェクトの内容が不正です:\n{detail}\n\n読み込みを中止しました。"),
    "err_file_too_large": ("文件过大，已拒绝打开：\n{path}\n\n上限为 {limit}。", "File too large, refused:\n{path}\n\nThe limit is {limit}.", "Fichier trop volumineux :\n{path}\n\nLimite : {limit}.", "Archivo demasiado grande:\n{path}\n\nLímite: {limit}.", "Datei zu groß:\n{path}\n\nGrenze: {limit}.", "Файл слишком большой:\n{path}\n\nПредел: {limit}.", "파일이 너무 큽니다:\n{path}\n\n한도: {limit}.", "ファイルが大きすぎます:\n{path}\n\n上限: {limit}。"),
    "err_unsupported_image": ("无法识别这张图片：\n{path}\n\n请改用 PNG、JPG、BMP、GIF 或 WEBP。", "This image could not be read:\n{path}\n\nTry PNG, JPG, BMP, GIF or WEBP.", "Image illisible :\n{path}\n\nEssayez PNG, JPG, BMP, GIF ou WEBP.", "No se pudo leer la imagen:\n{path}\n\nUse PNG, JPG, BMP, GIF o WEBP.", "Bild nicht lesbar:\n{path}\n\nVersuchen Sie PNG, JPG, BMP, GIF oder WEBP.", "Не удалось прочитать изображение:\n{path}\n\nИспользуйте PNG, JPG, BMP, GIF или WEBP.", "이미지를 읽을 수 없습니다:\n{path}\n\nPNG, JPG, BMP, GIF, WEBP를 사용하세요.", "画像を読み込めません:\n{path}\n\nPNG・JPG・BMP・GIF・WEBP をお試しください。"),
    "err_window_create": ("窗口创建失败：{detail}\n\n请尝试重启程序；若反复出现，请附上 data/app.log 反馈。", "Could not create the window: {detail}\n\nRestart the program; if it keeps happening, report it with data/app.log.", "Échec de création de fenêtre : {detail}\n\nRedémarrez ; si cela persiste, joignez data/app.log.", "No se pudo crear la ventana: {detail}\n\nReinicie; si persiste, adjunte data/app.log.", "Fenster konnte nicht erstellt werden: {detail}\n\nNeu starten; bei Wiederholung data/app.log melden.", "Не удалось создать окно: {detail}\n\nПерезапустите; если повторяется, приложите data/app.log.", "창을 만들 수 없습니다: {detail}\n\n재시작하세요. 반복되면 data/app.log와 함께 알려주세요.", "ウィンドウを作成できません: {detail}\n\n再起動してください。繰り返す場合は data/app.log を添えてご報告ください。"),
}


# Classroom preferences added in 6.0.0.
_BASE.update({'release_notice_title': ('欢迎使用 MyScreenDraw', 'Welcome to MyScreenDraw', 'Bienvenue dans MyScreenDraw', 'Bienvenido a MyScreenDraw', 'Willkommen bei MyScreenDraw', 'Добро пожаловать в MyScreenDraw', 'MyScreenDraw에 오신 것을 환영합니다', 'MyScreenDraw へようこそ'), 'release_notice_message': ('MyScreenDraw 是开源免费软件。项目地址：\nhttps://github.com/wcr20140908/MyScreenDraw\n若您通过付费代装或有偿协助获得本软件，相关服务由提供方负责。遇到问题请优先联系该服务提供方；请勿将第三方收费视为本项目官方收费。', 'MyScreenDraw is free and open source. Project:\nhttps://github.com/wcr20140908/MyScreenDraw\nIf you paid for installation or assistance, that service is the responsibility of its provider. Contact that provider for service issues; third-party charges are not official project fees.', 'MyScreenDraw est gratuit et open source. Projet :\nhttps://github.com/wcr20140908/MyScreenDraw\nSi vous avez payé une installation ou une assistance, le prestataire en est responsable. Contactez-le pour ces services ; ces frais ne sont pas ceux du projet.', 'MyScreenDraw es gratuito y de código abierto. Proyecto:\nhttps://github.com/wcr20140908/MyScreenDraw\nSi pagó por instalación o ayuda, el proveedor es responsable de ese servicio. Consulte con él; los cargos de terceros no son tarifas oficiales del proyecto.', 'MyScreenDraw ist kostenlos und quelloffen. Projekt:\nhttps://github.com/wcr20140908/MyScreenDraw\nKostenpflichtige Installation oder Hilfe liegt in der Verantwortung des jeweiligen Anbieters. Wenden Sie sich bei Servicefragen an ihn; Gebühren Dritter sind keine offiziellen Projektgebühren.', 'MyScreenDraw — бесплатная программа с открытым кодом. Проект:\nhttps://github.com/wcr20140908/MyScreenDraw\nЗа платную установку или помощь отвечает поставщик услуги. Обращайтесь к нему по вопросам обслуживания; сторонние платежи не являются платой проекту.', 'MyScreenDraw는 무료 오픈 소스 소프트웨어입니다. 프로젝트:\nhttps://github.com/wcr20140908/MyScreenDraw\n유료 설치나 지원 서비스는 해당 제공자의 책임입니다. 서비스 문제는 제공자에게 문의하세요. 제3자 요금은 프로젝트의 공식 요금이 아닙니다.', 'MyScreenDraw は無料のオープンソースソフトウェアです。\nhttps://github.com/wcr20140908/MyScreenDraw\n有料の導入・支援サービスは提供者の責任です。サービスの問題は提供者へお問い合わせください。第三者の料金は本プロジェクトの公式料金ではありません。'), 'page_pen_return': ('换页后落笔恢复批注笔', 'Restore pen after page turn', 'Rétablir le stylo après changement de page', 'Restaurar lápiz al cambiar de página', 'Stift nach Seitenwechsel wiederherstellen', 'Возвращать перо после смены страницы', '페이지 전환 후 펜 복원', 'ページ切替後にペンへ戻す'), 'page_pen_return_hint': ('白板换页后首次落笔恢复上次批注笔；主动选工具后不切换。', 'First contact after a whiteboard page turn restores your last pen. Choosing a tool cancels this.', 'Le premier contact rétablit le dernier stylo. Choisir un outil annule ce retour.', 'El primer contacto restaura el último lápiz. Elegir una herramienta cancela el cambio.', 'Die erste Berührung aktiviert den letzten Stift. Eine Werkzeugwahl hebt dies auf.', 'Первое касание возвращает последнее перо. Выбор инструмента отменяет возврат.', '첫 터치로 마지막 펜을 복원합니다. 도구를 선택하면 취소됩니다.', '最初の接触で前のペンに戻ります。ツールを選ぶと解除されます。'), 'pen_defaults_enabled': ('使用自定义笔预设', 'Use custom pen defaults', 'Utiliser les préréglages de stylo', 'Usar ajustes de lápiz personalizados', 'Eigene Stiftvorgaben verwenden', 'Использовать настройки пера', '사용자 지정 펜 기본값 사용', 'カスタムペン設定を使用'), 'pen_defaults_hint': ('切回笔时加载预设；临时调整不覆盖预设。', 'Reloads the preset when returning to a pen. Temporary changes do not overwrite it.', 'Recharge le préréglage au retour au stylo. Les changements temporaires ne le remplacent pas.', 'Carga el ajuste al volver al lápiz. Los cambios temporales no lo sobrescriben.', 'Lädt beim Stiftwechsel die Vorgabe. Temporäre Änderungen überschreiben sie nicht.', 'При возврате к перу загружает шаблон. Временные изменения его не заменяют.', '펜으로 돌아갈 때 기본값을 불러옵니다. 임시 변경은 기본값을 덮어쓰지 않습니다.', 'ペンへ戻るとプリセットを読み込みます。一時変更では上書きされません。')})

# Independent pen-default editor labels. Style/parameter wording is reused
# from the existing eight-language entries; values live in spin boxes.
_BASE.update({
    'pen_defaults_tool': ('笔型', 'Pen type', 'Type de stylo', 'Tipo de lápiz', 'Stiftart', 'Тип пера', '펜 종류', 'ペンの種類'),
    'pen_defaults_color': ('颜色', 'Color', 'Couleur', 'Color', 'Farbe', 'Цвет', '색상', '色'),
    'pen_defaults_width': ('粗细', 'Width', 'Épaisseur', 'Grosor', 'Stärke', 'Толщина', '굵기', '太さ'),
    'pen_defaults_speed_width': ('笔速影响粗细', 'Speed-based width', 'Épaisseur selon vitesse', 'Grosor por velocidad', 'Geschwindigkeitsstärke', 'Толщина от скорости', '속도 기반 굵기', '速度で太さ変化'),
    'pen_defaults_calligraphy_angle': ('笔尖角度 (°)', 'Nib angle (°)', 'Angle de plume (°)', 'Ángulo de plumilla (°)', 'Federwinkel (°)', 'Угол пера (°)', '펜촉 각도 (°)', 'ペン先の角度 (°)'),
    'pen_defaults_alpha_pct': ('透明度 (%)', 'Opacity (%)', 'Opacité (%)', 'Opacidad (%)', 'Deckkraft (%)', 'Прозрачность (%)', '투명도 (%)', '不透明度 (%)'),
    'pen_defaults_save': ('保存预设', 'Save preset', 'Enregistrer le préréglage', 'Guardar ajuste', 'Vorgabe speichern', 'Сохранить настройки', '프리셋 저장', 'プリセットを保存'),
    'pen_defaults_capture': ('捕获当前', 'Capture current', 'Capturer les réglages actuels', 'Capturar ajuste actual', 'Aktuelle Werte übernehmen', 'Взять текущие настройки', '현재 설정 가져오기', '現在の設定を取得'),
    'pen_defaults_choose_color': ('选择颜色…', 'Choose color…', 'Choisir une couleur…', 'Elegir color…', 'Farbe wählen…', 'Выбрать цвет…', '색상 선택…', '色を選択…'),
    'pen_defaults_color_hint': ('点击色块打开调色盘；色号仅供查看和复制', 'Click the swatch to choose a color; the code is read-only', 'Cliquez pour choisir une couleur ; code en lecture seule', 'Pulse la muestra para elegir; código de solo lectura', 'Farbfeld anklicken; Farbcode ist schreibgeschützt', 'Нажмите образец для выбора; код только для чтения', '색상표를 눌러 선택하세요. 색상 코드는 읽기 전용입니다', '色見本を押して選択。カラーコードは読み取り専用です'),
    'pen_defaults_invalid_color': ('请输入有效颜色后再保存。', 'Enter a valid color before saving.', 'Saisissez une couleur valide avant d’enregistrer.', 'Introduzca un color válido antes de guardar.', 'Vor dem Speichern eine gültige Farbe eingeben.', 'Перед сохранением введите допустимый цвет.', '저장하기 전에 올바른 색상을 입력하세요.', '保存する前に有効な色を入力してください。'),
    'pen_defaults_style_pen': ('普通笔', 'Pen', 'Stylo', 'Pluma', 'Stift', 'Перо', '펜', 'ペン'),
    'pen_defaults_style_fountain': ('钢笔', 'Fountain pen', 'Plume', 'Pluma estilográfica', 'Füller', 'Перьевая ручка', '만년필', '万年筆'),
    'pen_defaults_style_brush': ('毛笔', 'Brush', 'Pinceau', 'Pincel', 'Pinsel', 'Кисть', '붓', '筆'),
    'pen_defaults_style_calligraphy': ('书法笔', 'Calligraphy', 'Calligraphie', 'Caligrafía', 'Kalligrafie', 'Каллиграфия', '캘리그래피', 'カリグラフィー'),
    'pen_defaults_style_pencil': ('铅笔', 'Pencil', 'Crayon à papier', 'Lápiz', 'Bleistift', 'Карандаш', '연필', '鉛筆'),
    'pen_defaults_style_crayon': ('蜡笔', 'Crayon', 'Craie grasse', 'Crayón', 'Wachsmalstift', 'Восковой мелок', '크레용', 'クレヨン'),
    'pen_defaults_style_chalk': ('粉笔', 'Chalk', 'Craie', 'Tiza', 'Kreide', 'Мел', '분필', 'チョーク'),
    'pen_defaults_style_neon': ('霓虹笔', 'Neon', 'Néon', 'Neón', 'Neon', 'Неон', '네온', 'ネオン'),
    'pen_defaults_style_dashed': ('虚线笔', 'Dashed', 'Pointillés', 'Discontinuo', 'Gestrichelt', 'Пунктир', '점선', '破線'),
    'pen_defaults_style_rainbow': ('彩虹笔', 'Rainbow', 'Arc-en-ciel', 'Arcoíris', 'Regenbogen', 'Радуга', '무지개', 'レインボー'),
    'pen_defaults_style_arrow': ('箭头笔', 'Arrow', 'Flèche', 'Flecha', 'Pfeil', 'Стрелка', '화살표', '矢印'),
    'pen_defaults_style_marker': ('荧光笔', 'Highlighter', 'Surligneur', 'Resaltador', 'Textmarker', 'Маркер', '형광펜', '蛍光ペン'),
    'pen_defaults_style_laser': ('激光笔', 'Laser', 'Laser', 'Láser', 'Laser', 'Лазер', '레이저', 'レーザー'),
    'pen_defaults_option_taper': ('起收锋长度 (%)', 'Taper length (%)', 'Effilement (%)', 'Afinado (%)', 'Verjüngung (%)', 'Сужение (%)', '끝 가늘기 길이 (%)', '先細り長さ (%)'),
    'pen_defaults_option_pressure': ('压感强度 (%)', 'Pressure response (%)', 'Pression (%)', 'Presión (%)', 'Druckstärke (%)', 'Чувствительность (%)', '필압 반응 (%)', '筆圧反応 (%)'),
    'pen_defaults_option_nib_aspect': ('扁尖宽度 (%)', 'Flat nib width (%)', 'Largeur de plume (%)', 'Ancho de punta (%)', 'Federbreite (%)', 'Ширина пера (%)', '납작촉 너비 (%)', '平筆の幅 (%)'),
    'pen_defaults_option_density': ('颗粒覆盖率 (%)', 'Grain coverage (%)', 'Densité du grain (%)', 'Densidad (%)', 'Körnungsdichte (%)', 'Плотность зерна (%)', '입자 밀도 (%)', '粒子密度 (%)'),
    'pen_defaults_option_opacity': ('笔迹浓度 (%)', 'Ink opacity (%)', 'Opacité (%)', 'Opacidad (%)', 'Deckkraft (%)', 'Непрозрачность (%)', '잉크 불투명도 (%)', 'インク濃度 (%)'),
    'pen_defaults_option_glow_size': ('光晕宽度 (%)', 'Glow width (%)', 'Largeur du halo (%)', 'Ancho del brillo (%)', 'Leuchtbreite (%)', 'Ширина свечения (%)', '광채 너비 (%)', '発光幅 (%)'),
    'pen_defaults_option_glow_strength': ('光晕强度 (%)', 'Glow strength (%)', 'Intensité du halo (%)', 'Intensidad (%)', 'Leuchtstärke (%)', 'Сила свечения (%)', '광채 강도 (%)', '発光強度 (%)'),
    'pen_defaults_option_dash_length': ('虚线段长 (1/10 笔宽)', 'Dash length (1/10 width)', 'Tiret (1/10 largeur)', 'Trazo (1/10 ancho)', 'Strich (1/10 Breite)', 'Штрих (1/10 ширины)', '점선 길이 (너비/10)', '破線長 (幅/10)'),
    'pen_defaults_option_dash_gap': ('虚线间隔 (1/10 笔宽)', 'Dash gap (1/10 width)', 'Espace (1/10 largeur)', 'Espacio (1/10 ancho)', 'Lücke (1/10 Breite)', 'Пробел (1/10 ширины)', '점선 간격 (너비/10)', '破線間隔 (幅/10)'),
    'pen_defaults_option_hue_speed': ('变色速度 (°/100px)', 'Hue speed (°/100px)', 'Vitesse (°/100px)', 'Velocidad (°/100px)', 'Farbwechsel (°/100px)', 'Смена цвета (°/100px)', '색 변화 속도 (°/100px)', '変色速度 (°/100px)'),
    'pen_defaults_option_saturation': ('颜色饱和度 (%)', 'Saturation (%)', 'Saturation (%)', 'Saturación (%)', 'Sättigung (%)', 'Насыщенность (%)', '채도 (%)', '彩度 (%)'),
    'pen_defaults_option_head_size': ('箭头大小', 'Arrowhead size', 'Taille de flèche', 'Tamaño de punta', 'Pfeilspitze', 'Размер стрелки', '화살촉 크기', '矢じりサイズ'),
    'pen_defaults_option_head_angle': ('箭头张角 (单侧) (°)', 'Arrow half-angle (°)', 'Demi-angle (°)', 'Medio ángulo (°)', 'Halbwinkel (°)', 'Полуугол (°)', '화살촉 반각 (°)', '矢じり半角 (°)'),
})

# 6.1.0 explicit document-operation outcomes
_BASE.update({
    'document_page_progress': ('正在处理第 {index} / {total} 页', 'Processing page {index} / {total}', 'Traitement de la page {index} / {total}', 'Procesando página {index} / {total}', 'Seite {index} / {total} wird verarbeitet', 'Обработка страницы {index} / {total}', '{index} / {total}페이지 처리 중', '{index} / {total} ページを処理中'),
    'export_cancelled': ('导出已取消', 'Export cancelled', 'Export annulé', 'Exportación cancelada', 'Export abgebrochen', 'Экспорт отменён', '내보내기 취소됨', 'エクスポートをキャンセルしました'),
    'export_incomplete': ('未完整导出：已写入 {count} / {total} 页。\n已生成的文件：{path}', 'Incomplete export: wrote {count} / {total} pages.\nOutput location: {path}', 'Export incomplet : {count} / {total} pages.\nEmplacement : {path}', 'Exportación incompleta: {count} / {total} páginas.\nUbicación: {path}', 'Unvollständiger Export: {count} / {total} Seiten.\nAusgabe: {path}', 'Неполный экспорт: {count} / {total} страниц.\nПуть: {path}', '불완전한 내보내기: {count} / {total}페이지.\n출력 위치: {path}', '未完了：{count} / {total} ページを出力しました。\n出力先：{path}'),
    'export_missing_pages': ('未写入的原始页码：{pages}', 'Original pages not written: {pages}', 'Pages originales non écrites : {pages}', 'Páginas originales no escritas: {pages}', 'Nicht geschriebene Originalseiten: {pages}', 'Не записаны исходные страницы: {pages}', '저장되지 않은 원본 페이지: {pages}', '出力されなかった元のページ：{pages}'),
    'import_pdf_page_error': ('PDF 第 {index} 页导入失败：{detail}。文档未更改。', 'PDF page {index} failed: {detail}. Document unchanged.', 'Échec de la page PDF {index} : {detail}. Document inchangé.', 'Error en página PDF {index}: {detail}. Documento sin cambios.', 'PDF-Seite {index} fehlgeschlagen: {detail}. Dokument unverändert.', 'Ошибка страницы PDF {index}: {detail}. Документ не изменён.', 'PDF {index}페이지 실패: {detail}. 문서는 변경되지 않았습니다.', 'PDF {index} ページの読み込み失敗：{detail}。文書は変更されていません。'),
    'import_pdf_cancelled': ('PDF 导入已取消，原有文档未更改。', 'PDF import cancelled. Original document unchanged.', 'Import PDF annulé. Document original inchangé.', 'Importación PDF cancelada. Documento original sin cambios.', 'PDF-Import abgebrochen. Originaldokument unverändert.', 'Импорт PDF отменён. Исходный документ не изменён.', 'PDF 가져오기가 취소되었습니다. 원본 문서는 변경되지 않았습니다.', 'PDF 読み込みを中止しました。元の文書は変更されていません。'),
})

_BASE.update({
    'recovery_title': ('恢复自动保存', 'Recover autosave', 'Restaurer une sauvegarde', 'Recuperar guardado', 'Autosicherung wiederherstellen', 'Восстановить автосохранение', '자동 저장 복구', '自動保存を復元'),
    'recovery_intro': ('发现自动保存。可恢复所选版本，或暂不恢复。', 'An autosave is available. Restore a version or continue without restoring.', 'Une sauvegarde est disponible. Restaurez-la ou continuez sans restauration.', 'Hay un guardado disponible. Recupérelo o continúe sin recuperar.', 'Eine Autosicherung ist verfügbar. Wiederherstellen oder ohne Wiederherstellung fortfahren.', 'Найдено автосохранение. Восстановите версию или продолжите без восстановления.', '자동 저장이 있습니다. 복구하거나 복구하지 않고 계속하세요.', '自動保存が見つかりました。復元するか、そのまま続けられます。'),
    'recovery_restore': ('恢复', 'Restore', 'Restaurer', 'Recuperar', 'Wiederherstellen', 'Восстановить', '복구', '復元'),
    'recovery_not_now': ('暂不恢复', 'Not now', 'Pas maintenant', 'Ahora no', 'Nicht jetzt', 'Не сейчас', '나중에', '今は復元しない'),
    'recovery_advanced': ('高级选项：较早版本', 'Advanced: older versions', 'Options avancées : anciennes versions', 'Avanzado: versiones anteriores', 'Erweitert: ältere Versionen', 'Дополнительно: ранние версии', '고급: 이전 버전', '詳細：以前のバージョン'),
    'recovery_saved_pages': ('保存时间：{timestamp} · {count} 页', 'Saved: {timestamp} · {count} pages', 'Enregistré : {timestamp} · {count} pages', 'Guardado: {timestamp} · {count} páginas', 'Gespeichert: {timestamp} · {count} Seiten', 'Сохранено: {timestamp} · страниц: {count}', '저장: {timestamp} · {count}페이지', '保存日時：{timestamp} · {count} ページ'),
    'recovery_page': ('第 {number} 页', 'Page {number}', 'Page {number}', 'Página {number}', 'Seite {number}', 'Страница {number}', '{number}페이지', '{number} ページ'),
    'recovery_no_valid': ('没有可恢复的有效自动保存。', 'No valid autosave is available.', 'Aucune sauvegarde valide disponible.', 'No hay un guardado válido.', 'Keine gültige Autosicherung verfügbar.', 'Нет доступных корректных автосохранений.', '유효한 자동 저장이 없습니다.', '有効な自動保存はありません。'),
    'recovery_invalid_version': ('此版本无法打开，请选择其他版本。', 'This version could not be opened. Choose another version.', 'Impossible d’ouvrir cette version. Choisissez-en une autre.', 'No se puede abrir esta versión. Elija otra.', 'Diese Version lässt sich nicht öffnen. Bitte eine andere wählen.', 'Не удалось открыть эту версию. Выберите другую.', '이 버전을 열 수 없습니다. 다른 버전을 선택하세요.', 'このバージョンは開けません。別のバージョンを選んでください。'),
    'recovery_preview_unavailable': ('预览不可用', 'Preview unavailable', 'Aperçu indisponible', 'Vista previa no disponible', 'Vorschau nicht verfügbar', 'Предпросмотр недоступен', '미리보기 불가', 'プレビューできません'),
})

# Fixed software tutorial UI and session messages; course content is separate.
_BASE.update({
    'teaching_center_title': ('软件使用教学', 'Software tutorials', 'Tutoriels du logiciel', 'Tutoriales del programa', 'Software-Tutorials', 'Обучение работе с программой', '소프트웨어 사용 안내', 'ソフトウェアの使い方'),
    'teaching_catalog': ('教程目录', 'Tutorial catalog', 'Catalogue des tutoriels', 'Catálogo de tutoriales', 'Tutorial-Übersicht', 'Каталог руководств', '튜토리얼 목록', 'チュートリアル一覧'),
    'teaching_status': ('学习状态', 'Learning status', 'État d’avancement', 'Estado de avance', 'Lernstatus', 'Статус прохождения', '학습 상태', '学習状況'),
    'teaching_search': ('搜索课程或章节', 'Search courses or chapters', 'Rechercher des cours ou des chapitres', 'Buscar cursos o capítulos', 'Kurse oder Kapitel suchen', 'Поиск курсов или глав', '과정 또는 챕터 검색', 'コースや章を検索'),
    'teaching_filter_all': ('所有', 'All', 'Tous', 'Todos', 'Alle', 'Все', '전체', 'すべて'),
    'teaching_filter_completed': ('已完成', 'Completed', 'Terminés', 'Completados', 'Abgeschlossen', 'Завершённые', '완료', '完了'),
    'teaching_filter_unfinished': ('未完成', 'Unfinished', 'Non terminés', 'Sin completar', 'Nicht abgeschlossen', 'Незавершённые', '미완료', '未完了'),
    'teaching_course_progress': ('已完成章节 {completed}/{total}', 'Chapters completed {completed}/{total}', 'Chapitres terminés {completed}/{total}', 'Capítulos completados {completed}/{total}', 'Abgeschlossene Kapitel {completed}/{total}', 'Завершено глав {completed}/{total}', '완료한 챕터 {completed}/{total}', '完了した章 {completed}/{total}'),
    'teaching_chapter_switch_confirm': (
        '切换章节将重新建立练习素材，当前练习中的未保存修改会被丢弃。是否切换？原工作不受影响。',
        'Switching chapters reloads the practice material and discards unsaved practice changes. Switch chapters? Your original work is unaffected.',
        'Changer de chapitre recharge les éléments d’exercice et abandonne les modifications non enregistrées de l’exercice. Continuer ? Votre travail d’origine reste intact.',
        'Cambiar de capítulo vuelve a cargar el material y descarta los cambios sin guardar del ejercicio. ¿Continuar? El trabajo original se conserva.',
        'Beim Kapitelwechsel wird das Übungsmaterial neu geladen. Ungespeicherte Änderungen der Übung werden verworfen. Fortfahren? Ihre ursprüngliche Arbeit bleibt erhalten.',
        'При смене главы учебный материал загрузится заново, а несохранённые изменения в упражнении будут отброшены. Продолжить? Исходная работа сохранится.',
        '장을 바꾸면 연습 자료를 다시 불러오고 연습에서 저장하지 않은 변경 사항을 버립니다. 바꾸시겠습니까? 원래 작업은 유지됩니다.',
        '章を切り替えると練習素材を再読み込みし、練習中の未保存の変更を破棄します。切り替えますか？元の作業は保持されます。',
    ),
    'teaching_context_hint_title': (
        '这个功能有使用教学', 'A tutorial is available for this feature',
        'Un tutoriel est disponible pour cette fonction', 'Hay un tutorial para esta función',
        'Für diese Funktion gibt es ein Tutorial', 'Для этой функции есть обучение',
        '이 기능의 사용법을 배울 수 있습니다', 'この機能の使い方を学べます',
    ),
    'teaching_context_hint_body': (
        '可以通过「{chapter}」练习这个功能。点击“开始学习”后进入独立练习；结束时回到当前工作。此提示不会自动开始教学。',
        'Practice this feature in “{chapter}”. Choose Start tutorial to enter a separate practice session, then return to your current work when you finish. This hint does not start the tutorial automatically.',
        'Exercez-vous à cette fonction dans « {chapter} ». Choisissez Démarrer le tutoriel pour ouvrir une session d’exercice distincte, puis retrouver votre travail actuel à la fin. Ce conseil ne lance pas le tutoriel automatiquement.',
        'Practique esta función en «{chapter}». Elija Iniciar tutorial para abrir un ejercicio independiente y volver a su trabajo al terminar. Este aviso no inicia el tutorial automáticamente.',
        'Üben Sie diese Funktion in „{chapter}“. Mit Tutorial starten öffnen Sie eine eigene Übung und kehren anschließend zu Ihrer aktuellen Arbeit zurück. Dieser Hinweis startet das Tutorial nicht automatisch.',
        'Попробуйте эту функцию в главе «{chapter}». Нажмите «Начать обучение», чтобы открыть отдельное упражнение, а затем вернуться к текущей работе. Подсказка не запускает обучение автоматически.',
        '「{chapter}」에서 이 기능을 연습할 수 있습니다. 튜토리얼 시작을 누르면 별도 연습이 열리고, 마치면 현재 작업으로 돌아옵니다. 이 안내는 튜토리얼을 자동으로 시작하지 않습니다.',
        '「{chapter}」でこの機能を練習できます。「チュートリアルを開始」を選ぶと独立した練習が開き、終了後は現在の作業に戻ります。この案内から自動的に学習が始まることはありません。',
    ),
    'teaching_context_hint_later': (
        '暂时不用', 'Not now', 'Pas maintenant', 'Ahora no', 'Jetzt nicht', 'Не сейчас', '나중에', '今はしない',
    ),
    'teaching_context_hints': (
        '首次使用功能时显示教学提示',
        'Show tutorial hints when using a feature for the first time',
        'Afficher des conseils du tutoriel à la première utilisation d’une fonctionnalité',
        'Mostrar consejos del tutorial al usar una función por primera vez',
        'Tutorial-Hinweise bei der ersten Verwendung einer Funktion anzeigen',
        'Показывать обучающие подсказки при первом использовании функции',
        '기능을 처음 사용할 때 튜토리얼 안내 표시',
        '機能を初めて使うときにチュートリアルのヒントを表示',
    ),
    'teaching_reset_progress': ('清除学习进度', 'Clear learning progress', 'Effacer la progression', 'Borrar el progreso de aprendizaje', 'Lernfortschritt löschen', 'Сбросить прогресс обучения', '학습 진행 상황 지우기', '学習の進捗を消去'),
    'teaching_reset_confirm': (
        '清除所有章节进度和已显示的功能提示记录。此操作不会修改你的板书、文件或软件设置。',
        'Clear progress for all chapters and the record of feature hints already shown. This will not change your board content, files, or software settings.',
        'Effacer la progression de tous les chapitres et l’historique des conseils déjà affichés pour les fonctionnalités. Cette opération ne modifiera pas le contenu de votre tableau, vos fichiers ni les paramètres du logiciel.',
        'Borrar el progreso de todos los capítulos y el registro de consejos de funciones ya mostrados. Esta acción no modificará el contenido de tu pizarra, tus archivos ni la configuración del programa.',
        'Den Fortschritt aller Kapitel und die Aufzeichnung bereits angezeigter Funktionshinweise löschen. Dabei werden deine Tafelbilder, Dateien oder Software-Einstellungen nicht geändert.',
        'Очистить прогресс всех глав и историю уже показанных подсказок по функциям. Это действие не изменит ваши записи на доске, файлы или настройки программы.',
        '모든 챕터의 진행 상황과 이미 표시된 기능 안내 기록을 지웁니다. 이 작업은 판서, 파일 또는 소프트웨어 설정을 변경하지 않습니다.',
        'すべての章の進捗と、表示済みの機能ヒントの履歴を消去します。この操作で板書、ファイル、ソフトウェアの設定が変更されることはありません。',
    ),
    'teaching_reset_welcome': (
        '下次启动时再次显示欢迎教学',
        'Show the welcome tutorial again on next launch',
        'Afficher à nouveau le tutoriel de bienvenue au prochain démarrage',
        'Volver a mostrar el tutorial de bienvenida en el próximo inicio',
        'Willkommens-Tutorial beim nächsten Start erneut anzeigen',
        'Снова показать вводное обучение при следующем запуске',
        '다음 실행 시 시작 튜토리얼 다시 표시',
        '次回起動時に初回チュートリアルを再表示',
    ),
    'teaching_reset_accept': ('确认清除', 'Confirm and clear', 'Confirmer l’effacement', 'Confirmar borrado', 'Löschen bestätigen', 'Подтвердить очистку', '지우기 확인', '消去を確認'),
    'teaching_cancel': ('取消', 'Cancel', 'Annuler', 'Cancelar', 'Abbrechen', 'Отмена', '취소', 'キャンセル'),
    'teaching_start': ('开始学习', 'Start tutorial', 'Démarrer le tutoriel', 'Iniciar tutorial', 'Tutorial starten', 'Начать обучение', '튜토리얼 시작', 'チュートリアルを開始'),
    'teaching_replay': ('重新学习', 'Replay tutorial', 'Revoir le tutoriel', 'Repetir tutorial', 'Tutorial wiederholen', 'Пройти заново', '튜토리얼 다시 보기', 'もう一度学習'),
    'teaching_resume': ('继续学习', 'Resume tutorial', 'Reprendre le tutoriel', 'Reanudar tutorial', 'Tutorial fortsetzen', 'Продолжить обучение', '학습 계속', '学習を再開'),
    'teaching_close': ('关闭', 'Close', 'Fermer', 'Cerrar', 'Schließen', 'Закрыть', '닫기', '閉じる'),
    'teaching_status_not_started': ('未开始', 'Not started', 'Non commencé', 'Sin iniciar', 'Nicht begonnen', 'Не начато', '시작 전', '未開始'),
    'teaching_status_in_progress': ('学习中', 'In progress', 'En cours', 'En curso', 'In Bearbeitung', 'В процессе', '학습 중', '学習中'),
    'teaching_status_completed': ('已完成', 'Completed', 'Terminé', 'Completado', 'Abgeschlossen', 'Завершено', '완료', '完了'),
    'teaching_status_skipped': ('已跳过', 'Skipped', 'Ignoré', 'Omitido', 'Übersprungen', 'Пропущено', '건너뜀', 'スキップ済み'),
    'teaching_status_needs_review': ('需要复习', 'Review needed', 'À revoir', 'Requiere repaso', 'Wiederholung nötig', 'Требуется повторение', '복습 필요', '復習が必要'),
    'teaching_controller_title': ('教学步骤', 'Tutorial steps', 'Étapes du tutoriel', 'Pasos del tutorial', 'Tutorial-Schritte', 'Шаги обучения', '튜토리얼 단계', 'チュートリアルの手順'),
    'teaching_previous': ('上一步', 'Previous step', 'Étape précédente', 'Paso anterior', 'Vorheriger Schritt', 'Предыдущий шаг', '이전 단계', '前の手順'),
    'teaching_next': ('下一步', 'Next step', 'Étape suivante', 'Paso siguiente', 'Nächster Schritt', 'Следующий шаг', '다음 단계', '次の手順'),
    'teaching_pause': ('暂停', 'Pause', 'Pause', 'Pausar', 'Pausieren', 'Приостановить', '일시 정지', '一時停止'),
    'teaching_skip': ('跳过', 'Skip', 'Passer', 'Omitir', 'Überspringen', 'Пропустить', '건너뛰기', 'スキップ'),
    'teaching_retry': ('重试', 'Retry', 'Réessayer', 'Reintentar', 'Erneut versuchen', 'Повторить попытку', '다시 시도', '再試行'),
    'teaching_exit': ('退出教学', 'Exit tutorial', 'Quitter le tutoriel', 'Salir del tutorial', 'Tutorial beenden', 'Выйти из обучения', '튜토리얼 종료', 'チュートリアルを終了'),
    'teaching_progress': ('步骤 {current}/{total}', 'Step {current}/{total}', 'Étape {current}/{total}', 'Paso {current}/{total}', 'Schritt {current}/{total}', 'Шаг {current}/{total}', '단계 {current}/{total}', 'ステップ {current}/{total}'),
    'teaching_paused': ('教学已暂停', 'Tutorial paused', 'Tutoriel en pause', 'Tutorial en pausa', 'Tutorial pausiert', 'Обучение приостановлено', '튜토리얼 일시 정지 중', 'チュートリアルは一時停止中です'),
    'teaching_target_missing': (
        '找不到本步骤的操作目标，请重试。',
        'The control for this step could not be found. Please retry.',
        'L’élément à utiliser pour cette étape est introuvable. Réessayez.',
        'No se encuentra el elemento de este paso. Vuelva a intentarlo.',
        'Das Bedienelement für diesen Schritt wurde nicht gefunden. Bitte erneut versuchen.',
        'Элемент для этого шага не найден. Повторите попытку.',
        '이 단계에서 사용할 항목을 찾을 수 없습니다. 다시 시도하세요.',
        'この手順で操作する対象が見つかりません。再試行してください。',
    ),
    'teaching_waiting_operation': (
        '请按说明完成本步骤的操作。',
        'Complete the action described in this step.',
        'Effectuez l’action indiquée dans cette étape.',
        'Realice la acción indicada en este paso.',
        'Führen Sie die in diesem Schritt beschriebene Aktion aus.',
        'Выполните действие, описанное в этом шаге.',
        '이 단계의 안내에 따라 작업을 완료하세요.',
        'この手順の説明に従って操作してください。',
    ),
    'teaching_practice_badge': ('独立练习', 'Independent practice', 'Exercice indépendant', 'Práctica independiente', 'Separate Übung', 'Отдельное упражнение', '독립 연습', '独立した練習'),
    'teaching_entry': ('软件使用教学', 'Software tutorials', 'Tutoriels du logiciel', 'Tutoriales del programa', 'Software-Tutorials', 'Обучение работе с программой', '소프트웨어 사용 안내', 'ソフトウェアの使い方'),
    'teaching_welcome_title': ('学习使用 MyScreenDraw', 'Learn to use MyScreenDraw', 'Découvrez MyScreenDraw', 'Aprenda a usar MyScreenDraw', 'MyScreenDraw kennenlernen', 'Научитесь работать с MyScreenDraw', 'MyScreenDraw 사용법 알아보기', 'MyScreenDraw の使い方を学びましょう'),
    'teaching_welcome_body': (
        '通过分步教程了解软件的使用方法。您可以跳过本教程，之后随时从“工具”→“软件使用教学”重新学习。练习在独立环境中进行，不会修改原文档。',
        'Learn the software step by step. You can skip this tutorial and replay it anytime from Tools → Software tutorials. Practice takes place in a separate environment and does not change your original document.',
        'Découvrez le logiciel pas à pas. Vous pouvez passer ce tutoriel et le revoir à tout moment via Outils → Tutoriels du logiciel. Les exercices se déroulent dans un environnement séparé et ne modifient pas votre document d’origine.',
        'Aprenda a usar el programa paso a paso. Puede omitir este tutorial y repetirlo cuando quiera desde Herramientas → Tutoriales del programa. La práctica se realiza en un entorno independiente y no modifica el documento original.',
        'Lernen Sie die Software Schritt für Schritt kennen. Sie können dieses Tutorial überspringen und jederzeit unter Werkzeuge → Software-Tutorials erneut starten. Die Übungen finden in einer separaten Umgebung statt und verändern Ihr ursprüngliches Dokument nicht.',
        'Освойте программу шаг за шагом. Обучение можно пропустить и в любой момент пройти заново через «Инструменты» → «Обучение работе с программой». Упражнения выполняются в отдельной среде и не изменяют исходный документ.',
        '단계별 안내로 소프트웨어 사용법을 배워 보세요. 지금 건너뛰어도 도구 → 소프트웨어 사용 안내에서 언제든 다시 시작할 수 있습니다. 연습은 별도의 환경에서 진행되며 원본 문서를 변경하지 않습니다.',
        '手順に沿ってソフトウェアの使い方を学べます。スキップしても、後から「ツール」→「ソフトウェアの使い方」でいつでもやり直せます。練習は独立した環境で行われ、元の文書は変更されません。',
    ),
    'teaching_welcome_start': ('开始学习', 'Start tutorial', 'Démarrer le tutoriel', 'Iniciar tutorial', 'Tutorial starten', 'Начать обучение', '튜토리얼 시작', 'チュートリアルを開始'),
    'teaching_welcome_later': ('稍后再说', 'Maybe later', 'Plus tard', 'Más tarde', 'Später', 'Позже', '나중에', '後で'),
    'teaching_practice_notice': (
        '练习结束后会丢弃练习文件，不影响您原来的工作。',
        'Practice files are discarded when the practice session ends. Your original work is not affected.',
        'Les fichiers d’exercice sont supprimés à la fin de la session. Votre travail d’origine n’est pas affecté.',
        'Los archivos de práctica se descartan al terminar la sesión. Su trabajo original no se ve afectado.',
        'Die Übungsdateien werden am Ende der Übung verworfen. Ihre ursprüngliche Arbeit bleibt unverändert.',
        'После завершения тренировки учебные файлы удаляются. Ваша исходная работа не затрагивается.',
        '연습이 끝나면 연습 파일은 폐기됩니다. 기존 작업에는 영향을 주지 않습니다.',
        '練習終了時に練習用ファイルは破棄されます。元の作業には影響しません。',
    ),
    'teaching_private_path_rejected': (
        '练习路径未通过安全检查，已拒绝访问。',
        'The practice path failed the safety check. Access was denied.',
        'Le chemin de l’exercice n’a pas passé le contrôle de sécurité. L’accès a été refusé.',
        'La ruta de práctica no ha superado la comprobación de seguridad. Se ha denegado el acceso.',
        'Der Übungspfad hat die Sicherheitsprüfung nicht bestanden. Der Zugriff wurde verweigert.',
        'Путь к учебным файлам не прошёл проверку безопасности. Доступ запрещён.',
        '연습 경로가 안전성 검사를 통과하지 못해 접근이 차단되었습니다.',
        '練習用のパスが安全性チェックに失敗したため、アクセスを拒否しました。',
    ),
    'teaching_unavailable': (
        '软件使用教学暂时不可用。',
        'Software tutorials are currently unavailable.',
        'Les tutoriels du logiciel sont momentanément indisponibles.',
        'Los tutoriales del programa no están disponibles en este momento.',
        'Die Software-Tutorials sind derzeit nicht verfügbar.',
        'Обучение работе с программой сейчас недоступно.',
        '현재 소프트웨어 사용 안내를 이용할 수 없습니다.',
        '使い方のチュートリアルは現在利用できません。',
    ),
    'teaching_progress_save_failed': ('无法将学习进度写入磁盘。本次显示的进度可能不会保留到下次启动。', 'Learning progress could not be written to disk. Progress shown in this session may not be kept after restarting.', 'La progression ne peut pas être enregistrée sur le disque. Celle affichée pendant cette session risque de ne pas être conservée après un redémarrage.', 'No se ha podido guardar el progreso en el disco. Es posible que el progreso mostrado en esta sesión no se conserve al reiniciar.', 'Der Lernfortschritt konnte nicht auf dem Datenträger gespeichert werden. Der in dieser Sitzung angezeigte Fortschritt bleibt nach einem Neustart möglicherweise nicht erhalten.', 'Не удалось сохранить прогресс обучения на диск. Прогресс, показанный в этом сеансе, может не сохраниться после перезапуска.', '학습 진행 상황을 디스크에 저장할 수 없습니다. 이번 세션에 표시된 진행 상황은 다시 시작한 후 유지되지 않을 수 있습니다.', '学習の進捗をディスクに保存できませんでした。このセッションで表示された進捗は、再起動後に保持されない可能性があります。'),
    'teaching_return_to_work': ('本次练习只影响教学副本。点击“退出教学”结束练习，回到原工作。', 'This practice only changes the tutorial copy. Select “Exit tutorial” to end practice and return to your original work.', 'Cet exercice ne modifie que la copie du tutoriel. Sélectionnez « Quitter le tutoriel » pour revenir à votre travail initial.', 'Esta práctica solo modifica la copia del tutorial. Selecciona «Salir del tutorial» para volver a tu trabajo original.', 'Diese Übung ändert nur die Tutorial-Kopie. Wähle „Tutorial beenden“, um zu deiner ursprünglichen Arbeit zurückzukehren.', 'Упражнение изменяет только учебную копию. Выберите «Выйти из обучения», чтобы вернуться к исходной работе.', '이번 연습은 튜토리얼 사본만 변경합니다. “튜토리얼 종료”를 선택하면 원래 작업으로 돌아갑니다.', 'この練習ではチュートリアル用のコピーだけが変更されます。「チュートリアルを終了」を選ぶと、元の作業に戻ります。'),
    'teaching_session_starting': ('正在启动教学…', 'Starting tutorial…', 'Démarrage du tutoriel…', 'Iniciando tutorial…', 'Tutorial wird gestartet…', 'Запуск обучения…', '튜토리얼 시작 중…', 'チュートリアルを開始しています…'),
    'teaching_session_stopping': ('正在结束教学…', 'Ending tutorial…', 'Fermeture du tutoriel…', 'Finalizando tutorial…', 'Tutorial wird beendet…', 'Завершение обучения…', '튜토리얼 종료 중…', 'チュートリアルを終了しています…'),
    'teaching_session_start_failed': ('无法启动教学，请重试。', 'Could not start the tutorial. Please try again.', 'Impossible de démarrer le tutoriel. Réessayez.', 'No se ha podido iniciar el tutorial. Vuelva a intentarlo.', 'Das Tutorial konnte nicht gestartet werden. Bitte erneut versuchen.', 'Не удалось запустить обучение. Повторите попытку.', '튜토리얼을 시작할 수 없습니다. 다시 시도하세요.', 'チュートリアルを開始できませんでした。再試行してください。'),
    'teaching_session_connection_lost': ('与教学练习的连接已中断。', 'The connection to the practice session was lost.', 'La connexion à la session d’exercice a été interrompue.', 'Se ha perdido la conexión con la sesión de práctica.', 'Die Verbindung zur Übungssitzung wurde unterbrochen.', 'Соединение с сеансом тренировки потеряно.', '연습 세션과의 연결이 끊어졌습니다.', '練習セッションとの接続が切断されました。'),
    'teaching_session_restore_failed': (
        '无法恢复教学前的工作界面。',
        'Could not restore the workspace from before the tutorial.',
        'Impossible de rétablir l’espace de travail tel qu’il était avant le tutoriel.',
        'No se ha podido restaurar el espacio de trabajo anterior al tutorial.',
        'Der Arbeitsbereich vor dem Tutorial konnte nicht wiederhergestellt werden.',
        'Не удалось восстановить рабочую среду, которая была до обучения.',
        '튜토리얼 시작 전 작업 환경을 복원할 수 없습니다.',
        'チュートリアル開始前の作業環境を復元できませんでした。',
    ),
})

from teaching.core_copy import CORE_COPY
_BASE.update(CORE_COPY)
from teaching.writing_copy import WRITING_COPY
_BASE.update(WRITING_COPY)
from teaching.selection_copy import SELECTION_COPY
_BASE.update(SELECTION_COPY)
from teaching.pages_copy import PAGES_COPY
_BASE.update(PAGES_COPY)
from teaching.geometry_copy import GEOMETRY_COPY
_BASE.update(GEOMETRY_COPY)
from teaching.text_copy import TEXT_COPY
_BASE.update(TEXT_COPY)
from teaching.file_copy import FILE_COPY
_BASE.update(FILE_COPY)
from teaching.media_copy import MEDIA_COPY
_BASE.update(MEDIA_COPY)
from teaching.toolbox_copy import TOOLBOX_COPY
_BASE.update(TOOLBOX_COPY)
from teaching.interface_copy import INTERFACE_COPY, INTERFACE_PALETTE_NAMES
_BASE.update(INTERFACE_COPY)
from teaching.measurement_copy import MEASUREMENT_COPY
_BASE.update(MEASUREMENT_COPY)
from teaching.export_copy import EXPORT_COPY
_BASE.update(EXPORT_COPY)
from teaching.feature_copy import FEATURE_COPY as TEACHING_FEATURE_COPY
_BASE.update(TEACHING_FEATURE_COPY)

from appearance_copy import APPEARANCE_COPY
_BASE.update(APPEARANCE_COPY)

_BASE.update({
    "interface_language": ("界面语言", "Interface language", "Langue de l’interface", "Idioma de la interfaz", "Sprache der Oberfläche", "Язык интерфейса", "인터페이스 언어", "表示言語"),
    "language_system": ("跟随系统", "Follow system", "Suivre le système", "Seguir el sistema", "Systemsprache verwenden", "Как в системе", "시스템 언어", "システムに従う"),
    "ui_scale_value": ("界面缩放：{value}%", "Interface scale: {value}%", "Échelle de l’interface : {value}%", "Escala de la interfaz: {value}%", "Oberflächenskalierung: {value}%", "Масштаб интерфейса: {value}%", "인터페이스 크기: {value}%", "画面の拡大率：{value}%"),
    "interface_restart_hint": ('语言和缩放在重启后生效。', 'Language and scale take effect after restart.', 'La langue et l’échelle s’appliquent après redémarrage.', 'El idioma y la escala se aplican al reiniciar.', 'Sprache und Skalierung gelten nach dem Neustart.', 'Язык и масштаб применяются после перезапуска.', '언어와 배율은 다시 시작한 후 적용됩니다.', '言語と表示倍率は再起動後に反映されます。'),
    "never_prompt_autosave_recovery": ("启动时永不提示恢复自动保存", "Never prompt to restore autosave at startup", "Ne jamais proposer la restauration automatique au démarrage", "Nunca preguntar si restaurar autoguardado al iniciar", "Beim Start nie nach Autosave-Wiederherstellung fragen", "Не предлагать восстановление автосохранения при запуске", "시작 시 자동 저장 복원을 묻지 않기", "起動時に自動保存の復元を確認しない"),
    "never_prompt_autosave_recovery_hint": ('自动保存仍开启；可从“文件 → 恢复自动保存”手动恢复。', 'Autosave stays on. Restore from File → Recover autosave.', 'L’enregistrement auto reste actif. Restaurer : Fichier → Récupérer la sauvegarde.', 'El guardado automático sigue activo. Restaure desde Archivo → Recuperar autoguardado.', 'Automatisches Speichern bleibt aktiv. Wiederherstellen: Datei → Autospeicherung wiederherstellen.', 'Автосохранение работает. Восстановление: Файл → Восстановить автосохранение.', '자동 저장은 계속됩니다. 파일 → 자동 저장 복원에서 복원할 수 있습니다.', '自動保存は継続します。「ファイル → 自動保存を復元」から復元できます。'),
})

from feature_copy import FEATURE_COPY
_BASE.update(FEATURE_COPY)
from classisland_capture_copy import CAPTURE_COPY
_BASE.update(CAPTURE_COPY)

from interface_layout_copy import INTERFACE_LAYOUT_COPY
_BASE.update(INTERFACE_LAYOUT_COPY)

from feature_650_copy import COPY as FEATURE_650_COPY
_BASE.update(FEATURE_650_COPY)

# 每个条目都必须给全 8 种语言：漏一个就在导入时炸掉，而不是在课堂上显示成英文 key。
for _key, _values in _BASE.items():
    if len(_values) != len(_LANGS):
        raise ValueError(f"i18n key {_key!r} has {len(_values)} translations, expected {len(_LANGS)}")

TEXT = {lang: {key: values[idx] for key, values in _BASE.items()} for idx, lang in enumerate(_LANGS)}


def system_language() -> str:
    return SUPPORTED.get(QLocale.system().language(), "en")


CURRENT = system_language()


def set_language(lang: str) -> str:
    """切换界面语言（需重建界面文案才会全部生效）。返回实际生效的语言码。"""
    global CURRENT
    if lang in TEXT:
        CURRENT = lang
    return CURRENT


def tr(key: str) -> str:
    text = TEXT.get(CURRENT, TEXT["en"]).get(key, TEXT["en"].get(key, key))
    # Only these four tutorial bodies embed another translated UI label. Other
    # templates keep their placeholders for trf / the caller to supply as before.
    palette_key = INTERFACE_PALETTE_NAMES.get(key)
    return text.format(palette_name=tr(palette_key)) if palette_key is not None else text


def trf(key: str, **kwargs) -> str:
    """带占位符的文案。缺参数时回退到模板本身，绝不因为翻译写错而抛异常。"""
    template = tr(key)
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        return template
