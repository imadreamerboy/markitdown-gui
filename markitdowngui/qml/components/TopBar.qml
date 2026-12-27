import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: bar
    required property var root
    readonly property var colors: root.colors
    implicitHeight: root.height < 630 ? 54 : 62
    color: colors.nav

    component NavItem: Button {
        id: tab
        required property int page
        required property string glyph
        required property string label
        readonly property bool current: root.pageIndex === page
        Layout.fillHeight: true
        leftPadding: 14
        rightPadding: 14
        hoverEnabled: true
        Accessible.role: Accessible.PageTab
        Accessible.name: label
        Accessible.selected: current
        onClicked: root.navigateToPage(page, !visualFocus)
        HoverHandler { cursorShape: Qt.PointingHandCursor }

        contentItem: Row {
            spacing: 7
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: tab.glyph
                size: 16
                color: colors.text
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: tab.label
                font.pixelSize: 13
                font.weight: tab.current ? Font.DemiBold : Font.Medium
                color: tab.current ? colors.text : colors.muted
            }
        }
        background: Item {
            Rectangle {
                anchors.fill: parent
                anchors.topMargin: 10
                anchors.bottomMargin: 10
                radius: 7
                color: tab.down ? colors.actionSoft : tab.hovered ? colors.surfaceAlt : "transparent"
                border.color: tab.visualFocus ? colors.accent : "transparent"
                border.width: 2
                Behavior on color { ColorAnimation { duration: root.motionFastDuration } }
            }
            Rectangle {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                height: 3
                width: parent.width - 22
                color: colors.action
                visible: tab.current
            }
        }
    }

    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: colors.border
    }
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: root.pageMargin + 4
        anchors.rightMargin: root.pageMargin - 6
        spacing: 6
        Icon {
            name: "brand"
            size: 32
            color: colors.text
        }
        Label {
            text: root.tr("qml_brand_title")
            font.pixelSize: 18
            font.weight: Font.DemiBold
            font.letterSpacing: -0.5
            color: colors.text
            Layout.leftMargin: 4
        }
        Item { Layout.fillWidth: true }
        Label {
            visible: app.converting && root.pageIndex !== 0
            text: root.conversionProgressText()
            color: colors.muted
            font.pixelSize: 13
            Layout.rightMargin: 12
        }
        NavItem { page: 0; glyph: "file-text"; label: root.tr("qml_workspace_label") }
        NavItem { page: 1; glyph: "settings"; label: root.tr("nav_settings") }
        NavItem { page: 2; glyph: "circle-question-mark"; label: root.tr("nav_help") }
    }
}
