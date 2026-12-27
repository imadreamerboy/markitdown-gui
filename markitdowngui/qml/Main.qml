import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import "components"

ApplicationWindow {
    id: root

    width: 1180
    height: 760
    minimumWidth: 820
    minimumHeight: 560
    visible: true
    title: root.tr("qml_app_title")
    color: colors.window
    font.family: Qt.platform.os === "windows" ? "Segoe UI" : Qt.platform.os === "osx" ? ".AppleSystemUIFont" : "Noto Sans"
    onClosing: close => {
        if (pageReview.visible) {
            close.accepted = false
            pageReview.finish()
        } else if (editor.visible) {
            close.accepted = false
            editor.requestWindowClose()
        } else {
            close.accepted = app.requestShutdown()
        }
    }

    property bool showInputs: false
    property string urlDraft: ""
    property var saveSnapshot: []
    readonly property bool reviewing: app.hasResults && !showInputs
    readonly property bool dialogVisible: pageReview.visible || editor.visible || discardResultsDialog.visible
        || copyMarkdownDialog.visible || batchUrlDialog.visible
        || saveCombinedDialog.visible || saveSeparateDialog.visible || saveAllResultsDialog.visible
    readonly property string monoFont: Qt.platform.os === "windows" ? "Cascadia Mono"
        : Qt.platform.os === "osx" ? "Menlo" : "monospace"

    property int pageIndex: 0
    property bool compactLayout: width < 1040
    property bool reduceMotion: app.reduceMotion
    property bool dark: app.darkMode
    property int pageMargin: compactLayout ? 16 : 26
    property int panelRadius: 8
    property int controlRadius: 8
    property int motionFastDuration: reduceMotion ? 0 : 120
    property int motionStandardDuration: reduceMotion ? 0 : 180
    property bool instantPageTransition: false
    property var colors: ({
        window: dark ? Qt.color("#2E3440") : Qt.color("#F7F6EE"),
        nav: dark ? Qt.color("#242A34") : Qt.color("#FFFDF7"),
        surface: dark ? Qt.color("#313947") : Qt.color("#FFFDF7"),
        surfaceAlt: dark ? Qt.color("#3B4252") : Qt.color("#F1F1E5"),
        document: dark ? Qt.color("#2B313C") : Qt.color("#FFFEF7"),
        input: dark ? Qt.color("#2E3440") : Qt.color("#FFFefa"),
        border: dark ? Qt.color("#4C566A") : Qt.color("#D9DCCE"),
        text: dark ? Qt.color("#ECEFF4") : Qt.color("#183C39"),
        muted: dark ? Qt.color("#C5CEDB") : Qt.color("#526863"),
        subtle: dark ? Qt.color("#AEB8C8") : Qt.color("#5A6E69"),
        accent: dark ? Qt.color("#88C0D0") : Qt.color("#687700"),
        accentAlt: dark ? Qt.color("#8FBCBB") : Qt.color("#7C6F00"),
        action: dark ? Qt.color("#88C0D0") : Qt.color("#687700"),
        actionSoft: dark ? Qt.color("#415867") : Qt.color("#E8EBC8"),
        onAccent: dark ? Qt.color("#2E3440") : Qt.color("#FDF6E3"),
        onAction: dark ? Qt.color("#2E3440") : Qt.color("#FDF6E3"),
        danger: dark ? Qt.color("#E8949C") : Qt.color("#C82624"),
        success: dark ? Qt.color("#A3BE8C") : Qt.color("#397D54"),
        warning: dark ? Qt.color("#EBCB8B") : Qt.color("#7A5900")
    })

    Timer {
        id: pageTransitionResetTimer
        interval: 0
        onTriggered: root.instantPageTransition = false
    }

    function navigateToPage(index, animate) {
        pageTransitionResetTimer.stop()
        root.instantPageTransition = !animate
        root.pageIndex = index
        if (!animate)
            pageTransitionResetTimer.restart()
    }

    function requestSave() {
        if (!app.hasResults) {
            app.notifyNoOutputToSave()
            return
        }
        if (!app.hasSuccessfulResults) {
            app.notifyNoSuccessfulOutputToSave()
            return
        }

        if (app.saveCombined) {
            root.saveSnapshot = app.exportSources()
            saveCombinedDialog.selectedFile = app.suggestedCombinedOutputUrl
            saveCombinedDialog.open()
        } else if (app.canSaveSeparateWithoutDialog) {
            app.saveSeparateOutputs("")
        } else {
            root.saveSnapshot = app.exportSources()
            saveSeparateDialog.currentFolder = app.suggestedSeparateOutputFolderUrl
            saveSeparateDialog.open()
        }
    }

    function requestSelectionCopy() {
        if (app.selectionHasImages()) {
            copyMarkdownDialog.sources = app.exportSources()
            copyMarkdownDialog.open()
        } else {
            app.copyIncludedMarkdown(true)
        }
    }

    function requestCopy() {
        if (!app.selectedResultFailed && app.selectedResultHasLocalImageAssets) {
            copyMarkdownDialog.sources = [app.selectedSource]
            copyMarkdownDialog.open()
        } else {
            app.copySelectedMarkdown()
        }
    }

    readonly property bool localReader: app.ocrProviderOptions.some(option =>
        option.id === app.readerChoice && option.local)
    readonly property bool needsDocling: app.readerChoice === "docling" &&
        app.reader.doclingSupported && !app.reader.doclingReady

    function readerHint() {
        if (app.readerChoice === "none")
            return root.tr("reader_off_detail")
        if (app.readerChoice === "vision") {
            if (!app.reader.visionAvailable)
                return root.tr("reader_mac")
            if (!app.quickVision)
                return root.tr("reader_all_detail")
            return root.tr(app.preservePdfImages ? "reader_images_vision" : "reader_auto")
        }
        if (app.readerChoice === "docling")
            return root.tr(!app.reader.doclingSupported ? "reader_silicon" :
                root.needsDocling ? "reader_install_detail" : "reader_docling_detail")
        if (app.readerMaySendFiles)
            return root.tr("reader_server_detail").replace("{reader}", root.ocrProviderLabel(app.readerChoice))
        return root.tr("reader_tesseract_detail")
    }

    function showAzureTesseractSettings() {
        return app.ocrEnabled && !root.localReader
            && (app.ocrProvider === "azure_tesseract" || app.ocrFallbackProvider === "azure_tesseract")
    }

    function showHttpOcrSettings() {
        return app.ocrEnabled && !root.localReader
            && (app.ocrProvider === "http" || app.ocrFallbackProvider === "http")
    }

    function ocrProviderLabel(provider) {
        if (provider === "none") return root.tr("reader_off")
        if (provider === "vision") return "Apple Vision"
        if (provider === "docling") return "Granite Docling"
        if (provider === "tesseract") return "Tesseract"
        if (provider === "glmocr") return root.tr("settings_ocr_provider_glmocr")
        if (provider === "http") return root.tr("conversion_backend_http_ocr")
        return root.tr("settings_ocr_provider_azure_tesseract")
    }

    function ocrCheck(azureEndpoint) {
        if (app.readerChoice === "tesseract")
            return { label: root.tr("qml_test_tesseract"), detail: root.tr("qml_test_tesseract_detail") }
        if (root.localReader)
            return { label: root.tr("reader_test"), detail: root.tr("reader_local") }
        if (app.ocrProvider === "azure_tesseract") {
            if (azureEndpoint)
                return { label: root.tr("settings_test_azure_button"), detail: root.tr("settings_test_azure_tooltip") }
            return { label: root.tr("qml_test_tesseract"), detail: root.tr("qml_test_tesseract_detail") }
        }
        if (app.ocrProvider === "glmocr") {
            if (app.glmocrMode === "maas")
                return { label: root.tr("qml_check_api_key"), detail: root.tr("qml_check_api_key_detail") }
            if (app.glmocrMode === "ollama")
                return { label: root.tr("qml_test_connection"), detail: root.tr("qml_check_ollama_detail") }
        }
        return { label: root.tr("qml_test_connection"), detail: root.tr("qml_ocr_validation_detail") }
    }

    function tr(key) {
        var language = app.currentLanguage
        return app.translate(key)
    }

    function ocrFallbackIndex(provider) {
        if (app.ocrProvider === "http" && provider === "http")
            return 0
        if (provider === "azure_tesseract")
            return 1
        if (app.ocrProvider !== "http" && provider === "http")
            return 2
        return 0
    }

    function ocrFallbackFromIndex(index) {
        if (index === 1)
            return "azure_tesseract"
        if (app.ocrProvider !== "http" && index === 2)
            return "http"
        return "none"
    }

    function ocrFallbackLabels() {
        if (app.ocrProvider === "http")
            return [root.tr("qml_none"), root.tr("settings_ocr_provider_azure_tesseract")]
        return [root.tr("qml_none"), root.tr("settings_ocr_provider_azure_tesseract"), root.tr("conversion_backend_http_ocr")]
    }

    function ocrFallbackDetail() {
        if (app.ocrProvider === "http")
            return root.tr("qml_ocr_fallback_http_detail")
        return root.tr("qml_ocr_fallback_glm_detail")
    }

    function focusedTextControl() {
        var item = root.activeFocusItem
        if (!item)
            return false
        try {
            return item.selectedText !== undefined
        } catch (error) {
            return false
        }
    }

    function conversionProgressText() {
        if (app.totalCount <= 0)
            return ""
        return root.tr("qml_conversion_progress")
            .replace("{completed}", app.completedCount)
            .replace("{total}", app.totalCount)
    }

    function conversionStatusText() {
        var progressText = root.conversionProgressText()
        return progressText.length > 0 ? app.statusText + " · " + progressText : app.statusText
    }

    palette.window: colors.window
    palette.windowText: colors.text
    palette.base: colors.input
    palette.alternateBase: colors.surfaceAlt
    palette.mid: colors.border
    palette.text: colors.text
    palette.button: colors.surfaceAlt
    palette.buttonText: colors.text
    palette.highlight: colors.accent
    palette.highlightedText: colors.onAccent

    FileDialog {
        id: openFileDialog
        title: root.tr("home_add_files_button")
        fileMode: FileDialog.OpenFiles
        currentFolder: app.outputFolderUrl
        nameFilters: [
            "Supported files (*.docx *.doc *.docm *.odt *.odp *.ods *.rtf *.pptx *.ppt *.pptm *.ppsx *.ppsm *.pps *.pot *.xlsx *.xls *.xlsm *.xlsb *.pdf *.epub *.html *.htm *.txt *.md *.csv *.json *.xml *.text *.markdown *.jsonl *.ipynb *.png *.jpg *.jpeg *.bmp *.gif *.tiff *.tif *.webp *.zip)",
            "All files (*)"
        ]
        onAccepted: app.openInputs(selectedFiles)
    }

    FolderDialog {
        id: openFolderDialog
        objectName: "openFolderDialog"
        title: root.tr("qml_add_folder")
        currentFolder: app.outputFolderUrl
        acceptLabel: root.tr("qml_add_folder_accept")
        onAccepted: app.addFolders(selectedFolder)
    }

    FileDialog {
        id: batchUrlFileDialog
        objectName: "batchUrlFileDialog"
        title: root.tr("qml_import_url_list")
        fileMode: FileDialog.OpenFile
        currentFolder: app.outputFolderUrl
        nameFilters: [root.tr("qml_text_files_filter")]
        onAccepted: app.importBatchUrlText(selectedFile)
    }

    FileDialog {
        id: tesseractDialog
        objectName: "tesseractDialog"
        title: root.tr("settings_tesseract_dialog")
        fileMode: FileDialog.OpenFile
        onAccepted: app.setTesseractPath(selectedFile.toString())
    }

    Dialog {
        id: batchUrlDialog
        objectName: "multipleUrlsDialog"

        title: root.tr("qml_multiple_urls")
        modal: true
        focus: true
        width: Math.min(620, root.width - 48)
        height: Math.min(520, root.height - 48)
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: parent

        background: Rectangle {
            radius: root.panelRadius
            color: colors.surface
            border.color: colors.border
        }

        contentItem: ColumnLayout {
            spacing: 10

            Label {
                text: root.tr("qml_batch_urls_instruction")
                color: colors.muted
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true

                TextArea {
                    id: batchUrlInput
                    objectName: "multipleUrlsInput"
                    placeholderText: root.tr("qml_batch_urls_placeholder")
                    color: colors.text
                    placeholderTextColor: colors.subtle
                    selectionColor: colors.accent
                    selectedTextColor: colors.onAccent
                    wrapMode: TextEdit.NoWrap
                    Accessible.name: root.tr("qml_batch_urls_input")
                    Accessible.description: root.tr("qml_batch_urls_input_description")

                    background: Rectangle {
                        radius: root.controlRadius
                        color: colors.input
                        border.color: batchUrlInput.activeFocus ? colors.accent : colors.border
                        border.width: batchUrlInput.activeFocus ? 2 : 1
                    }
                }
            }
        }

        footer: Item {
            implicitHeight: batchUrlButtons.implicitHeight + 20

            RowLayout {
                id: batchUrlButtons
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                AppButton {
                    objectName: "importUrlsTxtButton"
                    text: root.tr("qml_import_txt")
                    iconName: "folder-plus"
                    subtle: true
                    accentColor: colors.action
                    textColor: colors.text
                    Accessible.name: root.tr("qml_import_txt")
                    Accessible.description: root.tr("qml_import_txt_description")
                    onClicked: batchUrlFileDialog.open()
                }

                Item {
                    Layout.fillWidth: true
                }

                AppButton {
                    text: root.tr("qml_cancel")
                    subtle: true
                    accentColor: colors.action
                    textColor: colors.text
                    onClicked: batchUrlDialog.reject()
                }

                AppButton {
                    objectName: "addMultipleUrlsButton"
                    text: root.tr("qml_add_urls")
                    primary: true
                    accentColor: colors.action
                    primaryTextColor: colors.onAction
                    Accessible.name: root.tr("qml_add_urls")
                    Accessible.description: root.tr("qml_add_urls_description")
                    onClicked: app.addBatchUrls(batchUrlInput.text)
                }
            }
        }

        onOpened: batchUrlInput.forceActiveFocus()
    }

    FileDialog {
        id: saveCombinedDialog
        objectName: "saveCombinedDialog"
        title: root.tr("save_combined_title")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "md"
        currentFolder: app.outputFolderUrl
        nameFilters: ["Markdown files (*.md)"]
        onAccepted: {
            app.saveCombinedOutput(selectedFile, root.saveSnapshot)
            root.saveSnapshot = []
        }
        onRejected: root.saveSnapshot = []
    }

    FolderDialog {
        id: saveSeparateDialog
        title: root.tr("select_directory_title")
        onAccepted: {
            app.saveSeparateOutputs(selectedFolder, root.saveSnapshot)
            root.saveSnapshot = []
        }
        onRejected: root.saveSnapshot = []
    }

    FolderDialog {
        id: saveAllResultsDialog
        objectName: "saveAllResultsDialog"
        title: app.exportCount === app.successfulResultCount
            ? root.tr("qml_save_all_title") : root.tr("workspace_save_selected_folder")
        onAccepted: {
            app.saveAllResultsToFolder(selectedFolder, root.saveSnapshot)
            root.saveSnapshot = []
        }
        onRejected: root.saveSnapshot = []
    }

    Dialog {
        id: discardResultsDialog
        objectName: "discardResultsDialog"
        property string actionDescription: ""
        property string removalName: ""

        title: removalName ? root.tr("workspace_remove_title") : root.tr("qml_discard_unsaved_title")
        modal: true
        focus: true
        width: 440
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: parent
        onRejected: app.cancelPendingResultDiscard()

        background: Rectangle {
            radius: root.panelRadius
            color: colors.surface
            border.color: colors.border
        }

        contentItem: Label {
            text: discardResultsDialog.removalName
                ? root.tr("workspace_remove_message").replace("{name}", discardResultsDialog.removalName)
                : root.tr("qml_discard_unsaved_message").replace("{action}", discardResultsDialog.actionDescription)
            textFormat: Text.PlainText
            color: colors.text
            wrapMode: Text.Wrap
            padding: 4
        }

        footer: Item {
            implicitHeight: discardResultsButtons.implicitHeight + 20

            RowLayout {
                id: discardResultsButtons
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                Item {
                    Layout.fillWidth: true
                }

                AppButton {
                    objectName: "keepResults"
                    text: discardResultsDialog.removalName ? root.tr("qml_cancel") : root.tr("qml_keep_results")
                    subtle: true
                    accentColor: colors.action
                    textColor: colors.text
                    onClicked: discardResultsDialog.reject()
                }

                AppButton {
                    objectName: "discardResults"
                    text: discardResultsDialog.removalName ? root.tr("workspace_remove") : root.tr("qml_discard_results")
                    primary: true
                    accentColor: colors.danger
                    primaryTextColor: colors.onAccent
                    onClicked: {
                        app.discardPendingResults()
                        discardResultsDialog.accept()
                    }
                }
            }
        }
    }

    Dialog {
        id: copyMarkdownDialog
        objectName: "copyMarkdownDialog"
        property var sources: []
        onClosed: sources = []

        title: root.tr("qml_copy_markdown_title")
        modal: true
        focus: true
        width: Math.min(500, root.width - 48)
        standardButtons: Dialog.NoButton
        closePolicy: Popup.CloseOnEscape
        anchors.centerIn: parent

        background: Rectangle {
            radius: root.panelRadius
            color: colors.surface
            border.color: colors.border
        }

        contentItem: Label {
            text: root.tr("qml_copy_markdown_message")
            color: colors.text
            wrapMode: Text.WordWrap
            padding: 4
        }

        footer: Item {
            implicitHeight: copyMarkdownButtons.implicitHeight + 20

            RowLayout {
                id: copyMarkdownButtons
                anchors.fill: parent
                anchors.margins: 10
                spacing: 8

                AppButton {
                    objectName: "cancelCopyMarkdownButton"
                    text: root.tr("qml_cancel")
                    subtle: true
                    accentColor: colors.action
                    textColor: colors.text
                    onClicked: copyMarkdownDialog.reject()
                }

                Item {
                    Layout.fillWidth: true
                }

                AppButton {
                    objectName: "copyMarkdownForChatsButton"
                    text: root.tr("qml_copy_text_for_chats")
                    subtle: true
                    accentColor: colors.action
                    textColor: colors.text
                    onClicked: {
                        app.copyIncludedMarkdown(false, copyMarkdownDialog.sources)
                        copyMarkdownDialog.accept()
                    }
                }

                AppButton {
                    objectName: "copyMarkdownWithImagesButton"
                    text: root.tr("qml_copy_with_images")
                    primary: true
                    accentColor: colors.action
                    primaryTextColor: colors.onAction
                    onClicked: {
                        app.copyIncludedMarkdown(true, copyMarkdownDialog.sources)
                        copyMarkdownDialog.accept()
                    }
                }
            }
        }
    }

    FolderDialog {
        id: outputFolderDialog
        title: root.tr("settings_output_folder_dialog")
        currentFolder: app.outputFolderUrl
        onAccepted: app.setOutputFolderFromUrl(selectedFolder)
    }

    FileDialog {
        id: exportSettingsProfileDialog
        title: root.tr("qml_export_settings_profile")
        fileMode: FileDialog.SaveFile
        defaultSuffix: "json"
        currentFolder: app.outputFolderUrl
        selectedFile: app.outputFolderUrl ? app.outputFolderUrl + "/markitdown-settings-profile.json" : ""
        nameFilters: ["JSON files (*.json)"]
        onAccepted: app.exportSettingsProfile(selectedFile)
    }

    FileDialog {
        id: importSettingsProfileDialog
        title: root.tr("qml_import_settings_profile")
        fileMode: FileDialog.OpenFile
        currentFolder: app.outputFolderUrl
        nameFilters: ["JSON files (*.json)", "All files (*)"]
        onAccepted: app.importSettingsProfile(selectedFile)
    }

    PageReview {
        id: pageReview
        root: ApplicationWindow.window
    }

    MarkdownEditor {
        id: editor
        root: ApplicationWindow.window
    }

    Connections {
        target: app

        function onUrlQueued(url) {
            if (root.urlDraft.trim() === url)
                root.urlDraft = ""
        }

        function onInputsAdded() {
            toast.showing = false
            root.showInputs = app.hasResults
            root.navigateToPage(0, false)
        }

        function onConvertingChanged() {
            if (app.converting)
                root.showInputs = false
        }

        function onResultsChanged() {
            if (!app.hasResults)
                root.showInputs = false
        }

        function onBatchUrlTextLoaded(text) {
            batchUrlInput.text = text
            batchUrlDialog.open()
        }

        function onBatchUrlsQueued() {
            batchUrlInput.clear()
            batchUrlDialog.close()
        }

        function onToastRequested(kind, message) {
            if (kind === "success" && app.resultCount === 1 && message === root.tr("workspace_complete"))
                return
            toast.kind = kind
            toast.message = message
            toast.showing = true
            toastTimer.restart()
        }

        function onDiscardResultsRequested(actionDescription) {
            discardResultsDialog.removalName = ""
            discardResultsDialog.actionDescription = actionDescription
            discardResultsDialog.open()
        }

        function onDiscardInputRequested(name) {
            discardResultsDialog.removalName = name
            discardResultsDialog.open()
        }

        function onCloseApproved() {
            root.close()
        }
    }

    Rectangle {
        id: updateBanner
        visible: app.hasUpdateNotification || opacity > 0
        opacity: app.hasUpdateNotification ? 1 : 0
        z: 20
        width: Math.min(480, root.width - 48)
        height: updateBannerRow.implicitHeight + 24
        radius: 8
        color: colors.surface
        border.color: colors.border
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.topMargin: 22
        anchors.rightMargin: 22

        Behavior on opacity {
            NumberAnimation {
                duration: root.motionStandardDuration
                easing.type: Easing.OutCubic
            }
        }

        RowLayout {
            id: updateBannerRow
            anchors.fill: parent
            anchors.margins: 12
            spacing: 10

            Rectangle {
                width: 30
                height: 30
                radius: 7
                color: Qt.rgba(colors.action.r, colors.action.g, colors.action.b, dark ? 0.18 : 0.14)

                Icon {
                    anchors.centerIn: parent
                    name: "external-link"
                    size: 15
                    color: colors.action
                }
            }

            ColumnLayout {
                spacing: 1
                Layout.fillWidth: true

                Label {
                    text: root.tr("qml_update_available").replace("{version}", app.availableUpdateVersion)
                    color: colors.text
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                Label {
                    text: app.updateInstallRunning
                        ? app.updateInstallStatus
                        : app.canInstallPreferredUpdate
                        ? root.tr("qml_update_install_detail")
                        : root.tr("qml_update_source_detail")
                    color: colors.muted
                    font.pixelSize: 12
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                ProgressBar {
                    visible: app.updateInstallRunning
                    from: 0
                    to: 100
                    value: app.updateInstallProgress
                    Layout.fillWidth: true
                    Layout.preferredHeight: 4
                }
            }

            AppButton {
                text: app.updateInstallRunning
                    ? root.tr("qml_installing")
                    : app.canInstallPreferredUpdate
                    ? root.tr("qml_install")
                    : app.preferredReleaseAsset.url ? app.preferredReleaseAsset.installLabel || root.tr("qml_download") : root.tr("qml_releases")
                primary: true
                iconName: app.updateInstallRunning || app.canInstallPreferredUpdate ? "rotate-ccw" : "external-link"
                accentColor: colors.action
                primaryTextColor: colors.onAction
                enabled: !app.updateInstallRunning
                onClicked: app.canInstallPreferredUpdate
                    ? app.installPreferredUpdate()
                    : app.preferredReleaseAsset.url
                    ? app.openReleaseAsset(app.preferredReleaseAsset.url)
                    : app.openReleases()
            }

            AppButton {
                text: ""
                subtle: true
                iconName: "x"
                accentColor: colors.action
                textColor: colors.muted
                Accessible.name: root.tr("qml_dismiss_update")
                ToolTip.visible: hovered
                ToolTip.delay: 550
                ToolTip.text: root.tr("qml_dismiss")
                onClicked: app.dismissUpdateNotification()
            }

            AppButton {
                text: root.tr("qml_dont_notify")
                subtle: true
                accentColor: colors.action
                textColor: colors.muted
                onClicked: app.disableUpdateNotifications()
            }
        }
    }

    Shortcut {
        sequences: [StandardKey.Paste]
        enabled: root.pageIndex === 0 && !root.dialogVisible && !app.converting && !root.focusedTextControl()
        onActivated: app.pasteImage()
    }

    Shortcut {
        sequences: [StandardKey.Open]
        context: Qt.ApplicationShortcut
        enabled: !app.converting && !root.dialogVisible
        onActivated: openFileDialog.open()
    }

    Shortcut {
        sequence: "Ctrl+Shift+O"
        context: Qt.ApplicationShortcut
        enabled: !app.converting && !root.dialogVisible
        onActivated: openFolderDialog.open()
    }

    Shortcut {
        sequence: "Ctrl+B"
        enabled: root.pageIndex === 0 && !root.dialogVisible && !app.converting && !app.reader.busy && app.pendingCount > 0
        onActivated: app.convert()
    }

    Shortcut {
        sequence: "Ctrl+P"
        enabled: app.converting && !root.dialogVisible
        onActivated: app.togglePause()
    }

    Shortcut {
        sequence: "Esc"
        enabled: app.converting && !root.dialogVisible && !root.focusedTextControl()
        onActivated: app.cancel()
    }

    Shortcut {
        sequences: [StandardKey.Save]
        enabled: app.exportCount > 0 && !root.dialogVisible
        onActivated: root.requestSave()
    }

    Shortcut {
        sequences: [StandardKey.Copy]
        enabled: root.pageIndex === 0 && root.reviewing && app.selectedResultIndex >= 0
            && !root.dialogVisible && !root.focusedTextControl()
        onActivated: root.requestCopy()
    }

    Shortcut {
        sequence: "Ctrl+Shift+C"
        enabled: root.pageIndex === 0 && root.reviewing && app.exportCount > 0
            && !root.dialogVisible
        onActivated: root.requestSelectionCopy()
    }

    Shortcut {
        sequence: "Ctrl+E"
        enabled: root.pageIndex === 0 && root.reviewing && app.selectedResultIndex >= 0
            && !app.selectedResultFailed && !root.dialogVisible && !root.focusedTextControl()
        onActivated: editor.begin()
    }

    Shortcut {
        sequence: "Ctrl+R"
        enabled: root.pageIndex === 0 && app.hasFailedResults && !app.converting && !root.dialogVisible
        onActivated: app.retryFailedResults()
    }

    Shortcut {
        sequence: "Ctrl+L"
        enabled: root.pageIndex === 0 && !app.converting && !root.focusedTextControl() && !root.dialogVisible
        onActivated: app.clearQueue()
    }

    Shortcut {
        sequence: "Ctrl+K"
        enabled: !root.dialogVisible && !root.focusedTextControl()
        onActivated: root.navigateToPage(2, false)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        TopBar {
            root: ApplicationWindow.window
            Layout.fillWidth: true
        }

        HeaderTitle {
            visible: root.pageIndex !== 0
            title: root.pageIndex === 1 ? root.tr("settings_title") : root.tr("help_title")
            detail: root.pageIndex === 1 ? root.tr("qml_settings_detail") : root.tr("qml_help_detail")
            Layout.topMargin: 16
            Layout.bottomMargin: 16
            Layout.fillWidth: false
            Layout.preferredWidth: Math.min(root.width - 48, 860)
            Layout.alignment: Qt.AlignHCenter
        }

        Item {
            id: pageStack
            Layout.fillWidth: true
            Layout.fillHeight: true

            Loader {
                id: workspacePageLoader
                objectName: "workspacePageLoader"
                anchors.fill: parent
                active: root.pageIndex === 0 || status === Loader.Ready
                sourceComponent: workspacePageComponent
                visible: root.pageIndex === 0 || opacity > 0
                opacity: root.pageIndex === 0 ? 1 : 0
                z: root.pageIndex === 0 ? 1 : 0

                Behavior on opacity {
                    NumberAnimation {
                        duration: root.instantPageTransition ? 0 : root.motionStandardDuration
                        easing.type: Easing.OutCubic
                    }
                }
            }

            Loader {
                id: settingsPageLoader
                objectName: "settingsPageLoader"
                anchors.fill: parent
                active: root.pageIndex === 1 || status === Loader.Ready
                sourceComponent: settingsPageComponent
                visible: root.pageIndex === 1 || opacity > 0
                opacity: root.pageIndex === 1 ? 1 : 0
                z: root.pageIndex === 1 ? 1 : 0

                Behavior on opacity {
                    NumberAnimation {
                        duration: root.instantPageTransition ? 0 : root.motionStandardDuration
                        easing.type: Easing.OutCubic
                    }
                }
            }

            Loader {
                id: helpPageLoader
                objectName: "helpPageLoader"
                anchors.fill: parent
                active: root.pageIndex === 2 || status === Loader.Ready
                sourceComponent: helpPageComponent
                visible: root.pageIndex === 2 || opacity > 0
                opacity: root.pageIndex === 2 ? 1 : 0
                z: root.pageIndex === 2 ? 1 : 0

                Behavior on opacity {
                    NumberAnimation {
                        duration: root.instantPageTransition ? 0 : root.motionStandardDuration
                        easing.type: Easing.OutCubic
                    }
                }
            }
        }
    }

    Component {
        id: workspacePageComponent
        WorkspacePage {}
    }

    Component {
        id: settingsPageComponent
        SettingsPage {}
    }

    Component {
        id: helpPageComponent
        HelpPage {}
    }

    component HeaderTitle: ColumnLayout {
        id: headerTitle
        property string title: ""
        property string detail: ""
        spacing: 2

        Label {
            text: headerTitle.title
            color: colors.text
            font.pixelSize: 22
            font.weight: Font.DemiBold
            elide: Text.ElideRight
            Layout.fillWidth: true
        }

        Label {
            text: headerTitle.detail
            color: colors.muted
            font.pixelSize: 12
            elide: Text.ElideRight
            Layout.fillWidth: true
        }
    }

    component Keycap: Rectangle {
        property string text: ""

        implicitWidth: Math.max(64, keyLabel.implicitWidth + 18)
        implicitHeight: 28
        radius: 6
        color: colors.surfaceAlt
        border.color: colors.border

        Label {
            id: keyLabel
            anchors.centerIn: parent
            text: parent.text
            color: colors.text
            font.pixelSize: 12
            font.weight: Font.DemiBold
        }
    }

    component PreviewModeButton: AppButton {
        property bool selected: false

        primary: selected
        subtle: !selected
        accentColor: colors.actionSoft
        primaryTextColor: colors.text
        surfaceColor: colors.surfaceAlt
        borderColor: colors.border
        focusColor: colors.action
        textColor: selected ? colors.text : colors.muted
        Accessible.name: root.tr("qml_preview_accessible")
            .replace("{name}", text)
            .replace("{selected}", selected ? root.tr("qml_selected") : "")
    }

    component UtilitySectionPanel: SectionPanel {
        surfaceColor: colors.surface
        borderColor: colors.border
        textColor: colors.text
        mutedTextColor: colors.muted
        panelPadding: 14
        contentSpacing: 10
        bodySpacing: 9
        borderOpacity: dark ? 0.90 : 0.72
        Layout.fillWidth: true
    }

    component ThemeToggleRow: ToggleRow {
        Layout.fillWidth: true
        textColor: colors.text
        mutedTextColor: colors.muted
        Layout.minimumWidth: 0
        Layout.preferredWidth: 0
        accentColor: colors.accent
        trackColor: colors.surfaceAlt
        handleColor: colors.surface
        borderColor: colors.border
        focusColor: colors.accent
    }

    component ThemeComboBox: AppComboBox {
        surfaceColor: colors.input
        popupColor: colors.surface
        hoverColor: colors.surfaceAlt
        borderColor: colors.border
        accentColor: colors.accent
        textColor: colors.text
        mutedTextColor: colors.muted
    }

    component ReaderPicker: ThemeComboBox {
        property bool showServers: false
        readonly property var choices: app.ocrProviderOptions.filter(option => {
            if (option.id === app.readerChoice) return true
            if (option.id === "vision") return app.reader.visionAvailable
            if (option.id === "docling") return app.reader.doclingSupported
            return option.local || showServers
        }).map(option => option.id).concat(["none"])
        enabled: !app.converting && !app.reader.busy && !app.ocrConnectionTestRunning
        Accessible.name: root.tr("qml_primary_ocr_provider")
        Accessible.description: root.readerHint()
        model: choices.map(id => root.ocrProviderLabel(id))
        currentIndex: choices.indexOf(app.readerChoice)
        onActivated: index => app.setReaderChoice(choices[index])
    }

    component ReaderDetails: ColumnLayout {
        property string hint: root.readerHint()
        Layout.fillWidth: true
        spacing: 8

        Label {
            text: parent.hint
            color: colors.muted
            font.pixelSize: 13
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        AppButton {
            objectName: "installDocling"
            visible: root.needsDocling && !app.reader.busy
            text: root.tr("reader_download")
            enabled: !app.converting
            onClicked: app.reader.run("install")
        }
        Label {
            visible: app.reader.message.length > 0 && !pageReview.visible
            text: app.reader.message
            textFormat: Text.PlainText
            color: app.reader.failed ? colors.danger : colors.muted
            wrapMode: Text.Wrap
            Layout.fillWidth: true
        }
        AppButton {
            visible: app.reader.busy && !pageReview.visible
            text: root.tr("qml_cancel")
            onClicked: app.reader.cancel()
        }
    }

    component ThemeSpinBox: AppSpinBox {
        surfaceColor: colors.input
        stepColor: colors.surfaceAlt
        hoverColor: colors.actionSoft
        borderColor: colors.border
        accentColor: colors.accent
        textColor: colors.text
        mutedTextColor: colors.muted
    }

    component ThemeProgressBar: ProgressBar {
        id: progressControl

        property bool busy: false
        property bool reducedMotion: root.reduceMotion

        from: 0
        to: 100
        implicitHeight: 6

        background: Rectangle {
            implicitHeight: 6
            radius: 3
            color: colors.surfaceAlt
        }

        contentItem: Item {
            implicitHeight: 6

            Rectangle {
                id: determinateProgressFill
                visible: !progressControl.busy
                width: progressControl.visualPosition * parent.width
                height: parent.height
                radius: 3
                color: colors.accent
            }

            Rectangle {
                id: indeterminateProgressFill
                property real busyOffset: -width
                visible: progressControl.busy
                width: progressControl.reducedMotion ? parent.width * 0.42 : parent.width * 0.28
                height: parent.height
                x: progressControl.reducedMotion
                    ? (parent.width - width) / 2
                    : busyOffset
                radius: 3
                color: colors.accent

                NumberAnimation on busyOffset {
                    from: -indeterminateProgressFill.width
                    to: indeterminateProgressFill.parent.width
                    duration: 1050
                    loops: Animation.Infinite
                    running: progressControl.busy
                        && !progressControl.reducedMotion
                        && indeterminateProgressFill.parent.width > 0
                }
            }
        }
    }

    component FieldGroup: ColumnLayout {
        id: fieldGroup

        property string label: ""
        property string detail: ""
        default property alias content: fieldBody.data

        spacing: 6
        Layout.fillWidth: true

        ColumnLayout {
            spacing: 2
            Layout.fillWidth: true

            Label {
                text: fieldGroup.label
                visible: fieldGroup.label.length > 0
                color: colors.text
                font.pixelSize: 12
                font.weight: Font.Medium
                Layout.fillWidth: true
            }

            Label {
                text: fieldGroup.detail
                visible: fieldGroup.detail.length > 0
                color: colors.muted
                font.pixelSize: 11
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        ColumnLayout {
            id: fieldBody

            spacing: 8
            Layout.fillWidth: true
        }
    }

    component SettingsField: RowLayout {
        id: settingsField

        property string label: ""
        property string detail: ""
        property int labelColumnWidth: 220
        default property alias content: settingsFieldBody.data

        spacing: 18
        Layout.fillWidth: true

        ColumnLayout {
            spacing: 2
            Layout.preferredWidth: settingsField.labelColumnWidth
            Layout.alignment: Qt.AlignTop

            Label {
                text: settingsField.label
                visible: settingsField.label.length > 0
                color: colors.text
                font.pixelSize: 12
                font.weight: Font.Medium
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }

            Label {
                text: settingsField.detail
                visible: settingsField.detail.length > 0
                color: colors.muted
                font.pixelSize: 11
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }

        ColumnLayout {
            id: settingsFieldBody

            spacing: 8
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignTop
        }
    }

    component WorkspacePage: Item {
        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: root.pageMargin
            anchors.rightMargin: root.pageMargin
            anchors.topMargin: root.compactLayout ? 10 : 16
            anchors.bottomMargin: root.compactLayout ? 12 : 22
            spacing: root.compactLayout ? 10 : 14

            RowLayout {
                visible: app.hasQueue || app.hasResults
                Layout.fillWidth: true
                spacing: 8

                Label {
                    visible: !app.hasResults
                    text: root.tr("workspace_inputs") + " (" + app.queueCount + ")"
                    color: colors.text
                    font.pixelSize: 21
                    font.weight: Font.DemiBold
                }

                RowLayout {
                    visible: app.hasResults
                    spacing: 2

                    PreviewModeButton {
                        objectName: "inputsTab"
                        text: root.tr("workspace_inputs") + " (" + app.queueCount + ")"
                        selected: !root.reviewing
                        Accessible.name: text
                        onClicked: root.showInputs = true
                    }

                    PreviewModeButton {
                        objectName: "resultsTab"
                        text: root.tr("workspace_results") + " (" + app.resultCount + ")"
                        selected: root.reviewing
                        Accessible.name: text
                        onClicked: root.showInputs = false
                    }
                }

                Item { Layout.fillWidth: true }

                RowLayout {
                    id: activeResultControls
                    visible: app.converting
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 10

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 5
                        Label {
                            text: root.conversionStatusText()
                            textFormat: Text.PlainText
                            color: colors.muted
                            font.pixelSize: 12
                            elide: Text.ElideMiddle
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                        }
                        ThemeProgressBar {
                            value: app.progress
                            busy: app.completedCount === 0 && app.progressIndeterminate
                            Layout.fillWidth: true
                            clip: true
                        }
                    }
                    AppButton {
                        objectName: "pauseConversion"
                        text: app.paused ? root.tr("resume_button") : root.tr("pause_button")
                        iconName: app.paused ? "play" : "pause"
                        onClicked: app.togglePause()
                    }
                    AppButton {
                        objectName: "stopConversion"
                        text: root.tr(app.canInterruptReader ? "qml_cancel" : "qml_stop_after_current")
                        iconName: "x"
                        Accessible.name: app.canInterruptReader ? text : root.tr("qml_stop_after_current_accessible")
                        Accessible.description: app.canInterruptReader ? "" : root.tr("qml_stop_after_current_description")
                        onClicked: app.cancel()
                    }
                }

                AppButton {
                    objectName: "selectUnsaved"
                    visible: root.reviewing && !app.converting && app.unsavedCount > 0
                        && app.unsavedCount < app.successfulResultCount
                    text: root.tr("workspace_select_unsaved").replace("{count}", app.unsavedCount)
                    subtle: true
                    onClicked: app.includeUnsaved()
                }
                AppButton {
                    objectName: "addMoreButton"
                    visible: !app.converting && root.reviewing && (app.resultCount > 1 || app.pendingCount > 0)
                    text: app.pendingCount > 0
                        ? root.tr("workspace_pending_count").replace("{count}", app.pendingCount)
                        : root.tr("workspace_add_more")
                    iconName: app.pendingCount > 0 ? "play" : "plus"
                    onClicked: root.showInputs = true
                }
                AppButton {
                    objectName: "addFilesButton"
                    visible: !app.converting && (!root.reviewing || (app.resultCount === 1 && !app.pendingCount))
                    text: root.tr("home_add_files_button")
                    iconName: "plus"
                    onClicked: openFileDialog.open()
                }
                AppButton {
                    objectName: "addFolderButton"
                    visible: !app.converting && !root.reviewing
                    text: root.tr("qml_add_folder")
                    iconName: "folder"
                    onClicked: openFolderDialog.open()
                }
                AppButton {
                    objectName: "resetWorkspaceButton"
                    visible: !app.converting
                    text: app.hasResults ? root.tr("home_start_over_button") : root.tr("home_clear_queue_button")
                    subtle: true
                    iconName: "rotate-ccw"
                    textColor: colors.muted
                    onClicked: app.startNew()
                }
            }

            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                Layout.minimumHeight: 0
                // Switching tabs must keep the active document, cursor and list
                // position, including when a very short batch finishes immediately.
                Loader {
                    anchors.fill: parent
                    visible: !root.reviewing
                    enabled: visible
                    sourceComponent: app.hasQueue ? queueView : emptyView
                }
                Loader {
                    anchors.fill: parent
                    active: app.hasResults
                    visible: root.reviewing
                    enabled: visible
                    sourceComponent: resultsView
                }
            }
        }

        DropArea {
            id: dropZone
            anchors.fill: parent
            enabled: !app.converting && !root.dialogVisible
            onEntered: drag => drag.accepted = drag.hasUrls
            onDropped: drop => {
                if (drop.hasUrls && app.openInputs(drop.urls))
                    drop.acceptProposedAction()
            }
            Rectangle {
                anchors.fill: parent
                anchors.margins: 12
                radius: 14
                visible: opacity > 0
                opacity: dropZone.containsDrag ? 1 : 0
                color: Qt.rgba(colors.document.r, colors.document.g, colors.document.b, 0.96)
                border.color: colors.action
                border.width: 2
                Behavior on opacity { NumberAnimation { duration: root.motionFastDuration } }
                Label {
                    anchors.centerIn: parent
                    text: root.tr("workspace_drop")
                    font.pixelSize: 24
                    font.weight: Font.DemiBold
                    color: colors.text
                }
            }
        }
    }

    component UrlBar: RowLayout {
        id: urlBar
        property bool compact: false
        spacing: compact ? 6 : 10
        Layout.fillWidth: true

        AppTextField {
            id: urlInput
            objectName: "urlInput"
            enabled: !app.converting
            placeholderText: urlBar.compact ? root.tr("home_add_url_placeholder") : root.tr("home_url_placeholder")
            surfaceColor: colors.input
            borderColor: colors.border
            accentColor: colors.accent
            textColor: colors.text
            placeholderColor: colors.subtle
            Accessible.name: root.tr("qml_webpage_url")
            Accessible.description: root.tr("qml_webpage_url_description")
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            text: root.urlDraft
            onTextEdited: root.urlDraft = text
            onAccepted: app.addUrl(text)
        }
        AppButton {
            text: root.tr("qml_add_webpage")
            enabled: !app.converting
            iconName: "link"
            onClicked: app.addUrl(urlInput.text)
        }
        AppButton {
            objectName: "multipleUrlsButton"
            text: root.tr("qml_multiple_urls")
            enabled: !app.converting
            subtle: true
            leftPadding: urlBar.compact ? 6 : 10
            Accessible.description: root.tr("qml_multiple_urls_description")
            onClicked: batchUrlDialog.open()
        }
    }

    Component {
        id: emptyView

        Item {
            id: welcome
            readonly property bool shortWindow: height < 550

            ColumnLayout {
                anchors.centerIn: parent
                width: Math.min(780, parent.width - (root.compactLayout ? 40 : 80))
                spacing: welcome.shortWindow ? 14 : 22

                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: welcome.shortWindow ? 312 : Math.min(430, welcome.height - 170)
                    color: colors.document
                    radius: 18
                    border.color: colors.border

                    ColumnLayout {
                        anchors.centerIn: parent
                        width: parent.width - 64
                        spacing: welcome.shortWindow ? 9 : 14

                        Image {
                            source: "../resources/icons/documents.svg"
                            sourceSize: Qt.size(900, 510)
                            fillMode: Image.PreserveAspectFit
                            Layout.preferredWidth: welcome.shortWindow ? 140 : 222
                            Layout.preferredHeight: welcome.shortWindow ? 80 : 126
                            Layout.alignment: Qt.AlignHCenter
                        }

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 7

                            Label {
                                text: root.tr("workspace_drop")
                                color: colors.text
                                font.pixelSize: welcome.shortWindow ? 25 : 30
                                font.weight: Font.DemiBold
                                font.letterSpacing: -0.65
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                            Label {
                                objectName: "homeReaderHint"
                                readonly property bool setupMessage: app.readerChoice === "docling" &&
                                    app.reader.message.length > 0 && !pageReview.visible
                                text: setupMessage ? app.reader.message
                                    : app.readerMaySendFiles || root.needsDocling ? root.readerHint()
                                    : !app.instant ? root.tr("workspace_formats")
                                    : app.quickVision ? root.tr(app.preservePdfImages ? "reader_images_vision" : "reader_instant_vision")
                                    : app.ocrEnabled ? root.readerHint() : root.tr("reader_instant")
                                textFormat: Text.PlainText
                                color: setupMessage && app.reader.failed ? colors.danger : colors.muted
                                font.pixelSize: 14
                                wrapMode: Text.Wrap
                                maximumLineCount: welcome.shortWindow ? 2 : 4
                                elide: Text.ElideRight
                                horizontalAlignment: Text.AlignHCenter
                                Layout.fillWidth: true
                            }
                        }

                        RowLayout {
                            Layout.alignment: Qt.AlignHCenter
                            Layout.topMargin: welcome.shortWindow ? 8 : 13
                            spacing: 10
                            AppButton {
                                objectName: "chooseFilesButton"
                                text: root.tr("home_add_files_button")
                                primary: true
                                iconName: "plus"
                                leftPadding: 21
                                implicitHeight: 40
                                onClicked: openFileDialog.open()
                            }
                            AppButton {
                                text: root.tr("qml_add_folder")
                                iconName: "folder"
                                implicitHeight: 40
                                leftPadding: 21
                                onClicked: openFolderDialog.open()
                            }
                            AppButton {
                                objectName: "pasteImage"
                                text: root.tr("reader_paste")
                                iconName: "copy"
                                implicitHeight: 40
                                onClicked: app.pasteImage()
                            }
                        }
                        RowLayout {
                            Layout.alignment: Qt.AlignHCenter
                            spacing: 14
                            ReaderPicker {
                                objectName: "homeReader"
                                Layout.preferredWidth: 200
                                implicitHeight: 34
                            }
                            AppButton {
                                objectName: "toggleInstant"
                                visible: !app.readerMaySendFiles && !root.needsDocling
                                subtle: true
                                textColor: colors.muted
                                text: root.tr(app.instant ? "reader_show_options" : "reader_enable_instant")
                                onClicked: app.setInstant(!app.instant)
                            }
                            AppButton {
                                objectName: "homeInstallDocling"
                                visible: root.needsDocling
                                text: root.tr(app.reader.busy ? "qml_cancel" : "reader_download")
                                onClicked: app.reader.busy ? app.reader.cancel() : app.reader.run("install")
                            }
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 14
                    Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }
                    Label {
                        text: root.tr("workspace_or_web")
                        color: colors.muted
                        font.pixelSize: 13
                        font.weight: Font.Medium
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    UrlBar {}
                    Label {
                        text: root.tr("workspace_web_privacy")
                        color: colors.subtle
                        font.pixelSize: 12
                        Layout.leftMargin: 2
                    }
                }
            }
        }
    }

    Component {
        id: queueView

        RowLayout {
            spacing: root.compactLayout ? 16 : 24

            Rectangle {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                color: colors.document
                border.color: colors.border
                radius: 11

                ColumnLayout {
                    anchors.fill: parent
                    anchors.margins: 1
                    spacing: 0
                    UrlBar {
                        compact: true
                        Layout.margins: root.compactLayout ? 10 : 14
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }

                    ListView {
                        id: queueList
                        objectName: "queueList"
                        clip: true
                        model: app.queueModel
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        reuseItems: true
                        ScrollBar.vertical: ScrollBar {}
                        function showAdded(row) {
                            if (row > 0)
                                queueList.positionViewAtIndex(row, ListView.Beginning)
                        }
                        Component.onCompleted: {
                            if (app.hasResults && app.pendingCount)
                                Qt.callLater(showAdded, app.resultCount)
                        }
                        Connections {
                            target: app
                            function onInputsAdded(firstNewRow) {
                                Qt.callLater(queueList.showAdded, firstNewRow)
                            }
                        }
                        delegate: Item {
                            id: queueRow
                            required property int index
                            required property string name
                            required property string source
                            required property string kind
                            required property string conversionState
                            readonly property bool inProgress: app.converting && app.activeSource === source

                            width: queueList.width
                            height: root.compactLayout ? 55 : 61
                            Accessible.role: Accessible.ListItem
                            Accessible.name: name + ", " + stateLabel.text
                            HoverHandler { id: rowHover }
                            Rectangle {
                                anchors.fill: parent
                                color: queueRow.inProgress ? colors.actionSoft
                                    : rowHover.hovered ? colors.surfaceAlt : "transparent"
                            }
                            Rectangle {
                                anchors.bottom: parent.bottom
                                x: 16
                                width: parent.width - 32
                                height: 1
                                color: colors.border
                                opacity: 0.6
                            }

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 16
                                anchors.rightMargin: 12
                                spacing: 12

                                FileBadge { source: queueRow.source; dark: root.dark }

                                ColumnLayout {
                                    spacing: 3
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                    Label {
                                        text: queueRow.name
                                        textFormat: Text.PlainText
                                        color: colors.text
                                        font.pixelSize: 14
                                        font.weight: Font.Medium
                                        elide: Text.ElideMiddle
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                    }
                                    Label {
                                        text: queueRow.kind === "URL"
                                            ? root.tr("workspace_url_provider") : queueRow.source
                                        textFormat: Text.PlainText
                                        color: colors.subtle
                                        font.pixelSize: 12
                                        elide: Text.ElideMiddle
                                        Layout.fillWidth: true
                                        Layout.minimumWidth: 0
                                    }
                                }

                                Label {
                                    id: stateLabel
                                    visible: app.hasResults || app.converting
                                    text: queueRow.inProgress ? root.tr("qml_converting")
                                        : queueRow.conversionState === "failed" ? root.tr("qml_failed")
                                        : queueRow.conversionState === "ready" ? root.tr("workspace_ready")
                                        : root.tr("workspace_pending")
                                    color: queueRow.conversionState === "failed" ? colors.danger
                                        : queueRow.conversionState === "ready" ? colors.success : colors.muted
                                    font.pixelSize: 12
                                    font.weight: Font.Medium
                                }
                                AppButton {
                                    enabled: !app.converting
                                    subtle: true
                                    iconName: "x"
                                    textColor: colors.muted
                                    Accessible.name: root.tr("qml_remove_from_queue").replace("{name}", queueRow.name)
                                    ToolTip.visible: hovered
                                    ToolTip.delay: 450
                                    ToolTip.text: Accessible.name
                                    onClicked: app.removeQueued(queueRow.index)
                                }
                            }
                        }
                    }
                    Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.leftMargin: 16
                        Layout.rightMargin: 8
                        Layout.minimumHeight: 44
                        Label {
                            text: app.pendingCount > 0
                                ? root.tr("workspace_pending_count").replace("{count}", app.pendingCount)
                                : root.tr("workspace_up_to_date")
                            color: colors.muted
                            font.pixelSize: 12
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            elide: Text.ElideRight
                        }
                        AppButton {
                            visible: app.hasResults
                            enabled: !app.converting
                            text: root.tr("workspace_reset_results")
                            subtle: true
                            textColor: colors.muted
                            onClicked: app.backToQueue()
                        }
                    }
                }
            }

            ColumnLayout {
                Layout.preferredWidth: root.compactLayout ? 270 : 338
                Layout.minimumWidth: root.compactLayout ? 270 : 338
                Layout.maximumWidth: root.compactLayout ? 270 : 338
                Layout.fillHeight: true
                spacing: 14

                Label {
                    text: root.tr("workspace_options")
                    font.pixelSize: 17
                    font.weight: Font.DemiBold
                    color: colors.text
                    Layout.topMargin: 4
                }
                ScrollView {
                    id: conversionRailScroll
                    readonly property var options: app.queueOptions
                    clip: true
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 0
                    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff

                    ColumnLayout {
                        width: conversionRailScroll.availableWidth - 8
                        spacing: root.height < 630 ? 8 : root.compactLayout ? 12 : 18

                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 7
                            visible: conversionRailScroll.options.reader || app.reader.busy
                            Label {
                                text: root.tr("reader_title")
                                color: colors.text
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                            ReaderPicker {
                                objectName: "quickReader"
                                Accessible.description: queueReaderDetails.hint
                                Layout.fillWidth: true
                            }
                            ReaderDetails {
                                id: queueReaderDetails
                                hint: !conversionRailScroll.options.pdf && app.readerChoice === "vision" && app.reader.visionAvailable
                                    ? root.tr("reader_local") : root.readerHint()
                            }
                        }

                        AppButton {
                            objectName: "advancedConversion"
                            id: advancedConversion
                            visible: conversionRailScroll.options.pdf || conversionRailScroll.options.docx
                            property bool expanded: app.fastPdfConversion || app.anydocForConversion
                                || app.preservePdfImages || app.preserveDocxImages
                            text: root.tr("reader_advanced")
                            iconName: expanded ? "minus" : "plus"
                            subtle: true
                            onClicked: expanded = !expanded
                        }
                        ThemeToggleRow {
                            visible: conversionRailScroll.options.pdf && advancedConversion.expanded
                            id: fastPdfConversionToggle
                            objectName: "queueFastPdf"
                            title: root.tr("home_fast_pdf_conversion_label")
                            detail: root.tr("workspace_fast_pdf")
                            ToolTip.visible: hovered
                            ToolTip.delay: 500
                            ToolTip.text: root.tr("home_fast_pdf_conversion_detail")
                            enabled: !app.converting && !app.preservePdfImages &&
                                (!app.ocrEnabled || app.readerChoice === "tesseract")
                            checked: app.fastPdfConversion
                        }
                        Connections {
                            target: fastPdfConversionToggle
                            function onToggled(enabled) {
                                app.setFastPdfConversion(enabled)
                            }
                        }
                        ThemeToggleRow {
                            objectName: "queueAnydoc"
                            visible: conversionRailScroll.options.anydoc
                                && (!advancedConversion.visible || advancedConversion.expanded)
                            title: root.tr("home_anydoc_conversion_label")
                            detail: root.tr(conversionRailScroll.options.workbook ? "workspace_sheet_formats" : "workspace_anydoc")
                            ToolTip.visible: hovered
                            ToolTip.delay: 500
                            ToolTip.text: root.tr("home_anydoc_conversion_detail")
                            enabled: !app.converting
                            checked: app.anydocForConversion
                            onToggled: checked => app.setAnydocForConversion(checked)
                        }

                        Rectangle { visible: advancedConversion.visible && advancedConversion.expanded; Layout.fillWidth: true; height: 1; color: colors.border }

                        ThemeToggleRow {
                            visible: conversionRailScroll.options.pdf && advancedConversion.expanded
                            title: root.tr("home_preserve_pdf_images_label")
                            detail: root.height < 630 ? "" : root.tr("workspace_pdf_images")
                            ToolTip.visible: hovered && root.height < 630
                            ToolTip.delay: 500
                            ToolTip.text: root.tr("workspace_pdf_images")
                            enabled: !app.converting
                            checked: app.preservePdfImages
                            onToggled: checked => app.setPreservePdfImages(checked)
                        }
                        ThemeToggleRow {
                            visible: conversionRailScroll.options.docx && advancedConversion.expanded
                            title: root.tr("home_preserve_docx_images_label")
                            detail: root.height < 630 ? "" : root.tr("workspace_docx_images")
                            ToolTip.visible: hovered && root.height < 630
                            ToolTip.delay: 500
                            ToolTip.text: root.tr("workspace_docx_images")
                            enabled: !app.converting
                            checked: app.preserveDocxImages
                            onToggled: checked => app.setPreserveDocxImages(checked)
                        }

                        Rectangle {
                            visible: conversionRailScroll.options.reader || conversionRailScroll.options.anydoc || app.reader.busy
                            Layout.fillWidth: true
                            height: 1
                            color: colors.border
                        }

                        ColumnLayout {
                            spacing: 8
                            Layout.fillWidth: true
                            Label {
                                text: root.tr("qml_output_label")
                                color: colors.text
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                            RowLayout {
                                spacing: 2
                                PreviewModeButton {
                                    text: root.tr("home_save_mode_combined")
                                    selected: app.saveCombined
                                    Accessible.name: text
                                    onClicked: app.setSaveCombined(true)
                                }
                                PreviewModeButton {
                                    text: root.tr("home_save_mode_separate")
                                    selected: !app.saveCombined
                                    Accessible.name: text
                                    onClicked: app.setSaveCombined(false)
                                }
                            }
                            RowLayout {
                                spacing: 6
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                Label {
                                    text: !app.saveCombined && app.saveToSourceFolder
                                        ? root.tr("qml_default_source_folders")
                                        : app.outputFolder || root.tr("qml_choose_location_when_saving")
                                    textFormat: Text.PlainText
                                    color: colors.subtle
                                    font.pixelSize: 12
                                    elide: Text.ElideMiddle
                                    Layout.fillWidth: true
                                    Layout.minimumWidth: 0
                                }
                                AppButton {
                                    subtle: true
                                    iconName: "folder"
                                    Accessible.name: root.tr("qml_set_folder")
                                    ToolTip.visible: hovered
                                    ToolTip.text: Accessible.name
                                    onClicked: outputFolderDialog.open()
                                }
                            }
                        }
                    }
                }

                AppButton {
                    objectName: "convertButton"
                    visible: !app.converting
                    enabled: !app.reader.busy || app.pendingCount === 0
                    text: app.pendingCount > 0
                        ? root.tr(app.pendingCount === 1 ? "qml_convert_one" : "qml_convert_many")
                            .replace("{count}", app.pendingCount)
                        : root.tr("qml_review_markdown")
                    primary: true
                    iconName: app.pendingCount > 0 ? "play" : "panel-right"
                    implicitHeight: 42
                    Layout.fillWidth: true
                    onClicked: {
                        if (app.pendingCount > 0)
                            app.convert()
                        else
                            root.showInputs = false
                    }
                }
            }
        }
    }

    Component {
        id: resultsView

        ReviewPane {
            root: ApplicationWindow.window
            onCopyCurrent: root.requestCopy()
            onCopyChecked: root.requestSelectionCopy()
            onEditCurrent: editor.begin()
            onReviewPages: pageReview.begin()
            onSaveChecked: root.requestSave()
            onSaveFolder: {
                root.saveSnapshot = app.exportSources()
                saveAllResultsDialog.currentFolder = app.suggestedSeparateOutputFolderUrl
                saveAllResultsDialog.open()
            }
        }
    }

    component SettingsPage: ScrollView {
        id: settingsPage
        objectName: "settingsScroll"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        ScrollBar.vertical.policy: ScrollBar.AsNeeded

        ColumnLayout {
            width: Math.min(settingsPage.width - 48, 860)
            x: (settingsPage.width - width) / 2
            spacing: 16

            SectionPanel {
                title: root.tr("qml_output_title")
                subtitle: root.tr("qml_output_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                Layout.fillWidth: true

                SettingsField {
                    label: root.tr("qml_default_folder")
                    detail: root.tr("qml_default_folder_detail")
                    Layout.fillWidth: true

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10

                        AppTextField {
                            text: app.outputFolder
                            placeholderText: root.tr("qml_no_default_folder")
                            Accessible.name: root.tr("qml_default_output_folder")
                            surfaceColor: colors.input
                            borderColor: colors.border
                            accentColor: colors.accent
                            textColor: colors.text
                            placeholderColor: colors.subtle
                            Layout.fillWidth: true
                            onEditingFinished: app.setOutputFolder(text)
                        }

                        AppButton {
                            text: root.tr("browse_button_compact")
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            onClicked: outputFolderDialog.open()
                        }
                    }
                }

                ThemeToggleRow {
                    title: root.tr("qml_combined_save_mode")
                    detail: root.tr("qml_combined_save_mode_detail")
                    checked: app.saveCombined
                    textColor: colors.text
                    mutedTextColor: colors.muted
                    onToggled: checked => app.setSaveCombined(checked)
                    Layout.fillWidth: true
                }

                ThemeToggleRow {
                    title: root.tr("settings_save_to_source_folder_label")
                    detail: root.tr("settings_save_to_source_folder_tooltip")
                    checked: app.saveToSourceFolder
                    textColor: colors.text
                    mutedTextColor: colors.muted
                    onToggled: checked => app.setSaveToSourceFolder(checked)
                    Layout.fillWidth: true
                }

                ThemeToggleRow {
                    title: root.tr("qml_update_notifications")
                    detail: root.tr("qml_update_notifications_detail")
                    checked: app.updateNotificationsEnabled
                    textColor: colors.text
                    mutedTextColor: colors.muted
                    onToggled: checked => app.setUpdateNotificationsEnabled(checked)
                    Layout.fillWidth: true
                }
            }

            SectionPanel {
                title: root.tr("settings_conversion_group")
                subtitle: root.tr("settings_conversion_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                Layout.fillWidth: true

                RowLayout {
                    visible: app.finderSupported
                    Layout.fillWidth: true
                    Label {
                        text: root.tr("reader_finder")
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        color: colors.muted
                        Layout.fillWidth: true
                    }
                    AppButton {
                        text: root.tr("reader_finder_install")
                        onClicked: app.installFinderAction()
                    }
                }
                ThemeToggleRow {
                    title: root.tr("settings_anydoc_default_label")
                    detail: root.tr("settings_anydoc_default_detail")
                    checked: app.anydocDefaultEnabled
                    textColor: colors.text
                    mutedTextColor: colors.muted
                    onToggled: checked => app.setAnydocDefaultEnabled(checked)
                    Layout.fillWidth: true
                }
            }

            SectionPanel {
                title: root.tr("settings_appearance_group")
                subtitle: root.tr("settings_appearance_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                Layout.fillWidth: true

                SettingsField {
                    label: root.tr("settings_theme_label")
                    detail: root.tr("settings_theme_detail")
                    Layout.fillWidth: true

                    ThemeComboBox {
                        Accessible.name: root.tr("qml_application_theme")
                        model: [root.tr("qml_theme_light"), root.tr("qml_theme_dark"), root.tr("qml_theme_system")]
                        currentIndex: app.themeMode === "dark" ? 1 : app.themeMode === "system" ? 2 : 0
                        onActivated: index => app.setThemeMode(index === 1 ? "dark" : index === 2 ? "system" : "light")
                        Layout.fillWidth: true
                        Layout.maximumWidth: 380
                        Layout.alignment: Qt.AlignLeft
                    }
                }

                SettingsField {
                    label: root.tr("settings_language_label")
                    detail: root.tr("settings_language_detail")
                    Layout.fillWidth: true

                    ThemeComboBox {
                        Accessible.name: root.tr("settings_language_label")
                        model: app.availableLanguageLabels
                        currentIndex: Math.max(0, app.availableLanguageCodes.indexOf(app.currentLanguage))
                        onActivated: index => app.setLanguage(app.availableLanguageCodes[index])
                        Layout.fillWidth: true
                        Layout.maximumWidth: 380
                        Layout.alignment: Qt.AlignLeft
                    }
                }

                ThemeToggleRow {
                    title: root.tr("qml_reduce_motion")
                    detail: root.tr("qml_reduce_motion_detail")
                    checked: app.reduceMotion
                    textColor: colors.text
                    mutedTextColor: colors.muted
                    onToggled: checked => app.setReduceMotion(checked)
                    Layout.fillWidth: true
                }
            }

            SectionPanel {
                title: root.tr("settings_ocr_group")
                subtitle: root.tr("qml_ocr_settings_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                Layout.fillWidth: true

                ReaderPicker {
                    objectName: "settingsReader"
                    showServers: moreSettings.expanded
                    Layout.fillWidth: true
                }
                ReaderDetails {}

                ThemeToggleRow {
                    visible: app.readerChoice === "vision" && app.reader.visionAvailable
                    title: root.tr("reader_manual")
                    detail: root.tr("reader_scope_detail")
                    checked: !app.quickVision
                    enabled: !app.converting && !app.reader.busy
                    onToggled: checked => app.setReaderChoice(checked ? "vision_all" : "vision")
                }

                AppButton {
                    id: moreSettings
                    objectName: "moreReaders"
                    property bool expanded: app.ocrEnabled && !root.localReader
                    text: root.tr("reader_servers")
                    iconName: expanded ? "minus" : "plus"
                    subtle: true
                    onClicked: expanded = !expanded
                }

                FieldGroup {
                    visible: moreSettings.expanded
                    label: root.tr("qml_ocr_presets")
                    detail: root.tr("qml_ocr_presets_detail")
                    Layout.fillWidth: true

                    ColumnLayout {
                        spacing: 8
                        Layout.fillWidth: true

                        Repeater {
                            model: app.ocrPresetActions

                            delegate: RowLayout {
                                spacing: 10
                                Layout.fillWidth: true

                                ColumnLayout {
                                    spacing: 2
                                    Layout.fillWidth: true

                                    Label {
                                        text: modelData.label
                                        color: colors.text
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }

                                    Label {
                                        text: modelData.detail
                                        color: colors.muted
                                        font.pixelSize: 11
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }

                                AppButton {
                                    text: root.tr("qml_apply")
                                    iconName: "file-check"
                                    accentColor: colors.action
                                    surfaceColor: colors.surfaceAlt
                                    borderColor: colors.border
                                    textColor: colors.text
                                    onClicked: app.applyOcrPreset(modelData.id)
                                }
                            }
                        }
                    }
                }

                RowLayout {
                    visible: app.readerChoice === "tesseract" || root.showAzureTesseractSettings()
                    Layout.fillWidth: true
                    AppButton {
                        objectName: "germanPack"
                        enabled: !app.reader.busy && !app.converting
                        text: root.tr(!app.reader.packsReady ? "reader_install_german"
                            : app.useAppTessdata ? "reader_use_system" : "reader_use_german")
                        onClicked: {
                            if (app.reader.packsReady)
                                app.setUseAppTessdata(!app.useAppTessdata)
                            else
                                app.reader.run("packs")
                        }
                    }
                    Label {
                        text: root.tr("reader_pack_detail")
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                    }
                }
                FieldGroup {
                    label: root.tr("qml_fallback_provider")
                    detail: root.ocrFallbackDetail()
                    visible: app.ocrEnabled && app.ocrProvider !== "azure_tesseract" && !root.localReader
                    Layout.fillWidth: true

                    ThemeComboBox {
                        Accessible.name: root.tr("qml_fallback_ocr_provider")
                        model: root.ocrFallbackLabels()
                        currentIndex: root.ocrFallbackIndex(app.ocrFallbackProvider)
                        onActivated: index => app.setOcrFallbackProvider(root.ocrFallbackFromIndex(index))
                        Layout.fillWidth: true
                    }
                }

                FieldGroup {
                    label: root.tr("qml_setup_actions")
                    detail: root.tr("qml_setup_actions_detail")
                    visible: app.ocrEnabled && !root.localReader && moreSettings.expanded
                    Layout.fillWidth: true

                    ColumnLayout {
                        spacing: 8
                        Layout.fillWidth: true

                        Repeater {
                            model: app.ocrSetupActions

                            delegate: RowLayout {
                                spacing: 10
                                Layout.fillWidth: true

                                ColumnLayout {
                                    spacing: 2
                                    Layout.fillWidth: true

                                    Label {
                                        text: modelData.label
                                        color: colors.text
                                        font.pixelSize: 12
                                        font.weight: Font.DemiBold
                                        elide: Text.ElideRight
                                        Layout.fillWidth: true
                                    }

                                    Label {
                                        text: modelData.detail
                                        color: colors.muted
                                        font.pixelSize: 11
                                        wrapMode: Text.WordWrap
                                        Layout.fillWidth: true
                                    }
                                }

                                AppButton {
                                    text: modelData.action === "open"
                                        ? root.tr("qml_open")
                                        : root.tr("workspace_copy")
                                    iconName: modelData.action === "open" ? "external-link" : "copy"
                                    accentColor: colors.action
                                    surfaceColor: colors.surfaceAlt
                                    borderColor: colors.border
                                    textColor: colors.text
                                    onClicked: app.runOcrSetupAction(
                                        modelData.action,
                                        modelData.value,
                                        modelData.label
                                    )
                                }
                            }
                        }
                    }
                }

                FieldGroup {
                    label: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_azure_endpoint")
                        : root.tr("qml_azure_endpoint")
                    detail: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_azure_endpoint_detail")
                        : root.tr("qml_azure_endpoint_detail")
                    visible: root.showAzureTesseractSettings()
                    Layout.fillWidth: true

                    AppTextField {
                        id: azureEndpointField
                        objectName: "docintelEndpoint"
                        text: app.docintelEndpoint
                        placeholderText: "https://example.cognitiveservices.azure.com/"
                        Accessible.name: app.ocrProvider === "glmocr"
                            ? root.tr("qml_fallback_azure_endpoint")
                            : root.tr("qml_azure_endpoint")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: app.setDocintelEndpoint(text)
                    }
                }

                FieldGroup {
                    label: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_tesseract_languages")
                        : root.tr("qml_tesseract_languages")
                    detail: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_tesseract_languages_detail")
                        : ""
                    visible: app.readerChoice === "tesseract" || root.showAzureTesseractSettings()
                    Layout.fillWidth: true

                    AppTextField {
                        objectName: "tesseractLanguages"
                        enabled: !app.useAppTessdata
                        text: app.ocrLanguages
                        placeholderText: "eng or eng+deu"
                        Accessible.name: app.ocrProvider === "glmocr"
                            ? root.tr("qml_fallback_tesseract_languages")
                            : root.tr("qml_tesseract_languages")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: if (!app.useAppTessdata) app.setOcrLanguages(text)
                    }
                }

                FieldGroup {
                    label: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_tesseract_executable")
                        : root.tr("qml_tesseract_executable")
                    detail: app.ocrProvider === "glmocr"
                        ? root.tr("qml_fallback_tesseract_executable_detail")
                        : ""
                    visible: app.readerChoice === "tesseract" || root.showAzureTesseractSettings()
                    Layout.fillWidth: true

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 10
                        AppTextField {
                            objectName: "tesseractPath"
                            text: app.tesseractPath
                            placeholderText: root.tr("qml_optional_executable_path")
                            Accessible.name: app.ocrProvider === "glmocr"
                                ? root.tr("qml_fallback_tesseract_executable")
                                : root.tr("qml_tesseract_executable")
                            surfaceColor: colors.input
                            borderColor: colors.border
                            accentColor: colors.accent
                            textColor: colors.text
                            placeholderColor: colors.subtle
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            onEditingFinished: app.setTesseractPath(text)
                        }
                        AppButton {
                            objectName: "browseTesseract"
                            focusPolicy: Qt.StrongFocus
                            text: root.tr("browse_button_compact")
                            Accessible.name: root.tr("settings_tesseract_dialog")
                            iconName: "folder"
                            onClicked: tesseractDialog.open()
                        }
                    }
                }
            }

            SectionPanel {
                title: root.tr("settings_glmocr_group")
                subtitle: root.tr("qml_glmocr_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                visible: app.ocrEnabled && app.ocrProvider === "glmocr"
                Layout.fillWidth: true

                FieldGroup {
                    label: root.tr("settings_glmocr_mode_label")
                    detail: app.glmocrMode === "ollama"
                        ? root.tr("qml_glmocr_ollama_detail")
                        : app.glmocrMode === "sdk_server"
                            ? root.tr("qml_glmocr_sdk_detail")
                            : root.tr("qml_glmocr_api_detail")
                    Layout.fillWidth: true

                    ThemeComboBox {
                        Accessible.name: root.tr("qml_glmocr_mode")
                        model: [
                            root.tr("settings_glmocr_mode_maas"),
                            root.tr("settings_glmocr_mode_ollama"),
                            root.tr("settings_glmocr_mode_sdk_server")
                        ]
                        currentIndex: app.glmocrMode === "ollama" ? 1 : app.glmocrMode === "sdk_server" ? 2 : 0
                        onActivated: index => app.setGlmocrMode(index === 1 ? "ollama" : index === 2 ? "sdk_server" : "maas")
                        Layout.fillWidth: true
                    }
                }

                FieldGroup {
                    label: root.tr("settings_glmocr_ollama_host_label")
                    visible: app.glmocrMode === "ollama"
                    Layout.fillWidth: true

                    AppTextField {
                        text: app.glmocrOllamaHost
                        placeholderText: "127.0.0.1"
                        Accessible.name: root.tr("qml_glmocr_ollama_host")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: app.setGlmocrOllamaHost(text)
                    }
                }

                RowLayout {
                    visible: app.glmocrMode === "ollama"
                    Layout.fillWidth: true
                    spacing: 10

                    FieldGroup {
                        label: root.tr("settings_glmocr_ollama_port_label")
                        Layout.preferredWidth: 150
                        Layout.fillWidth: false

                        ThemeSpinBox {
                            Accessible.name: root.tr("qml_glmocr_ollama_port")
                            from: 1
                            to: 65535
                            value: app.glmocrOllamaPort
                            textFromValue: function(value, locale) { return value.toString() }
                            onValueModified: app.setGlmocrOllamaPort(value)
                        }
                    }

                    FieldGroup {
                        label: root.tr("settings_glmocr_ollama_model_label")
                        Layout.fillWidth: true

                        AppTextField {
                            text: app.glmocrOllamaModel
                            placeholderText: "glm-ocr:latest"
                            Accessible.name: root.tr("qml_glmocr_ollama_model")
                            surfaceColor: colors.input
                            borderColor: colors.border
                            accentColor: colors.accent
                            textColor: colors.text
                            placeholderColor: colors.subtle
                            Layout.fillWidth: true
                            onEditingFinished: app.setGlmocrOllamaModel(text)
                        }
                    }
                }

                FieldGroup {
                    label: root.tr("settings_glmocr_sdk_server_url_label")
                    visible: app.glmocrMode === "sdk_server"
                    Layout.fillWidth: true

                    AppTextField {
                        text: app.glmocrSdkServerUrl
                        placeholderText: "http://127.0.0.1:5002/glmocr/parse"
                        Accessible.name: root.tr("qml_glmocr_sdk_server_endpoint")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: app.setGlmocrSdkServerUrl(text)
                    }
                }
            }

            SectionPanel {
                title: root.tr("conversion_backend_http_ocr")
                subtitle: root.tr("qml_http_ocr_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                visible: root.showHttpOcrSettings()
                Layout.fillWidth: true

                FieldGroup {
                    label: root.tr("qml_endpoint")
                    detail: root.tr("qml_http_ocr_endpoint_detail")
                    Layout.fillWidth: true

                    AppTextField {
                        text: app.httpOcrEndpoint
                        placeholderText: "http://127.0.0.1:8000/ocr"
                        Accessible.name: root.tr("qml_http_ocr_endpoint")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: app.setHttpOcrEndpoint(text)
                    }
                }

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true

                    FieldGroup {
                        label: root.tr("qml_model")
                        detail: root.tr("qml_optional_model_detail")
                        Layout.fillWidth: true

                        AppTextField {
                            text: app.httpOcrModel
                            placeholderText: "surya, doctr, paddleocr, ..."
                            Accessible.name: root.tr("qml_http_ocr_model")
                            surfaceColor: colors.input
                            borderColor: colors.border
                            accentColor: colors.accent
                            textColor: colors.text
                            placeholderColor: colors.subtle
                            Layout.fillWidth: true
                            onEditingFinished: app.setHttpOcrModel(text)
                        }
                    }

                    FieldGroup {
                        label: root.tr("qml_timeout")
                        detail: root.tr("qml_seconds_detail")
                        Layout.preferredWidth: 150
                        Layout.fillWidth: false

                        ThemeSpinBox {
                            Accessible.name: root.tr("qml_http_ocr_timeout")
                            from: 1
                            to: 3600
                            value: app.httpOcrTimeoutSeconds
                            textFromValue: function(value, locale) { return value.toString() }
                            onValueModified: app.setHttpOcrTimeoutSeconds(value)
                        }
                    }
                }

                FieldGroup {
                    label: root.tr("qml_api_key_environment_variable")
                    detail: root.tr("qml_api_key_environment_variable_detail")
                    Layout.fillWidth: true

                    AppTextField {
                        text: app.httpOcrApiKeyEnv
                        placeholderText: "OCR_HTTP_API_KEY"
                        Accessible.name: root.tr("qml_http_ocr_api_key_environment_variable")
                        surfaceColor: colors.input
                        borderColor: colors.border
                        accentColor: colors.accent
                        textColor: colors.text
                        placeholderColor: colors.subtle
                        Layout.fillWidth: true
                        onEditingFinished: app.setHttpOcrApiKeyEnv(text)
                    }
                }
            }

            RowLayout {
                id: ocrChecks
                enabled: !app.reader.busy && !app.converting
                readonly property var check: root.ocrCheck(azureEndpointField.text.trim())
                property string message: ""
                property bool failed: false
                readonly property bool showResult: message.length > 0 && !(root.activeFocusItem instanceof TextField)
                visible: app.readerChoice !== "none" && !root.needsDocling
                spacing: 10
                Layout.fillWidth: true

                Connections {
                    target: app
                    function onSettingsChanged() { ocrChecks.message = "" }
                    function onOcrConnectionTestChanged() {
                        if (app.ocrConnectionTestRunning)
                            ocrChecks.message = ""
                    }
                    function onOcrCheckFinished(kind, message) {
                        ocrChecks.failed = kind === "error"
                        ocrChecks.message = message
                    }
                }

                Label {
                    objectName: "ocrCheckFeedback"
                    text: ocrChecks.showResult ? ocrChecks.message : ocrChecks.check.detail
                    textFormat: Text.PlainText
                    color: !ocrChecks.showResult ? colors.muted : ocrChecks.failed ? colors.danger : colors.success
                    font.pixelSize: 12
                    wrapMode: Text.Wrap
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                }
                AppButton {
                    objectName: "validateOcrButton"
                    visible: !root.localReader
                    focusPolicy: Qt.StrongFocus
                    text: root.tr("qml_validate_ocr")
                    enabled: !app.ocrConnectionTestRunning
                    iconName: "file-check"
                    onClicked: app.validateOcrSetup()
                }
                AppButton {
                    objectName: "testOcrConnectionButton"
                    focusPolicy: Qt.StrongFocus
                    text: app.ocrConnectionTestRunning
                        ? root.tr("qml_testing_connection")
                        : ocrChecks.check.label
                    enabled: !app.ocrConnectionTestRunning
                    primary: true
                    onClicked: app.testOcrConnection()
                }
            }

            SectionPanel {
                title: root.tr("qml_settings_profile")
                subtitle: root.tr("qml_settings_profile_detail")
                surfaceColor: colors.surface
                borderColor: colors.border
                textColor: colors.text
                mutedTextColor: colors.muted
                panelPadding: 14
                contentSpacing: 10
                bodySpacing: 9
                borderOpacity: dark ? 0.90 : 0.72
                Layout.fillWidth: true

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true

                    Label {
                        text: root.tr("qml_settings_profile_explanation")
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    AppButton {
                        text: root.tr("qml_export")
                        iconName: "save"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: exportSettingsProfileDialog.open()
                    }

                    AppButton {
                        text: root.tr("qml_import")
                        iconName: "folder-plus"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: importSettingsProfileDialog.open()
                    }
                }
            }

            Item {
                height: 24
            }
        }
    }

    component HelpPage: ScrollView {
        id: helpPage
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true

        ColumnLayout {
            width: Math.min(helpPage.width - 48, 860)
            x: (helpPage.width - width) / 2
            spacing: 16

            UtilitySectionPanel {
                title: root.tr("qml_common_tasks")
                subtitle: root.tr("qml_common_tasks_detail")

                Repeater {
                    model: [
                        { icon: "folder-plus", title: root.tr("qml_task_add_documents"), detail: root.tr("qml_task_add_documents_detail") },
                        { icon: "link", title: root.tr("qml_task_convert_webpage"), detail: root.tr("qml_task_convert_webpage_detail") },
                        { icon: "file-text", title: root.tr("qml_task_use_ocr"), detail: root.tr("qml_task_use_ocr_detail") },
                        { icon: "search", title: root.tr("workspace_find_task"), detail: root.tr("workspace_find_detail") },
                        { icon: "edit", title: root.tr("workspace_edit_task"), detail: root.tr("workspace_edit_detail") },
                        { icon: "save", title: root.tr("qml_task_save_markdown"), detail: root.tr("qml_task_save_markdown_detail") }
                    ]

                    delegate: RowLayout {
                        spacing: 10
                        Layout.fillWidth: true

                        Rectangle {
                            width: 34
                            height: 34
                            radius: 8
                            color: Qt.rgba(colors.accent.r, colors.accent.g, colors.accent.b, 0.12)
                            border.color: Qt.rgba(colors.accent.r, colors.accent.g, colors.accent.b, 0.24)

                            Icon {
                                anchors.centerIn: parent
                                name: modelData.icon
                                size: 17
                                color: colors.accent
                            }
                        }

                        ColumnLayout {
                            spacing: 2
                            Layout.fillWidth: true

                            Label {
                                text: modelData.title
                                color: colors.text
                                font.pixelSize: 13
                                font.weight: Font.Medium
                                Layout.fillWidth: true
                            }

                            Label {
                                text: modelData.detail
                                color: colors.muted
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            UtilitySectionPanel {
                title: root.tr("qml_reference_links")
                subtitle: root.tr("qml_reference_links_detail")

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true

                    Label {
                        text: app.availableReleaseAssets.length > 0
                            ? root.tr("qml_packaged_assets_available").replace("{version}", app.availableUpdateVersion)
                            : root.tr("qml_check_new_release")
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    AppButton {
                        text: root.tr("menu_check_updates")
                        iconName: "external-link"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: app.checkForUpdates()
                    }
                }

                Label {
                    visible: !!app.availableReleaseNotes
                    text: app.availableReleaseNotes
                    color: colors.text
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    maximumLineCount: 4
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }

                GridLayout {
                    visible: app.preferredReleaseAssetPreflightItems.length > 0
                    columns: helpPage.width < 760 ? 1 : 2
                    columnSpacing: 16
                    rowSpacing: 8
                    Layout.fillWidth: true

                    Repeater {
                        model: app.preferredReleaseAssetPreflightItems

                        delegate: RowLayout {
                            spacing: 10
                            Layout.fillWidth: true

                            Label {
                                text: modelData.label
                                color: colors.text
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                Layout.preferredWidth: 104
                                elide: Text.ElideRight
                            }

                            Label {
                                text: modelData.value
                                color: colors.muted
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                GridLayout {
                    visible: app.availableReleaseAssets.length > 0
                    columns: 2
                    columnSpacing: 10
                    rowSpacing: 10
                    Layout.fillWidth: true

                    Repeater {
                        model: app.availableReleaseAssets

                        delegate: AppButton {
                            text: modelData.name
                            iconName: "external-link"
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            Layout.fillWidth: true
                            onClicked: app.openReleaseAsset(modelData.url)
                        }
                    }
                }

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true

                    Label {
                        text: app.sourceUpdateRunning
                            ? app.sourceUpdateStatus
                            : app.sourceUpdateCommand
                            ? root.tr("qml_source_update_detail")
                            : root.tr("qml_source_update_unavailable")
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    AppButton {
                        text: app.sourceUpdateRunning
                            ? root.tr("qml_updating")
                            : root.tr("qml_run_source_update")
                        iconName: "rotate-ccw"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        enabled: app.canRunSourceUpdate && !app.converting
                        onClicked: app.runSourceUpdate()
                    }

                    AppButton {
                        text: root.tr("qml_restart_app")
                        iconName: "rotate-ccw"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        visible: app.sourceUpdateNeedsRestart
                        enabled: app.sourceUpdateNeedsRestart
                            && !app.sourceUpdateRunning
                            && !app.updateInstallRunning
                            && !app.converting
                        onClicked: app.restartApp()
                    }

                    AppButton {
                        text: root.tr("qml_copy_command")
                        iconName: "copy"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        enabled: !!app.sourceUpdateCommand && !app.sourceUpdateRunning
                        onClicked: app.copySourceUpdateCommand()
                    }
                }

                ProgressBar {
                    visible: app.sourceUpdateRunning
                    from: 0
                    to: 100
                    value: app.sourceUpdateProgress
                    Layout.fillWidth: true
                    Layout.preferredHeight: 4
                }

                GridLayout {
                    columns: 2
                    columnSpacing: 10
                    rowSpacing: 10
                    Layout.fillWidth: true

                    Repeater {
                        model: [
                            { label: root.tr("help_open_repository"), url: "https://github.com/imadreamerboy/markitdown-gui" },
                            { label: root.tr("help_open_releases"), url: "https://github.com/imadreamerboy/markitdown-gui/releases" },
                            { label: root.tr("help_open_glmocr"), url: "https://github.com/zai-org/GLM-OCR" },
                            { label: root.tr("help_open_tesseract"), url: "https://github.com/tesseract-ocr/tesseract" },
                            { label: root.tr("help_open_defuddle_docs"), url: "https://defuddle.md/docs" },
                            { label: root.tr("help_open_azure_ocr_pricing"), url: "https://azure.microsoft.com/en-us/products/ai-foundry/tools/document-intelligence#Pricing" }
                        ]

                        delegate: AppButton {
                            text: modelData.label
                            iconName: "external-link"
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            Layout.fillWidth: true
                            onClicked: app.openExternalUrl(modelData.url)
                        }
                    }
                }
            }

            UtilitySectionPanel {
                title: root.tr("qml_licensing")
                subtitle: root.tr("qml_licensing_detail")

                Label {
                    text: root.tr("qml_mit_license_text")
                    color: colors.text
                    font.pixelSize: 13
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                Label {
                    text: root.tr("qml_third_party_license_text")
                    color: colors.muted
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                    Layout.fillWidth: true
                }

                GridLayout {
                    columns: helpPage.width < 640 ? 1 : 2
                    columnSpacing: 10
                    rowSpacing: 10
                    Layout.fillWidth: true

                    Repeater {
                        model: [
                            { label: root.tr("qml_project_licence"), url: "https://github.com/imadreamerboy/markitdown-gui/blob/main/LICENSE" },
                            { label: root.tr("qml_third_party_notices"), url: "https://github.com/imadreamerboy/markitdown-gui/blob/main/THIRD_PARTY_NOTICES.md" }
                        ]

                        delegate: AppButton {
                            text: modelData.label
                            iconName: "external-link"
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            Layout.fillWidth: true
                            onClicked: app.openExternalUrl(modelData.url)
                        }
                    }
                }
            }

            UtilitySectionPanel {
                title: root.tr("qml_diagnostics")
                subtitle: root.tr("qml_diagnostics_detail")

                GridLayout {
                    columns: helpPage.width < 840 ? 1 : 2
                    columnSpacing: 14
                    rowSpacing: 10
                    Layout.fillWidth: true

                    Repeater {
                        model: app.diagnosticReadinessItems

                        delegate: RowLayout {
                            spacing: 10
                            Layout.fillWidth: true

                            Label {
                                text: modelData.label
                                color: colors.text
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                Layout.preferredWidth: 112
                                elide: Text.ElideRight
                            }

                            Label {
                                text: modelData.status
                                color: modelData.severity === "ok"
                                    ? colors.success
                                    : modelData.severity === "warn"
                                    ? colors.warning
                                    : colors.muted
                                font.pixelSize: 12
                                font.weight: Font.DemiBold
                                Layout.preferredWidth: 112
                                elide: Text.ElideRight
                            }

                            Label {
                                text: modelData.detail
                                color: colors.muted
                                font.pixelSize: 12
                                wrapMode: Text.WordWrap
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                RowLayout {
                    spacing: 10
                    Layout.fillWidth: true

                    Label {
                        text: root.tr("qml_diagnostics_actions_detail")
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }

                    AppButton {
                        text: root.tr("qml_open_logs")
                        iconName: "external-link"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: app.openLogFolder()
                    }

                    AppButton {
                        text: root.tr("qml_copy_diagnostics")
                        iconName: "copy"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: app.copyDiagnostics()
                    }

                    AppButton {
                        text: root.tr("qml_export_bundle")
                        iconName: "save"
                        accentColor: colors.action
                        surfaceColor: colors.surfaceAlt
                        borderColor: colors.border
                        textColor: colors.text
                        onClicked: app.exportSupportBundle()
                    }
                }

                ColumnLayout {
                    visible: app.hasLastPackagedUpdateResult
                    spacing: 8
                    Layout.fillWidth: true

                    RowLayout {
                        spacing: 10
                        Layout.fillWidth: true

                        Label {
                            text: root.tr("qml_last_packaged_update")
                            color: colors.text
                            font.pixelSize: 12
                            font.weight: Font.DemiBold
                            Layout.fillWidth: true
                        }

                        AppButton {
                            text: root.tr("qml_open_backup_folder")
                            iconName: "external-link"
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            visible: app.hasLastPackagedUpdateBackupPath
                            onClicked: app.openLastPackagedUpdateBackup()
                        }

                        AppButton {
                            text: root.tr("clear_list_button")
                            iconName: "x"
                            accentColor: colors.action
                            surfaceColor: colors.surfaceAlt
                            borderColor: colors.border
                            textColor: colors.text
                            onClicked: app.clearLastPackagedUpdateResult()
                        }
                    }

                    Label {
                        text: app.lastPackagedUpdateResult
                        color: colors.muted
                        font.pixelSize: 12
                        wrapMode: Text.WordWrap
                        Layout.fillWidth: true
                    }
                }
            }

            UtilitySectionPanel {
                title: root.tr("shortcuts_title")
                subtitle: root.tr("qml_shortcuts_detail")

                GridLayout {
                    columns: helpPage.width < 760 ? 1 : 2
                    columnSpacing: 18
                    rowSpacing: 10
                    Layout.fillWidth: true

                    Repeater {
                        model: [
                            { key: "Ctrl+V", action: root.tr("reader_paste") },
                            { key: "Ctrl+O", action: root.tr("qml_shortcut_add_files") },
                            { key: "Ctrl+Shift+O", action: root.tr("qml_add_folder") },
                            { key: "Ctrl+B", action: root.tr("qml_shortcut_convert_queue") },
                            { key: "Ctrl+P", action: root.tr("qml_shortcut_pause_resume") },
                            { key: "Ctrl+S", action: root.tr("qml_shortcut_save_markdown") },
                            { key: "Ctrl+C", action: root.tr("qml_shortcut_copy_result") },
                            { key: "Ctrl+F", action: root.tr("workspace_search") },
                            { key: "Ctrl+E", action: root.tr("workspace_edit") },
                            { key: "Ctrl+Enter", action: root.tr("workspace_shortcut_apply") },
                            { key: "Space", action: root.tr("workspace_shortcut_include") },
                            { key: "Ctrl+Shift+C", action: root.tr("workspace_copy_selection") },
                            { key: "Ctrl+R", action: root.tr("qml_shortcut_retry_failed") },
                            { key: "Ctrl+L", action: root.tr("qml_shortcut_clear_queue") },
                            { key: "Ctrl+K", action: root.tr("qml_shortcut_open_help") },
                            { key: "Esc", action: root.tr("qml_shortcut_cancel_conversion") }
                        ]

                        delegate: RowLayout {
                            spacing: 10
                            Layout.fillWidth: true

                            Keycap {
                                text: Qt.platform.os === "osx" ? modelData.key.replace("Ctrl+", "⌘+") : modelData.key
                            }

                            Label {
                                text: modelData.action
                                color: colors.muted
                                font.pixelSize: 13
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }
                }
            }

            Item {
                height: 24
            }
        }
    }

    Rectangle {
        id: toast
        objectName: "notification"
        property string kind: "success"
        property string message: ""
        property bool showing: false

        visible: showing || opacity > 0
        opacity: showing ? 1 : 0
        width: Math.min(420, parent.width - 48, toastLabel.implicitWidth + 32)
        height: toastLabel.implicitHeight + 24
        radius: 10
        color: kind === "error" ? (dark ? "#3A1E22" : "#FFF2F0") : (dark ? "#153222" : "#EEF8F0")
        border.color: kind === "error" ? colors.danger : colors.success
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 24
        anchors.bottomMargin: root.pageIndex === 0 && app.hasQueue ? 84 : 24
        z: 20

        Behavior on opacity {
            NumberAnimation {
                duration: root.motionStandardDuration
                easing.type: Easing.OutCubic
            }
        }

        transform: Translate {
            y: toast.showing ? 0 : 8

            Behavior on y {
                NumberAnimation {
                    duration: root.motionStandardDuration
                    easing.type: Easing.OutCubic
                }
            }
        }

        Label {
            id: toastLabel
            anchors.fill: parent
            anchors.margins: 12
            text: toast.message
            textFormat: Text.PlainText
            color: toast.kind === "error" ? colors.danger : colors.success
            font.pixelSize: 13
            wrapMode: Text.Wrap
            verticalAlignment: Text.AlignVCenter
        }
        TapHandler { onTapped: toast.showing = false }
    }

    Timer {
        id: toastTimer
        interval: 3600
        onTriggered: toast.showing = false
    }
}
