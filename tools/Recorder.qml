import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

ApplicationWindow {
    id: win
    visible: true
    visibility: Window.FullScreen
    width: 1280
    height: 800
    title: "Olhar — Gravador de Calibração"
    color: "#060910"

    Shortcut {
        sequence: "Space"
        onActivated: {
            if (!rec.recording) rec.startRecording()
        }
    }
    Shortcut {
        sequence: "Escape"
        onActivated: {
            if (rec.recording) rec.cancelRecording()
            else Qt.quit()
        }
    }

    // Glowing target dot during recording
    Item {
        visible: rec.recording
        width: 116; height: 116
        x: parent.width * rec.dotX - width / 2
        y: parent.height * rec.dotY - height / 2
        Behavior on x { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        Behavior on y { NumberAnimation { duration: 220; easing.type: Easing.OutCubic } }
        z: 10

        Rectangle {
            anchors.centerIn: parent
            width: 104; height: 104; radius: 52
            color: "transparent"
            border.color: "#38bdf8"
            border.width: 4
        }
        Rectangle {
            anchors.centerIn: parent
            width: 30 + 50 * rec.stepProgress
            height: width
            radius: width / 2
            color: "#22c55e"
            opacity: 0.38
        }
        Rectangle {
            anchors.centerIn: parent
            width: 26; height: 26; radius: 13
            color: "#38bdf8"
            border.color: "#ffffff"
            border.width: 3
        }
    }

    // Center UI (shifts slightly away when dot is in center/up/down)
    ColumnLayout {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: !rec.recording ? 0 : (rec.dotY < 0.25 ? 120 : (rec.dotY > 0.75 ? -120 : (rec.dotX === 0.5 ? 175 : 0)))
        width: 620
        spacing: 14
        z: 5

        // REC badge
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 10
            Rectangle {
                visible: rec.recording
                width: 14; height: 14; radius: 7
                color: "#ef4444"
            }
            Text {
                text: rec.recording ? ("GRAVANDO · " + rec.stepTitle) : "GRAVADOR DE TESTE · OLHAR"
                color: rec.recording ? "#fca5a5" : "#38bdf8"
                font.pixelSize: 20
                font.bold: true
            }
        }

        Text {
            Layout.fillWidth: true
            text: rec.recording ? rec.stepInstruction : rec.statusText
            color: "#ffffff"
            font.pixelSize: rec.recording ? 28 : 22
            font.bold: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
        }

        // Progress bar during recording
        Rectangle {
            visible: rec.recording
            Layout.fillWidth: true
            height: 12; radius: 6
            color: "#1e293b"
            Rectangle {
                width: parent.width * rec.stepProgress
                height: parent.height; radius: 6
                color: "#22c55e"
            }
        }

        // Live camera preview (larger before recording, compact during recording)
        Rectangle {
            Layout.alignment: Qt.AlignHCenter
            width: rec.recording ? 280 : 520
            height: rec.recording ? 158 : 292
            radius: 14
            color: "#0f172a"
            border.color: rec.recording ? "#ef4444" : "#38bdf8"
            border.width: 2.5
            clip: true

            Image {
                anchors.fill: parent
                cache: false
                fillMode: Image.PreserveAspectFit
                source: "image://recpreview/" + rec.previewSeq
            }

            Rectangle {
                anchors.left: parent.left
                anchors.bottom: parent.bottom
                anchors.margins: 8
                radius: 6
                color: "#cc020617"
                width: infoTxt.implicitWidth + 14
                height: 24
                Text {
                    id: infoTxt
                    anchors.centerIn: parent
                    text: rec.cameraInfo
                    color: "#e2e8f0"
                    font.pixelSize: 12
                }
            }
        }

        Text {
            visible: !rec.recording && rec.lastSaved !== ""
            Layout.fillWidth: true
            text: "Último arquivo: " + rec.lastSaved
            color: "#86efac"
            font.pixelSize: 13
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideMiddle
        }

        // Controls
        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 14

            Button {
                visible: !rec.recording
                text: "GRAVAR SEQUÊNCIA (~28s) [Espaço]"
                onClicked: rec.startRecording()
                background: Rectangle { radius: 12; color: "#dc2626" }
                contentItem: Text {
                    text: parent.text; color: "#ffffff"; font.pixelSize: 17; font.bold: true
                    leftPadding: 22; rightPadding: 22
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                implicitHeight: 52
            }

            Button {
                visible: rec.recording
                text: "Cancelar [Esc]"
                onClicked: rec.cancelRecording()
                background: Rectangle { radius: 12; color: "#1e293b"; border.color: "#475569" }
                contentItem: Text {
                    text: parent.text; color: "#e2e8f0"; font.pixelSize: 16; font.bold: true
                    leftPadding: 20; rightPadding: 20
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                implicitHeight: 46
            }

            Button {
                visible: !rec.recording
                text: "Fechar [Esc]"
                onClicked: Qt.quit()
                background: Rectangle { radius: 12; color: "#1e293b"; border.color: "#475569" }
                contentItem: Text {
                    text: parent.text; color: "#cbd5e1"; font.pixelSize: 16; font.bold: true
                    leftPadding: 20; rightPadding: 20
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                implicitHeight: 52
            }
        }
    }
}
