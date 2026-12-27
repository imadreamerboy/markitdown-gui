import QtQuick
import QtQuick.Controls

ScrollView {
    id: view
    required property var root
    required property string document
    property string query: ""
    property bool rendered: true
    property bool followEditor: false
    property int inset: root.compactLayout ? 20 : 32
    property string accessibleName: root.tr("qml_markdown_preview")
    readonly property var colors: root.colors
    property int minimumPageWidth: 0
    property var matches: []
    property int matchIndex: -1
    clip: true
    implicitWidth: 0
    implicitHeight: 0
    contentWidth: Math.max(availableWidth, minimumPageWidth)
    contentHeight: Math.ceil(textArea.contentHeight + textArea.topPadding + textArea.bottomPadding)
    ScrollBar.horizontal.policy: ScrollBar.AsNeeded

    function locateMatch(forward, restart) {
        const needle = query.trim()
        if (restart) {
            matches = needle.length && textArea.length
                ? app.filteredResults.matchOffsets(textArea.getText(0, textArea.length)) : []
        }
        view.contentItem.contentX = 0
        if (!matches.length) {
            matchIndex = -1
            textArea.deselect()
            view.contentItem.contentY = 0
            return
        }
        matchIndex = restart ? 0 : (matchIndex + (forward ? 1 : -1) + matches.length) % matches.length
        reveal(matches[matchIndex], needle.length)
    }

    function uniquePosition(value) {
        if (!value || !textArea.length) return -1
        const plain = textArea.getText(0, textArea.length).replace(/−/g, "-")
        const needle = value.replace(/−/g, "-")
        const hit = plain.indexOf(needle)
        return hit === plain.lastIndexOf(needle) ? hit : -1
    }

    function reveal(hit, length) {
        view.contentItem.contentX = 0
        textArea.select(hit, hit + length)
        const bounds = textArea.positionToRectangle(hit)
        view.contentItem.contentY = Math.max(0, Math.min(
            view.contentHeight - view.availableHeight, bounds.y - view.availableHeight * 0.32))
        if (bounds.x > view.availableWidth - view.inset)
            view.contentItem.contentX = Math.min(view.contentWidth - view.availableWidth,
                Math.max(0, bounds.x - view.inset))
    }

    function growPage() {
        // Qt clips glyphs outside a TextEdit, even when a wider table draws
        // its borders. Grow the edit itself after Qt has laid out the document.
        const measured = Math.ceil(textArea.contentWidth + textArea.leftPadding + textArea.rightPadding)
        if (rendered && measured > contentWidth + 1)
            minimumPageWidth = measured
    }

    function resetPosition() {
        minimumPageWidth = 0
        growPage()
        if (!followEditor)
            locateMatch(true, true)
    }

    onAvailableWidthChanged: {
        // A table's intrinsic width can stay constant across a window resize.
        // In that case the TextEdit emits no contentWidthChanged signal.
        minimumPageWidth = 0
        Qt.callLater(view.growPage)
    }
    onQueryChanged: Qt.callLater(resetPosition)
    onDocumentChanged: Qt.callLater(resetPosition)

    TextEdit {
        id: textArea
        objectName: view.objectName + "Text"
        width: view.contentWidth
        onContentWidthChanged: Qt.callLater(view.growPage)
        readOnly: true
        selectByMouse: true
        persistentSelection: true
        text: view.document
        textFormat: view.rendered ? TextEdit.RichText : TextEdit.PlainText
        font.family: view.rendered ? root.font.family : root.monoFont
        font.pixelSize: view.rendered ? 15 : 13
        color: colors.text
        selectionColor: colors.action
        selectedTextColor: colors.onAction
        wrapMode: view.rendered ? TextEdit.WordWrap : TextEdit.Wrap
        leftPadding: Math.max(view.inset, (view.availableWidth - 790) / 2)
        rightPadding: leftPadding
        topPadding: view.inset * 0.7
        bottomPadding: view.inset
        Accessible.name: view.accessibleName
    }
}
