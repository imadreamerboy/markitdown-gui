import QtQuick

Rectangle {
    id: badge
    required property string source
    required property bool dark
    readonly property string suffix: {
        if (/^https?:\/\//i.test(source))
            return "URL"
        const ext = source.match(/\.([a-z0-9]{1,8})$/i)
        if (!ext)
            return "FILE"
        return ext[1].toUpperCase().replace(/^MARKDOWN$/, "MD").substring(0, 5)
    }
    readonly property color ink: {
        switch (suffix) {
        case "PDF": return dark ? "#FFAEA6" : "#AD3F32"
        case "XLS": case "XLSX": case "ODS": case "CSV":
            return dark ? "#A1DDC1" : "#296849"
        case "PPT": case "PPTX": case "ODP":
            return dark ? "#F1C089" : "#8D501C"
        case "DOC": case "DOCX": case "ODT": case "URL":
            return dark ? "#A9CFED" : "#315F91"
        case "JPG": case "PNG": case "JPEG": case "WEBP":
            return dark ? "#D5B6E9" : "#755090"
        default: return dark ? "#CCD6E3" : "#46645F"
        }
    }
    implicitWidth: 42
    implicitHeight: 30
    radius: 5
    color: Qt.rgba(ink.r, ink.g, ink.b, dark ? 0.13 : 0.09)
    Text {
        anchors.centerIn: parent
        text: badge.suffix
        font.pixelSize: text.length > 4 ? 9 : 10
        font.weight: Font.Bold
        font.letterSpacing: 0.3
        color: badge.ink
    }
}
