# SPDX-License-Identifier: GPL-3.0-or-later
# C09 static teaching strings; tuple order: zh, en.
MEDIA_COPY = {
    "teaching_c09_title": (
        "图片与 PDF",
        "Images and PDF",
    ),
    "teaching_c09_image_title": (
        "导入图片与调整尺寸",
        "Import an image and resize it",
    ),
    "teaching_c09_pdf_pages_title": (
        "导入 PDF 页面并批注",
        "Import PDF pages and annotate them",
    ),
    "teaching_c09_image_intro_title": (
        "开始导入图片",
        "Start importing an image",
    ),
    "teaching_c09_image_intro_body": (
        "本章在当前私有练习中导入一张合成 PNG，再用框选工具改变它的显示尺寸。只有真实图片对象和一次已提交的尺寸变化才算完成，打开面板或只读说明不算。",
        "In this private practice, import one synthetic PNG and change its displayed size with the selection tool. Completion requires a real image object and one submitted resize, not merely opening a chooser.",
    ),
    "teaching_c09_image_import_image_title": (
        "导入一张图片",
        "Import one image",
    ),
    "teaching_c09_image_import_image_body": (
        "点击文件栏的“导入图片/PDF”，在当前私有练习目录中选择 media-c09-sample.png。只有图片实际插入画布并产生一个图片对象后才完成；取消选择、只打开文件栏或导入失败都不算。",
        "Click “Import image / PDF” in the file panel and choose the private media-c09-sample.png. The step completes only when one image object is actually inserted; canceling, opening the panel, or a failed import does not count.",
    ),
    "teaching_c09_image_select_mode_title": (
        "切换到框选",
        "Switch to selection mode",
    ),
    "teaching_c09_image_select_mode_body": (
        "点击工具栏的“框选”，从软笔切换到框选工具。只点击图片或打开面板、不切换工具，都不能完成本步。",
        "Click “Select” on the toolbar to switch from “Soft pen” to the selection tool. Clicking the image or opening the panel without changing tools won’t complete this step.",
    ),
    "teaching_c09_image_resize_image_title": (
        "拖动手柄改变图片尺寸",
        "Resize the image with its handle",
    ),
    "teaching_c09_image_resize_image_body": (
        "在画布点击图片使它成为当前选中对象，再拖动右下缩放手柄，让包围框尺寸实际改变并松开提交。只点击、拖动空白处、移动图片，或尺寸没有变化，都不算。",
        "Click the image on the canvas, then drag its lower-right scale handle until the bounding size changes and release to submit. A click alone, blank-canvas drag, move, or unchanged size does not count.",
    ),
    "teaching_c09_image_size_info_title": (
        "了解图片尺寸限制",
        "Review image size limits",
    ),
    "teaching_c09_image_size_info_body": (
        "位图导入会受有界解码约束：最长边最多 2560 像素，单张解码最多 8000000 像素；缩放只改变显示尺寸，不恢复原始细节。读完点击现有“下一步”确认。",
        "Image decoding is bounded: the longest side is at most 2560 pixels and one decoded image is at most 8,000,000 pixels. Resizing changes display size only; read this step and click “Next step”.",
    ),
    "teaching_c09_image_done_title": (
        "完成图片练习",
        "Finish the image practice",
    ),
    "teaching_c09_image_done_body": (
        "确认图片对象已经保留，并确认尺寸变化已提交。点击“下一步”只确认本章；教学不会自动切换章节，跳过导入或缩放不计完成。",
        "Confirm that the image object remains and its size change was submitted. Click “Next step” to confirm this chapter only; the tutorial does not switch chapters automatically, and skipped work is incomplete.",
    ),
    "teaching_c09_pdf_pages_intro_title": (
        "开始导入 PDF 页面",
        "Start importing PDF pages",
    ),
    "teaching_c09_pdf_pages_intro_body": (
        "本章在原有白板之后导入一份两页合成 PDF，并在新增页面之间翻页和批注。成功依据是真实生成两张独立白板页及一次新笔提交，不是只打开 PDF 选择器。",
        "In this private practice, import a synthetic two-page PDF after the original board, then move between its pages and annotate one. Completion needs two real board pages and a submitted new stroke, not an opened chooser.",
    ),
    "teaching_c09_pdf_pages_import_pdf_title": (
        "导入两页 PDF",
        "Import two PDF pages",
    ),
    "teaching_c09_pdf_pages_import_pdf_body": (
        "点击文件栏的“导入图片/PDF”，选择当前私有练习目录中的 media-c09-sample.pdf。成功时原来的一页之后会新增两张独立白板页，并停在第一张导入页；取消、失败或页数未增加都不算。",
        "Click “Import image / PDF” and choose the private media-c09-sample.pdf. Success appends two independent board pages after the original and opens the first imported page; canceling, failure, or no page increase does not count.",
    ),
    "teaching_c09_pdf_pages_next_page_title": (
        "翻到下一张导入页",
        "Move to the next imported page",
    ),
    "teaching_c09_pdf_pages_next_page_body": (
        "在第一张导入页上点击页面栏的“下页”，确认当前页切换到第二张导入页。只点击画布或停留在原页不算，必须发生真实页面切换。",
        "On the first imported page, click “Next” in the page rail and confirm that the second imported page becomes current. Clicking the canvas or remaining on the same page does not complete the step.",
    ),
    "teaching_c09_pdf_pages_annotate_title": (
        "用软笔在第二页批注",
        "Annotate the second page with “Soft pen”",
    ),
    "teaching_c09_pdf_pages_annotate_body": (
        "保持选中软笔，在当前显示的第二张导入页上画一笔，再抬笔完成。只按下不画、用框选工具操作或画在其他页上都不算。",
        "Keep “Soft pen” selected. Draw a new stroke on the second imported page and release to finish it. Pressing without drawing, using the selection tool or drawing on another page doesn’t count.",
    ),
    "teaching_c09_pdf_pages_previous_page_title": (
        "返回第一张导入页",
        "Return to the first imported page",
    ),
    "teaching_c09_pdf_pages_previous_page_body": (
        "完成第二页批注后点击页面栏的“上页”，确认回到第一张导入页。点击无效区域、没有发生页面切换，或回到原始白板页都不算完成。",
        "After annotating page two, click “Previous” in the page rail and confirm that the first imported page is current again. An invalid click, no page switch, or returning to the original board does not count.",
    ),
    "teaching_c09_pdf_pages_limits_info_title": (
        "了解 PDF 导入边界",
        "Review PDF import limits",
    ),
    "teaching_c09_pdf_pages_limits_info_body": (
        "整批 PDF 在全部页面成功渲染前不会提交；取消或失败会保留原文档。当前单次最多取前 50 页，PDF 总驻留像素上限 32000000，单页还受最长边 2560 与单图 8000000 像素约束；读完点击“下一步”。",
        "PDF pages are committed as a batch only after every selected page renders; cancellation or failure leaves the document unchanged. The import takes at most 50 pages, with 32,000,000 total PDF pixels and per-image bounds; read and click “Next step”.",
    ),
    "teaching_c09_pdf_pages_done_title": (
        "完成 PDF 页面练习",
        "Finish the PDF page practice",
    ),
    "teaching_c09_pdf_pages_done_body": (
        "确认两张导入页仍是独立白板页，第二张上的批注已保留，并确认已经回到第一张导入页。点击“下一步”只确认本章，不自动切换或退出教学。",
        "Confirm that both imported pages remain independent boards, the annotation is retained, and the first imported page is current. Click “Next step” to confirm this chapter only; the tutorial does not switch or exit automatically.",
    ),
}
