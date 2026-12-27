import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: pane
    required property var root
    readonly property var colors: root.colors
    readonly property bool hasCurrent: app.selectedResultIndex >= 0
    readonly property bool checkedAll: app.exportCount === app.successfulResultCount
    readonly property bool canExport: app.exportCount > 0
    signal copyCurrent()
    signal copyChecked()
    signal editCurrent()
    signal reviewPages()
    property bool showSearch: false
    signal saveChecked()
    signal saveFolder()
    spacing: root.compactLayout ? 10 : 14

    Shortcut {
        sequences: [StandardKey.Find]
        enabled: root.pageIndex === 0 && root.reviewing && !root.dialogVisible
        onActivated: { pane.showSearch = true; sidebar.focusSearch() }
    }
    Shortcut {
        sequences: [StandardKey.FindNext]
        enabled: root.pageIndex === 0 && root.reviewing && !root.dialogVisible && sidebar.searching
        onActivated: preview.locateMatch(true, false)
    }
    Shortcut {
        sequences: [StandardKey.FindPrevious]
        enabled: root.pageIndex === 0 && root.reviewing && !root.dialogVisible && sidebar.searching
        onActivated: preview.locateMatch(false, false)
    }

    Rectangle {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumWidth: 0
        Layout.minimumHeight: 0
        color: colors.document
        border.color: colors.border
        radius: 11

        RowLayout {
            anchors.fill: parent
            anchors.margins: 1
            spacing: 0

            ReviewList {
                id: sidebar
                visible: app.resultCount > 1 || app.hasFailedResults || pane.showSearch
                    || sidebar.searching || app.exportCount === 0
                root: pane.root
                readonly property int sidebarWidth: Math.min(364, Math.max(256, pane.width * 0.286))
                Layout.minimumWidth: sidebarWidth
                Layout.maximumWidth: sidebarWidth
                Layout.fillHeight: true
            }

            Rectangle { visible: sidebar.visible; Layout.fillHeight: true; width: 1; color: colors.border }

            ColumnLayout {
                visible: pane.hasCurrent
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.minimumWidth: 0
                Layout.minimumHeight: 0
                spacing: 0

                RowLayout {
                    Layout.fillWidth: true
                    Layout.minimumHeight: 64
                    Layout.leftMargin: root.compactLayout ? 16 : 24
                    Layout.rightMargin: 14
                    spacing: 10
                    FileBadge {
                        source: app.selectedSource
                        dark: root.dark
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 3
                        Label {
                            objectName: "currentDocument"
                            text: app.selectedName
                            textFormat: Text.PlainText
                            color: colors.text
                            font.pixelSize: 15
                            font.weight: Font.DemiBold
                            elide: Text.ElideMiddle
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                        }
                        Label {
                            text: app.selectedDetail
                            textFormat: Text.PlainText
                            visible: text !== app.selectedName
                            color: colors.muted
                            font.pixelSize: 12
                            elide: Text.ElideMiddle
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                        }
                    }
                    AppButton {
                        objectName: "singleSearch"
                        visible: app.resultCount === 1 && !app.hasFailedResults
                        iconName: "search"
                        subtle: true
                        Accessible.name: root.tr("workspace_search")
                        onClicked: {
                            pane.showSearch = !sidebar.visible
                            app.setResultQuery("")
                            if (pane.showSearch) sidebar.focusSearch()
                        }
                    }
                    AppButton {
                        objectName: "reviewPagesButton"
                        visible: app.canReviewPages && !app.converting
                        enabled: !app.reader.busy
                        text: root.tr("reader_review")
                        iconName: "panel-right"
                        onClicked: pane.reviewPages()
                    }
                    AppButton {
                        objectName: "editMarkdownButton"
                        visible: !app.selectedResultFailed
                        text: root.tr("workspace_edit")
                        iconName: "edit"
                        subtle: true
                        onClicked: pane.editCurrent()
                    }
                    AppButton {
                        objectName: "copyDocumentButton"
                        text: app.selectedResultFailed ? root.tr("qml_copy_details") : root.tr("workspace_copy")
                        iconName: "copy"
                        Accessible.description: root.tr("workspace_copy_current")
                        onClicked: pane.copyCurrent()
                    }
                    AppButton {
                        objectName: "saveSingleDocument"
                        visible: !sidebar.visible && !app.converting
                        text: root.tr("save_button")
                        iconName: "save"
                        primary: true
                        enabled: pane.canExport
                        onClicked: pane.saveChecked()
                    }
                }
                Rectangle { Layout.fillWidth: true; height: 1; color: colors.border }

                RowLayout {
                    Layout.fillWidth: true
                    Layout.leftMargin: preview.inset - 7
                    Layout.rightMargin: 12
                    Layout.minimumHeight: 48
                    spacing: 2

                    component ModeTab: AppButton {
                        required property string mode
                        readonly property bool active: app.previewMode === mode
                        visible: !app.selectedResultFailed
                        subtle: !active
                        primary: active
                        primaryTextColor: colors.text
                        accentColor: colors.actionSoft
                        focusColor: colors.action
                        textColor: colors.muted
                        leftPadding: 10
                        implicitHeight: 30
                        Accessible.description: active ? root.tr("qml_selected") : ""
                        onClicked: app.setPreviewMode(mode)
                    }

                    ModeTab { objectName: "renderedTab"; mode: "rendered"; text: root.tr("home_rendered_view_button") }
                    ModeTab { objectName: "rawTab"; mode: "raw"; text: root.tr("home_raw_view_button") }
                    Label {
                        visible: app.selectedResultFailed
                        text: root.tr("qml_input_conversion_failed")
                        font.pixelSize: 14
                        font.weight: Font.DemiBold
                        color: colors.danger
                        Layout.leftMargin: 7
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        elide: Text.ElideRight
                    }
                    Item { Layout.fillWidth: true }
                    Label {
                        visible: app.selectedEdited && (!sidebar.searching || !root.compactLayout)
                        text: root.tr("workspace_edited")
                        font.pixelSize: 12
                        color: colors.muted
                        Layout.rightMargin: 12
                    }
                    Label {
                        objectName: "matchPosition"
                        visible: sidebar.searching && preview.activeView.matches.length > 0
                        text: (preview.activeView.matchIndex + 1) + " / " + preview.activeView.matches.length
                        Accessible.name: root.tr("workspace_match_number")
                            .replace("{index}", preview.activeView.matchIndex + 1)
                            .replace("{total}", preview.activeView.matches.length)
                        color: colors.muted
                        font.pixelSize: 12
                        Layout.rightMargin: 5
                    }
                    AppButton {
                        objectName: "previousMatch"
                        visible: sidebar.searching && preview.activeView.matches.length > 1
                        subtle: true
                        iconName: "chevron-left"
                        Accessible.name: root.tr("workspace_previous_match")
                        onClicked: preview.locateMatch(false, false)
                    }
                    AppButton {
                        objectName: "nextMatch"
                        visible: sidebar.searching && preview.activeView.matches.length > 1
                        subtle: true
                        iconName: "chevron-right"
                        Accessible.name: root.tr("workspace_next_match")
                        onClicked: preview.locateMatch(true, false)
                    }
                }

                Item {
                    id: preview
                    readonly property int inset: root.compactLayout ? 20 : 32
                    readonly property bool richMode: !app.selectedResultFailed && app.previewMode === "rendered"
                    readonly property var activeView: richMode ? formatted : plain
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumWidth: 0
                    Layout.minimumHeight: 0
                    Layout.bottomMargin: 6

                    function locateMatch(forward, restart) {
                        activeView.locateMatch(forward, restart)
                    }

                    // Changing textFormat on a populated Qt text document converts
                    // its existing text. Keep raw and rich documents distinct.
                    DocumentView {
                        id: formatted
                        objectName: "documentPreview"
                        root: pane.root
                        anchors.fill: parent
                        visible: preview.richMode
                        rendered: true
                        document: pane.hasCurrent && preview.richMode ? app.selectedPreviewHtml : ""
                        query: app.resultQuery
                    }
                    DocumentView {
                        id: plain
                        objectName: "plainPreview"
                        root: pane.root
                        anchors.fill: parent
                        visible: !preview.richMode
                        rendered: false
                        document: pane.hasCurrent && !preview.richMode ? app.selectedMarkdown : ""
                        query: app.resultQuery
                        accessibleName: app.selectedResultFailed
                            ? root.tr("qml_conversion_failed") : root.tr("home_raw_view_button")
                    }
                }
            }

            ColumnLayout {
                visible: !pane.hasCurrent
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 8
                Item { Layout.fillHeight: true }
                Label {
                    text: root.tr("workspace_no_matches")
                    font.pixelSize: 17
                    font.weight: Font.DemiBold
                    color: colors.text
                    Layout.alignment: Qt.AlignHCenter
                }
                AppButton {
                    text: root.tr("workspace_clear_search")
                    onClicked: {
                        app.setFailedOnly(false)
                        app.setResultQuery("")
                        sidebar.focusSearch()
                    }
                    Layout.alignment: Qt.AlignHCenter
                }
                Item { Layout.fillHeight: true }
            }
        }
    }

    RowLayout {
        id: exportBar
        visible: sidebar.visible || app.converting
        property bool compactActions: width < 945
        Layout.fillWidth: true
        Layout.minimumWidth: 0
        spacing: 10

        ColumnLayout {
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.leftMargin: 3
            spacing: 3
            Label {
                objectName: "selectionSummary"
                text: app.resultCount === 1 ? app.selectedName : root.tr("workspace_selection")
                    .replace("{count}", app.exportCount)
                    .replace("{total}", app.successfulResultCount)
                color: colors.text
                font.pixelSize: 14
                font.weight: Font.DemiBold
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                elide: Text.ElideRight
            }
            Label {
                text: root.tr("qml_word_count").replace("{count}", app.exportWordCount.toLocaleString(Qt.locale(), "f", 0))
                    + (exportBar.compactActions ? "  ·  " + (app.saveCombined
                        ? root.tr("home_save_mode_combined") : root.tr("home_save_mode_separate")) : "")
                color: colors.muted
                font.pixelSize: 12
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                elide: Text.ElideRight
            }
        }
        AppButton {
            objectName: "copySelectionButton"
            visible: app.resultCount > 1
            text: root.tr("workspace_copy_selection")
            enabled: pane.canExport
            iconName: "copy"
            onClicked: pane.copyChecked()
        }
        AppButton {
            objectName: "saveAllResultsButton"
            visible: app.resultCount > 1 && app.hasSuccessfulResults && (app.saveCombined || app.saveToSourceFolder)
            enabled: pane.canExport
            text: pane.checkedAll ? root.tr("qml_save_all_button") : root.tr("workspace_save_selected_folder")
            iconName: "folder"
            Accessible.description: pane.checkedAll ? root.tr("qml_save_all_description") : text
            onClicked: pane.saveFolder()
        }
        AppButton {
            objectName: "saveResultsButton"
            text: exportBar.compactActions ? root.tr("save_button")
                : app.saveCombined ? root.tr("qml_save_as_one_file") : root.tr("qml_save_files")
            iconName: "save"
            primary: true
            enabled: pane.canExport
            leftPadding: 19
            onClicked: pane.saveChecked()
        }
    }
}
