import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: panel
    objectName: "pageReview"
    required property var root
    readonly property var colors: root.colors
    readonly property var review: app.reader
    property string original: ""
    property string candidate: ""
    property string provider: ""
    property string source: ""
    property string name: ""
    property bool editing: false
    property bool zoom: false
    readonly property bool dirty: draft.text !== candidate
    readonly property bool pending: draft.text !== original
    readonly property bool locked: review.busy || dirty

    anchors.centerIn: parent
    width: root.width - 32
    height: root.height - 32
    padding: 1
    modal: true
    focus: true
    closePolicy: Popup.NoAutoClose

    function label(id) {
        if (id === "vision") return "Apple Vision"
        if (id === "docling") return "Granite Docling"
        if (id === "local") return "Tesseract"
        return root.tr("reader_embedded")
    }
    function begin() {
        source = app.selectedSource
        name = app.selectedName
        editing = false
        if (review.begin()) open()
    }
    function finish() {
        if (!locked) close()
    }
    onClosed: {
        review.end()
        draft.text = ""
        source = ""
        original = ""
        candidate = ""
    }
    Connections {
        target: panel.review
        function onLoaded(text, reader) {
            pageNumber.text = String(panel.review.index + 1)
            draft.text = text
            panel.candidate = draft.text
            panel.provider = reader
            panel.original = panel.review.currentText
            draft.cursorPosition = 0
            panel.zoom = false
            scanArea.contentItem.contentX = 0
            scanArea.contentItem.contentY = 0
        }
    }
    Shortcut {
        sequence: "Escape"
        enabled: panel.visible && !panel.locked && !pageNumber.activeFocus && !installConfirm.visible
        onActivated: panel.finish()
    }
    Shortcut {
        sequence: "Ctrl+G"
        enabled: panel.visible && pageNumber.visible && !panel.locked && !installConfirm.visible
        onActivated: {
            pageNumber.forceActiveFocus()
            pageNumber.selectAll()
        }
    }
    Shortcut {
        sequence: "Left"
        enabled: panel.visible && !panel.locked && !panel.editing && !pageNumber.activeFocus && !installConfirm.visible
        onActivated: review.go(review.index - 1)
    }
    Shortcut {
        sequence: "Right"
        enabled: panel.visible && !panel.locked && !panel.editing && !pageNumber.activeFocus && !installConfirm.visible
        onActivated: review.go(review.index + 1)
    }
    Shortcut {
        sequence: "Ctrl+Return"
        enabled: panel.visible && panel.pending && !review.busy && !installConfirm.visible
        onActivated: review.apply(draft.text, panel.provider)
    }

    component Caption: Label {
        color: colors.muted
        font.pixelSize: 13
        textFormat: Text.PlainText
        elide: Text.ElideRight
    }
    component Line: Rectangle {
        Layout.fillWidth: true
        height: 1
        color: colors.border
    }
    component ReaderButton: AppButton {
        required property string readerId
        objectName: "read_" + readerId
        text: panel.label(readerId)
        primary: panel.provider === readerId
        primaryTextColor: colors.text
        accentColor: colors.actionSoft
        focusColor: colors.action
        enabled: !panel.locked && review.image.length > 0
        iconName: review.currentReader === readerId ? "check" : ""
        leftPadding: root.compactLayout ? 7 : 12
        onClicked: review.run(readerId)
    }

    background: Rectangle { color: colors.surface; radius: 12; border.color: colors.border }
    contentItem: ColumnLayout {
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 18
            Layout.rightMargin: 14
            Layout.minimumHeight: 62
            spacing: 10
            FileBadge { source: panel.source; dark: root.dark }
            Caption {
                Layout.preferredWidth: 0
                text: panel.name
                color: colors.text
                font.pixelSize: 16
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                Layout.minimumWidth: 0
            }
            AppButton {
                objectName: "previousPage"
                visible: review.count > 1
                iconName: "chevron-left"
                Accessible.name: root.tr("reader_previous")
                enabled: !panel.locked && review.index > 0
                onClicked: review.go(review.index - 1)
            }
            AppTextField {
                id: pageNumber
                objectName: "reviewPageNumber"
                visible: review.count > 1
                enabled: !panel.locked
                Layout.preferredWidth: Math.max(42, 18 + String(review.count).length * 9)
                implicitHeight: 32
                leftPadding: 6
                rightPadding: 6
                textColor: colors.text
                surfaceColor: colors.input
                borderColor: colors.border
                accentColor: colors.action
                horizontalAlignment: TextInput.AlignHCenter
                inputMethodHints: Qt.ImhDigitsOnly
                validator: IntValidator { bottom: 1; top: Math.max(1, review.count) }
                Accessible.name: root.tr("reader_page").replace("{n}", review.index + 1).replace("{count}", review.count)
                onActiveFocusChanged: {
                    if (activeFocus) selectAll()
                    else text = String(review.index + 1)
                }
                onAccepted: {
                    const target = Number(text) - 1
                    if (target !== review.index) review.go(target)
                    focus = false
                }
                Keys.onEscapePressed: focus = false
            }
            Caption {
                visible: review.count > 1
                text: "/ " + review.count
                color: colors.text
                font.weight: Font.DemiBold
            }
            AppButton {
                objectName: "nextPage"
                visible: review.count > 1
                iconName: "chevron-right"
                Accessible.name: root.tr("reader_next")
                enabled: !panel.locked && review.index + 1 < review.count
                onClicked: review.go(review.index + 1)
            }
            Item { Layout.fillWidth: true; Layout.preferredWidth: 0 }
            AppButton {
                visible: review.busy
                text: root.tr("qml_cancel")
                onClicked: review.cancel()
            }
            AppButton {
                visible: !review.busy
                objectName: "finishReview"
                text: root.tr("reader_done")
                enabled: !panel.locked
                onClicked: panel.finish()
            }
        }
        Line {}
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            spacing: 0
            ColumnLayout {
                Layout.fillWidth: true
                Layout.preferredWidth: panel.width * 0.44
                Layout.maximumWidth: panel.width * 0.44
                Layout.fillHeight: true
                spacing: 0
                RowLayout {
                    Layout.minimumHeight: 50
                    Layout.leftMargin: 18
                    Layout.rightMargin: 12
                    Caption {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        text: root.tr("reader_original")
                        font.weight: Font.DemiBold
                        color: colors.text
                    }
                    AppButton {
                        objectName: "zoomPage"
                        text: root.tr(panel.zoom ? "reader_fit" : "reader_zoom")
                        iconName: "search"
                        subtle: true
                        enabled: review.image.length > 0
                        onClicked: panel.zoom = !panel.zoom
                    }
                }
                Line {}
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumHeight: 0
                    color: colors.surfaceAlt
                    ScrollView {
                        id: scanArea
                        anchors.fill: parent
                        clip: true
                        contentWidth: availableWidth * (panel.zoom ? 2 : 1)
                        contentHeight: panel.zoom ? Math.max(availableHeight, scan.paintedHeight + 32) : availableHeight
                        Image {
                            id: scan
                            objectName: "pageImage"
                            x: 16
                            width: scanArea.contentWidth - 32
                            height: panel.zoom && sourceSize.width > 0
                                ? width * sourceSize.height / sourceSize.width : scanArea.availableHeight - 32
                            y: Math.max(16, (scanArea.availableHeight - height) / 2)
                            source: review.image
                            fillMode: Image.PreserveAspectFit
                            cache: false
                            asynchronous: true
                            mipmap: true
                            TapHandler { onTapped: panel.zoom = !panel.zoom }
                        }
                    }
                }
            }
            Rectangle { width: 1; Layout.fillHeight: true; color: colors.border }
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                // Reserve the reader buttons' natural width before sizing the scan.
                Layout.minimumWidth: readerTools.implicitWidth + readerTools.Layout.leftMargin + readerTools.Layout.rightMargin
                Layout.preferredWidth: 0
                spacing: 0
                RowLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.minimumHeight: 50
                    Layout.leftMargin: 16
                    Layout.rightMargin: 12
                    Caption {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.preferredWidth: 0
                        text: panel.label(panel.provider)
                        font.weight: Font.DemiBold
                        color: colors.text
                    }
                    AppButton {
                        text: root.tr("home_rendered_view_button")
                        subtle: panel.editing
                        onClicked: panel.editing = false
                    }
                    AppButton {
                        objectName: "editPage"
                        text: root.tr("workspace_edit")
                        iconName: "edit"
                        subtle: !panel.editing
                        onClicked: { panel.editing = true; draft.forceActiveFocus() }
                    }
                }
                Line {}
                RowLayout {
                    id: readerTools
                    Layout.leftMargin: 12
                    Layout.rightMargin: 10
                    Layout.minimumHeight: 53
                    spacing: 6
                    ReaderButton { readerId: "local" }
                    ReaderButton { readerId: "vision"; visible: review.visionAvailable }
                    ReaderButton { readerId: "docling"; visible: review.doclingReady }
                    AppButton {
                        objectName: "installFromReview"
                        text: root.tr("reader_download")
                        leftPadding: 8
                        visible: review.doclingSupported && !review.doclingReady
                        enabled: !panel.locked
                        onClicked: installConfirm.open()
                    }
                }
                Line {}
                Item {
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    Layout.minimumHeight: 0
                    Layout.minimumWidth: 0
                    DocumentView {
                        id: reviewPreview
                        objectName: "reviewPreview"
                        root: panel.root
                        anchors.fill: parent
                        visible: !panel.editing
                        document: panel.visible && !panel.editing ? app.previewMarkdown(draft.text, panel.source) : ""
                        inset: root.compactLayout ? 16 : 24
                    }
                    ScrollView {
                        anchors.fill: parent
                        visible: panel.editing
                        clip: true
                        ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                        TextArea {
                            id: draft
                            objectName: "pageDraft"
                            textFormat: TextEdit.PlainText
                            Accessible.name: root.tr("home_raw_view_button")
                            font.family: root.monoFont
                            font.pixelSize: 14
                            color: colors.text
                            background: Rectangle { color: colors.input }
                            wrapMode: TextEdit.Wrap
                            padding: 18
                            readOnly: review.busy
                            selectByMouse: true
                        }
                    }
                }
                Line {}
                RowLayout {
                    readonly property bool offerColumns: review.hasColumns && review.image.length > 0
                        && !panel.locked && !panel.pending && review.message.length === 0
                    visible: review.message.length > 0 || offerColumns
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.margins: 12
                    Caption {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        Layout.preferredWidth: 0
                        text: parent.offerColumns ? root.tr("reader_column_question") : review.message
                        color: review.failed ? colors.danger : colors.muted
                        wrapMode: Text.Wrap
                        maximumLineCount: 4
                    }
                    AppButton {
                        objectName: "previewColumns"
                        visible: parent.offerColumns
                        text: root.tr("reader_column_preview")
                        subtle: true
                        onClicked: review.previewColumns()
                    }
                    AppButton {
                        objectName: "showChangedValue"
                        readonly property int hit: reviewPreview.uniquePosition(review.changedValue)
                        visible: hit >= 0 && !panel.editing && !panel.dirty
                        text: root.tr("reader_show_value")
                        iconName: "search"
                        subtle: true
                        onClicked: reviewPreview.reveal(hit, review.changedValue.length)
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: 14
                    Layout.rightMargin: 12
                    Layout.minimumHeight: 62
                    spacing: 6
                    Caption {
                        text: root.tr("reader_using").replace("{reader}", panel.label(review.currentReader))
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        wrapMode: Text.WordWrap
                        maximumLineCount: 2
                    }
                    AppButton {
                        objectName: "resetPage"
                        visible: panel.pending || panel.dirty || panel.provider !== review.currentReader
                        text: root.tr("reader_revert")
                        enabled: !review.busy
                        onClicked: review.resetDraft()
                    }
                    AppButton {
                        objectName: "undoPage"
                        visible: !panel.pending && review.canUndo && !panel.dirty
                        text: root.tr("reader_undo")
                        iconName: "rotate-ccw"
                        enabled: !review.busy
                        onClicked: review.undo()
                    }
                    AppButton {
                        objectName: "applyPage"
                        visible: panel.pending
                        text: root.tr("reader_apply").replace("{n}", review.index + 1)
                        primary: true
                        enabled: !review.busy && (draft.text.trim().length > 0 || review.count > 1)
                        onClicked: review.apply(draft.text, panel.provider)
                    }
                }
            }
        }
    }
    Dialog {
        id: installConfirm
        modal: true
        anchors.centerIn: parent
        width: Math.min(430, panel.width - 48)
        title: "Granite Docling V2 500M"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            text: root.tr("reader_install_detail")
            wrapMode: Text.WordWrap
        }
        onAccepted: review.run("install")
    }
}
