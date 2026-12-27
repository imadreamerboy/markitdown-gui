import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: sidebar
    required property var root
    readonly property var colors: root.colors
    readonly property bool searching: app.resultQuery.trim().length > 0
    spacing: 0

    function focusSearch() {
        search.forceActiveFocus()
        search.selectAll()
    }

    function searchNow() {
        delay.stop()
        app.setResultQuery(search.text)
    }

    component ExportCheck: CheckBox {
        id: box
        padding: 0
        spacing: 8
        implicitHeight: 34
        hoverEnabled: true

        indicator: Rectangle {
            implicitWidth: 17
            implicitHeight: 17
            x: box.text.length ? 0 : (box.width - width) / 2
            y: (box.height - height) / 2
            radius: 4
            border.width: box.visualFocus ? 2 : 1
            color: box.checkState !== Qt.Unchecked ? colors.action : colors.document
            border.color: box.visualFocus ? colors.text
                : box.hovered || box.checked ? colors.action : colors.subtle
            Icon {
                anchors.centerIn: parent
                visible: box.checkState !== Qt.Unchecked
                name: box.checkState === Qt.PartiallyChecked ? "minus" : "check"
                size: 14
                color: colors.onAction
            }
        }
        contentItem: Label {
            leftPadding: box.indicator.width + (box.text.length ? box.spacing : 0)
            text: box.text
            color: colors.muted
            font.pixelSize: 12
            font.weight: Font.Medium
            verticalAlignment: Text.AlignVCenter
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
    }

    Timer {
        id: delay
        interval: 100
        onTriggered: sidebar.searchNow()
    }

    AppTextField {
        id: search
        objectName: "resultSearch"
        text: app.resultQuery
        placeholderText: root.tr("workspace_search")
        leftPadding: 34
        rightPadding: clearButton.visible ? 34 : 8
        surfaceColor: colors.input
        textColor: colors.text
        borderColor: colors.border
        placeholderColor: colors.subtle
        accentColor: colors.action
        Accessible.name: placeholderText
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        Layout.topMargin: 13
        Layout.leftMargin: 13
        Layout.rightMargin: 13
        onTextEdited: delay.restart()
        onAccepted: {
            sidebar.searchNow()
            results.forceActiveFocus()
        }
        Keys.onEscapePressed: {
            clear()
            sidebar.searchNow()
            results.forceActiveFocus()
        }
        Keys.onDownPressed: {
            sidebar.searchNow()
            results.forceActiveFocus()
        }

        Icon {
            anchors.left: parent.left
            anchors.leftMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            name: "search"
            size: 16
            color: colors.muted
        }
        AppButton {
            id: clearButton
            objectName: "clearSearch"
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            visible: search.text.length > 0
            iconName: "x"
            iconSize: 14
            subtle: true
            Accessible.name: root.tr("workspace_clear_search")
            onClicked: {
                search.clear()
                sidebar.searchNow()
                search.forceActiveFocus()
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.leftMargin: 15
        Layout.rightMargin: 8
        Layout.minimumHeight: 44
        spacing: 4

        ExportCheck {
            objectName: "selectAllResults"
            visible: !sidebar.searching && !app.failedOnly
            enabled: app.hasSuccessfulResults
            text: root.tr("workspace_select_all")
            checkState: !app.exportCount ? Qt.Unchecked
                : app.exportCount === app.successfulResultCount ? Qt.Checked : Qt.PartiallyChecked
            nextCheckState: function() {
                return checkState === Qt.Checked ? Qt.Unchecked : Qt.Checked
            }
            onClicked: app.includeAllResults(checked)
        }

        Label {
            visible: sidebar.searching || app.failedOnly
            text: root.tr("workspace_matches").replace("{count}", results.count)
            color: colors.muted
            font.pixelSize: 12
        }
        Item { Layout.fillWidth: true }
        AppButton {
            objectName: "onlyMatches"
            visible: sidebar.searching && !app.failedOnly
            enabled: app.hasSuccessfulMatches
            text: root.tr("workspace_only_matches")
            Accessible.description: root.tr("workspace_match_scope")
            leftPadding: 8
            subtle: true
            onClicked: {
                sidebar.searchNow()
                app.includeOnlyMatches()
                results.forceActiveFocus()
            }
        }
        AppButton {
            objectName: "failureFilter"
            visible: app.hasFailedResults && (!sidebar.searching || app.failedOnly)
            text: app.failedOnly ? root.tr("workspace_show_all")
                : root.tr("workspace_failed_count").replace("{count}", app.failedResultCount)
            leftPadding: 8
            subtle: true
            textColor: app.failedOnly ? colors.text : colors.danger
            onClicked: app.setFailedOnly(!app.failedOnly)
        }
    }

    Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }

    ListView {
        id: results
        objectName: "reviewList"
        model: app.filteredResults
        clip: true
        currentIndex: app.visibleResultIndex
        function revealSelection() {
            if (currentIndex >= 0 && height > 0) {
                forceLayout()
                positionViewAtIndex(currentIndex, ListView.Contain)
            }
        }
        Component.onCompleted: Qt.callLater(revealSelection)
        onCurrentIndexChanged: Qt.callLater(revealSelection)
        onHeightChanged: Qt.callLater(revealSelection)
        keyNavigationEnabled: false
        activeFocusOnTab: true
        highlightMoveDuration: 0
        highlightResizeDuration: 0
        reuseItems: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: 0
        Layout.minimumWidth: 0
        ScrollBar.vertical: ScrollBar {}
        Keys.onUpPressed: app.selectVisibleResult(Math.max(0, currentIndex - 1))
        Keys.onDownPressed: app.selectVisibleResult(Math.min(count - 1, currentIndex + 1))
        Keys.onSpacePressed: {
            if (currentItem && !currentItem.failed)
                app.setResultIncluded(currentItem.resultIndex, !currentItem.included)
        }
        Keys.onPressed: event => {
            if (event.key === Qt.Key_Home || event.key === Qt.Key_End) {
                app.selectVisibleResult(event.key === Qt.Key_Home ? 0 : count - 1)
                event.accepted = true
            }
        }

        delegate: Item {
            id: row
            required property int resultIndex
            required property string name
            required property string source
            required property string backend
            required property string backendKey
            required property bool failed
            required property int wordCount
            required property var reviewHint
            readonly property string notice: reviewHint.key
                ? root.tr(reviewHint.key).replace("{page}", reviewHint.page) : ""
            required property bool edited
            required property bool included
            required property bool saved
            required property string excerpt
            readonly property bool selected: resultIndex === app.selectedResultIndex
            objectName: "reviewRow" + resultIndex
            width: results.width
            height: root.compactLayout ? 54 : 60
            Accessible.role: Accessible.ListItem
            Accessible.selected: selected
            Accessible.name: failed
                ? root.tr("qml_failed_conversion_accessible").replace("{name}", name)
                : root.tr("qml_converted_words_accessible").replace("{name}", name).replace("{count}", wordCount)
                    + (notice ? " · " + notice : "")
            Accessible.onPressAction: app.selectResult(resultIndex)

            Rectangle {
                anchors.fill: parent
                color: row.selected ? colors.actionSoft : hover.hovered ? colors.surfaceAlt : "transparent"
                border.color: row.selected && results.activeFocus ? colors.action : "transparent"
            }
            Rectangle {
                visible: row.selected
                width: 3
                height: parent.height
                color: colors.action
            }

            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            MouseArea {
                anchors.fill: parent
                onClicked: {
                    app.selectResult(row.resultIndex)
                    results.forceActiveFocus()
                }
            }

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 7
                anchors.rightMargin: 14
                spacing: 4
                Item {
                    Layout.preferredWidth: 34
                    Layout.fillHeight: true
                    ExportCheck {
                        objectName: "exportCheck" + row.resultIndex
                        anchors.centerIn: parent
                        width: 34
                        visible: !row.failed
                        checked: row.included
                        Accessible.name: root.tr("workspace_include").replace("{name}", row.name)
                        onClicked: app.setResultIncluded(row.resultIndex, checked)
                    }
                    Icon {
                        anchors.centerIn: parent
                        visible: row.failed
                        name: "file-x"
                        color: colors.danger
                        size: 17
                    }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    spacing: 4
                    Label {
                        text: row.name
                        textFormat: Text.PlainText
                        font.pixelSize: 13
                        font.weight: row.selected ? Font.DemiBold : Font.Medium
                        color: colors.text
                        elide: Text.ElideMiddle
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        ToolTip.visible: hover.hovered && truncated
                        ToolTip.delay: 550
                        ToolTip.text: row.source
                    }
                    Label {
                        text: row.failed ? root.tr("qml_failed")
                            : row.excerpt || row.notice || ((row.saved ? root.tr("workspace_saved") + "  ·  " : "")
                                + (row.edited ? root.tr("workspace_edited")
                                    : row.backendKey ? root.tr(row.backendKey) : row.backend)
                                + "  ·  " + root.tr("qml_word_count").replace("{count}", row.wordCount))
                        textFormat: Text.PlainText
                        color: row.failed ? colors.danger : colors.muted
                        font.pixelSize: 12
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                    }
                }
            }
        }
    }

    Rectangle { visible: app.hasFailedResults; Layout.fillWidth: true; height: 1; color: colors.border }
    AppButton {
        objectName: "retryFailures"
        visible: app.hasFailedResults
        enabled: !app.converting
        text: root.tr("qml_retry_failed") + " (" + app.failedResultCount + ")"
        iconName: "rotate-ccw"
        textColor: colors.danger
        subtle: true
        Layout.fillWidth: true
        Layout.margins: 6
        onClicked: app.retryFailedResults()
    }
}
