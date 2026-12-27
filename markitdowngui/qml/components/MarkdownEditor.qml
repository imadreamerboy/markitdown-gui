import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Dialog {
    id: editor
    objectName: "markdownEditor"
    required property var root
    readonly property var colors: root.colors
    property string source: ""
    property string documentName: ""
    property string originalText: ""
    property string startingMarkdown: ""
    property string initialText: ""
    property bool confirming: false
    property bool closingWindow: false
    property bool showPreview: true
    readonly property bool dirty: draft.text !== initialText
    modal: true
    focus: true
    closePolicy: Popup.NoAutoClose
    width: Math.min(root.width - 44, 1340)
    height: Math.min(root.height - 44, 950)
    anchors.centerIn: parent
    padding: 18

    function begin() {
        if (app.selectedResultIndex < 0 || app.selectedResultFailed)
            return
        source = app.selectedSource
        documentName = app.selectedName
        originalText = app.originalMarkdown
        startingMarkdown = app.selectedMarkdown
        draft.text = startingMarkdown
        // TextEdit may normalise line endings on import.
        initialText = draft.text
        draft.cursorPosition = 0
        preview.document = app.selectedPreviewHtml
        confirming = false
        closingWindow = false
        open()
        draft.forceActiveFocus()
        Qt.callLater(alignPreview)
    }

    function alignPreview() {
        if (!editor.visible || !editor.showPreview)
            return
        const scrollRange = editScroll.contentHeight - editScroll.availableHeight
        const ratio = scrollRange > 0 ? editScroll.contentItem.contentY / scrollRange : 0
        const extent = Math.max(0, preview.contentHeight - preview.availableHeight)
        preview.contentItem.contentY = Math.max(0, Math.min(1, ratio)) * extent
    }

    function requestWindowClose() {
        closingWindow = true
        if (!confirming)
            requestCancel()
    }

    function requestCancel() {
        if (confirming) {
            confirming = false
            closingWindow = false
            draft.forceActiveFocus()
        } else if (dirty) {
            confirming = true
            keepEditing.forceActiveFocus()
        } else {
            reject()
        }
    }

    function apply() {
        if (!confirming && dirty && app.applyMarkdownEdit(source, draft.text, startingMarkdown))
            accept()
    }

    onClosed: {
        debounce.stop()
        documentName = ""
        originalText = ""
        startingMarkdown = ""
        initialText = ""
        draft.clear()
        preview.document = ""
        source = ""
        if (closingWindow) {
            closingWindow = false
            // Resume the normal unsaved-results check outside the close event.
            Qt.callLater(root.close)
        }
    }

    Shortcut { sequence: "Esc"; enabled: editor.visible; onActivated: editor.requestCancel() }
    Shortcut { sequence: "Ctrl+Return"; enabled: editor.visible; onActivated: editor.apply() }
    Timer {
        id: debounce
        interval: 180
        onTriggered: {
            if (editor.visible && editor.showPreview) {
                preview.document = app.previewMarkdown(draft.text, editor.source)
                Qt.callLater(editor.alignPreview)
            }
        }
    }

    background: Rectangle {
        radius: 12
        color: colors.surface
        border.color: colors.border
    }

    contentItem: ColumnLayout {
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Label {
                text: editor.documentName
                textFormat: Text.PlainText
                color: colors.text
                font.pixelSize: 18
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                elide: Text.ElideMiddle
            }
            AppButton {
                text: editor.showPreview ? root.tr("workspace_hide_preview") : root.tr("workspace_show_preview")
                iconName: "panel-right"
                subtle: true
                onClicked: {
                    editor.showPreview = !editor.showPreview
                    if (editor.showPreview)
                        debounce.restart()
                }
            }
        }

        Rectangle {
            color: colors.document
            border.color: colors.border
            radius: 8
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumWidth: 0
            Layout.minimumHeight: 0

            RowLayout {
                anchors.fill: parent
                anchors.margins: 2
                spacing: 0
                ScrollView {
                    id: editScroll
                    objectName: "editorScroll"
                    clip: true
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0
                    Layout.minimumHeight: 0
                    contentWidth: availableWidth
                    Connections {
                        target: editScroll.contentItem
                        function onContentYChanged() { editor.alignPreview() }
                    }
                    TextArea {
                        id: draft
                        objectName: "editDraft"
                        textFormat: TextEdit.PlainText
                        font.family: root.monoFont
                        font.pixelSize: 14
                        color: colors.text
                        selectedTextColor: colors.onAction
                        selectionColor: colors.action
                        padding: 18
                        selectByMouse: true
                        wrapMode: TextEdit.Wrap
                        background: null
                        Accessible.name: root.tr("workspace_edit_markdown")
                        onTextChanged: {
                            if (editor.visible && editor.showPreview)
                                debounce.restart()
                        }
                    }
                }
                Rectangle {
                    visible: editor.showPreview
                    Layout.fillHeight: true
                    width: 1
                    color: colors.border
                }
                DocumentView {
                    id: preview
                    objectName: "editPreview"
                    root: editor.root
                    visible: editor.showPreview
                    rendered: true
                    followEditor: true
                    document: ""
                    inset: 20
                    Layout.fillWidth: true
                    Layout.preferredWidth: 1
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0
                    Layout.minimumHeight: 0
                }
            }
        }

        RowLayout {
            visible: !editor.confirming
            Layout.fillWidth: true
            spacing: 8
            AppButton {
                objectName: "restoreOriginal"
                enabled: draft.text !== editor.originalText
                text: root.tr("workspace_restore")
                iconName: "rotate-ccw"
                subtle: true
                onClicked: {
                    draft.text = editor.originalText
                    draft.cursorPosition = 0
                    draft.forceActiveFocus()
                }
            }
            Label {
                text: root.tr("workspace_draft_detail")
                color: colors.muted
                font.pixelSize: 12
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
                Layout.minimumWidth: 0
            }
            AppButton {
                objectName: "cancelEdit"
                text: root.tr("qml_cancel")
                onClicked: editor.requestCancel()
            }
            AppButton {
                objectName: "applyEdit"
                text: root.tr("workspace_apply")
                enabled: editor.dirty
                primary: true
                onClicked: editor.apply()
            }
        }
        RowLayout {
            visible: editor.confirming
            Layout.fillWidth: true
            spacing: 10
            Label {
                text: root.tr("workspace_discard_edit")
                color: colors.text
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
            AppButton {
                id: keepEditing
                objectName: "keepEditing"
                text: root.tr("workspace_keep_editing")
                onClicked: editor.requestCancel()
            }
            AppButton {
                objectName: "discardEdit"
                text: root.tr("workspace_discard")
                primary: true
                accentColor: colors.danger
                onClicked: editor.reject()
            }
        }
    }
}
