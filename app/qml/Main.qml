import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic
import QtQuick.Dialogs

ApplicationWindow {
    id: win
    visible: true
    visibility: Window.FullScreen
    width: 1280
    height: 800
    title: win.tr("app_title")
    color: "#080c14"

    property string toastText: ""
    property string toastColor: "#22c55e"
    property bool toastVisible: false

    // Feedback & Wizard state
    property string fbTask: "Guided Test"
    property int fbRating: 4
    property string wizardTester: "patient"

    // Phrase editor & Settings tab state
    property string editingPhraseId: ""
    property string editingPhraseCat: "conversa"
    property int settingsTab: 0

    function tr(key, vars) {
        var map = ctrl.ui
        var s = (map && map[key] !== undefined) ? map[key] : key
        if (vars) {
            for (var k in vars) {
                s = s.replace("{" + k + "}", String(vars[k]))
            }
        }
        return s
    }

    Timer {
        id: toastTimer
        interval: 2600
        onTriggered: win.toastVisible = false
    }

    Connections {
        target: ctrl
        function onToastRequested(msg, col) {
            win.toastText = msg
            win.toastColor = col
            win.toastVisible = true
            toastTimer.restart()
        }
    }

    FileDialog {
        id: exportDialog
        title: win.tr("btn_export_phrases")
        fileMode: FileDialog.SaveFile
        nameFilters: ["JSON (*.json)"]
        onAccepted: ctrl.exportPhrases(selectedFile.toString())
    }

    FileDialog {
        id: importDialog
        title: win.tr("btn_import_phrases")
        fileMode: FileDialog.OpenFile
        nameFilters: ["JSON (*.json)"]
        onAccepted: ctrl.importPhrases(selectedFile.toString(), false)
    }

    function anyOverlayOpen() {
        return ctrl.caregiverOpen || ctrl.calActive || ctrl.positionOpen || ctrl.historyOpen
            || ctrl.feedbackOpen || ctrl.onboardingOpen
            || ctrl.wizardStage === "intro" || ctrl.wizardStage === "position"
    }

    // Keyboard shortcuts for caregiver / testing
    Shortcut { sequence: "Left"; enabled: !win.anyOverlayOpen(); onActivated: ctrl.triggerAction("left") }
    Shortcut { sequence: "Right"; enabled: !win.anyOverlayOpen(); onActivated: ctrl.triggerAction("right") }
    Shortcut { sequence: "Up"; enabled: !win.anyOverlayOpen(); onActivated: ctrl.triggerAction("up") }
    Shortcut { sequence: "Space"; enabled: !win.anyOverlayOpen() && ctrl.controlMode === "autoscan"; onActivated: ctrl.triggerAction("scan_select") }
    Shortcut { sequence: "Return"; enabled: !win.anyOverlayOpen() && ctrl.currentScreen === "keyboard" && ctrl.typedText !== ""; onActivated: ctrl.speakTypedText() }
    Shortcut { sequence: "H"; enabled: !win.anyOverlayOpen(); onActivated: ctrl.goHome() }
    Shortcut { sequence: "R"; enabled: !win.anyOverlayOpen() && ctrl.hasSpokenPhrase; onActivated: ctrl.repeatLastPhrase() }
    Shortcut { sequence: "Z"; enabled: !ctrl.calActive && !ctrl.feedbackOpen && !ctrl.onboardingOpen; onActivated: ctrl.startQuickCenterCalibration() }
    Shortcut { sequence: "C"; enabled: !ctrl.calActive && !ctrl.feedbackOpen && !ctrl.onboardingOpen; onActivated: ctrl.setCaregiverOpen(!ctrl.caregiverOpen) }
    Shortcut { sequence: "A"; enabled: !ctrl.calActive && !ctrl.feedbackOpen && !ctrl.onboardingOpen; onActivated: ctrl.setPositionOpen(!ctrl.positionOpen) }
    Shortcut { sequence: "K"; enabled: !ctrl.calActive && !ctrl.feedbackOpen && !ctrl.onboardingOpen; onActivated: ctrl.startCalibration() }
    Shortcut { sequence: "P"; enabled: !win.anyOverlayOpen(); onActivated: ctrl.togglePause() }
    Shortcut { sequence: "G"; enabled: !ctrl.calActive && !ctrl.feedbackOpen && !ctrl.onboardingOpen; onActivated: ctrl.toggleRecording() }
    Shortcut { sequence: "M"; enabled: ctrl.isRecording && !ctrl.feedbackOpen; onActivated: ctrl.markFriction() }
    Shortcut { sequence: "N"; enabled: ctrl.missionActive && !ctrl.feedbackOpen; onActivated: ctrl.skipMissionStep() }
    Shortcut { sequence: "F11"; onActivated: win.visibility = (win.visibility === Window.FullScreen ? Window.Windowed : Window.FullScreen) }
    Shortcut {
        sequence: "Escape"
        onActivated: {
            if (ctrl.onboardingOpen) ctrl.finishOnboarding("")
            else if (ctrl.wizardStage === "intro" || ctrl.wizardStage === "position") ctrl.cancelWizard()
            else if (ctrl.calActive) ctrl.cancelCalibration()
            else if (ctrl.positionOpen) ctrl.setPositionOpen(false)
            else if (ctrl.historyOpen) ctrl.setHistoryOpen(false)
            else if (ctrl.caregiverOpen) ctrl.setCaregiverOpen(false)
            else if (ctrl.feedbackOpen) ctrl.closeFeedback()
            else if (ctrl.paused) ctrl.togglePause()
        }
    }

    // ==================== MAIN LAYOUT ====================
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 16
        spacing: 12

        // ---------- 1. TOP STATUS & CAREGIVER BAR ----------
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 82
            radius: 16
            color: "#0f172a"
            border.color: ctrl.isRecording ? "#ef4444" : (ctrl.paused ? "#f59e0b" : "#1e293b")
            border.width: ctrl.isRecording ? 2.5 : 1.5

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16
                anchors.rightMargin: 14
                spacing: 14

                // Eye tracking status + mini gaze bar
                ColumnLayout {
                    spacing: 5
                    Layout.preferredWidth: 205

                    RowLayout {
                        spacing: 8
                        Rectangle {
                            width: 12; height: 12; radius: 6
                            color: ctrl.paused ? "#f59e0b"
                                 : (ctrl.faceDetected ? (ctrl.positionStatus === "ok" ? "#22c55e" : "#38bdf8") : "#ef4444")
                        }
                        Text {
                            text: ctrl.paused ? win.tr("status_paused")
                                : (ctrl.cameraError !== "" ? win.tr("status_reconnecting")
                                : (ctrl.faceDetected ? (ctrl.positionStatus === "ok" ? win.tr("status_eyes_ok") : win.tr("status_adjust_pos")) : win.tr("status_no_face")))
                            color: "#f8fafc"
                            font.pixelSize: 14
                            font.bold: true
                        }
                        Text {
                            visible: ctrl.lowLightBoost
                            text: win.tr("status_night")
                            color: "#fbbf24"
                            font.pixelSize: 11
                            font.bold: true
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        height: 10
                        radius: 5
                        color: "#1e293b"
                        Rectangle { anchors.centerIn: parent; width: 2; height: 10; color: "#475569" }
                        Rectangle {
                            width: 14; height: 14; radius: 7
                            anchors.verticalCenter: parent.verticalCenter
                            x: Math.max(0, Math.min(parent.width - width, (0.5 + ctrl.normX * 0.42) * parent.width - width / 2))
                            color: ctrl.activeDirection === "left" ? "#38bdf8"
                                 : (ctrl.activeDirection === "right" ? "#a855f7"
                                 : (ctrl.activeDirection === "up" ? "#fbbf24" : "#22c55e"))
                            visible: ctrl.faceDetected
                            Behavior on x { NumberAnimation { duration: 45 } }
                        }
                    }
                }

                Rectangle { width: 1; Layout.fillHeight: true; Layout.topMargin: 14; Layout.bottomMargin: 14; color: "#1e293b" }

                // Center: Current screen title & last spoken phrase
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2

                    Text {
                        text: ctrl.screenTitle
                        color: "#94a3b8"
                        font.pixelSize: 12
                        font.bold: true
                        font.letterSpacing: 1.1
                    }

                    Text {
                        Layout.fillWidth: true
                        text: ctrl.lastSpoken
                        color: "#f8fafc"
                        font.pixelSize: 18
                        font.bold: true
                        elide: Text.ElideRight
                    }
                }

                // Right: Clean Caregiver Controls
                RowLayout {
                    spacing: 8

                    // Low battery warning pill (only when unplugged <= 25%)
                    Rectangle {
                        visible: ctrl.batteryLow
                        radius: 10
                        color: "#78350f"
                        border.color: "#fbbf24"
                        border.width: 1.5
                        Layout.preferredWidth: batTxt.implicitWidth + 20
                        Layout.preferredHeight: 40
                        Text {
                            id: batTxt
                            anchors.centerIn: parent
                            text: win.tr("battery_low", {pct: ctrl.batteryPct})
                            color: "#fef08a"
                            font.pixelSize: 13
                            font.bold: true
                        }
                    }

                    // Repeat last spoken phrase (1 click / shortcut R)
                    Button {
                        visible: ctrl.hasSpokenPhrase
                        text: win.tr("btn_repeat")
                        onClicked: ctrl.repeatLastPhrase()
                        background: Rectangle { radius: 10; color: "#064e3b"; border.color: "#22c55e" }
                        contentItem: Text {
                            text: parent.text; color: "#dcfce7"; font.pixelSize: 13; font.bold: true
                            leftPadding: 10; rightPadding: 10
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    // Test recording controls appear ONLY while actively recording a test session
                    Button {
                        visible: ctrl.isRecording
                        text: win.tr("btn_friction", {count: ctrl.frictionCount})
                        onClicked: ctrl.markFriction()
                        background: Rectangle { radius: 10; color: "#b45309"; border.color: "#fbbf24" }
                        contentItem: Text {
                            text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true
                            leftPadding: 10; rightPadding: 10
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        text: ctrl.isRecording ? win.tr("btn_stop_rec", {sec: ctrl.recordingSeconds}) : win.tr("btn_record")
                        onClicked: ctrl.toggleRecording()
                        background: Rectangle {
                            radius: 10
                            color: ctrl.isRecording ? "#b91c1c" : "#1e293b"
                            border.color: ctrl.isRecording ? "#f87171" : "#475569"
                        }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 13; font.bold: true
                            leftPadding: 10; rightPadding: 10
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        text: win.tr("btn_position")
                        onClicked: ctrl.setPositionOpen(true)
                        background: Rectangle {
                            radius: 10
                            color: ctrl.positionStatus === "ok" ? "#1e293b" : "#0369a1"
                            border.color: ctrl.positionStatus === "ok" ? "#334155" : "#38bdf8"
                        }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        text: ctrl.isCalibrated ? win.tr("btn_calibrate") : win.tr("btn_calibrate_alert")
                        onClicked: ctrl.startCalibration()
                        background: Rectangle {
                            radius: 10
                            color: ctrl.isCalibrated ? "#1e293b" : "#0369a1"
                            border.color: ctrl.isCalibrated ? "#334155" : "#38bdf8"
                        }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        text: win.tr("btn_history")
                        onClicked: ctrl.setHistoryOpen(true)
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#334155" }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        text: win.tr("btn_rest")
                        onClicked: ctrl.togglePause()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#334155" }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }

                    Button {
                        id: settingsBtn
                        Accessible.name: win.tr("btn_settings")
                        ToolTip.visible: hovered
                        ToolTip.delay: 400
                        ToolTip.text: win.tr("btn_settings")
                        onClicked: ctrl.setCaregiverOpen(true)
                        background: Rectangle {
                            radius: 10
                            color: settingsBtn.hovered ? "#334155" : "#1e293b"
                            border.color: settingsBtn.hovered ? "#38bdf8" : "#475569"
                        }
                        contentItem: Item {
                            implicitWidth: 24
                            implicitHeight: 24
                            GearIcon {
                                anchors.centerIn: parent
                                width: 20
                                height: 20
                                iconColor: settingsBtn.hovered ? "#ffffff" : "#f8fafc"
                            }
                        }
                        implicitWidth: 44
                        implicitHeight: 40
                    }
                }
            }
        }

        // ---------- 1A0. IN-APP MODEL / VOICE DOWNLOAD PROGRESS OR MISSING BANNER ----------
        Rectangle {
            visible: (ctrl.downloadingModels || ctrl.missingModels || ctrl.missingVoiceModel) && !win.anyOverlayOpen()
            Layout.fillWidth: true
            Layout.preferredHeight: ctrl.downloadingModels ? 62 : 52
            radius: 14
            color: ctrl.missingModels ? "#450a0a" : "#0b1a2e"
            border.color: ctrl.missingModels ? "#ef4444" : "#38bdf8"
            border.width: 2

            ColumnLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                anchors.topMargin: 6
                anchors.bottomMargin: 6
                spacing: 4

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Text {
                        Layout.fillWidth: true
                        text: ctrl.downloadingModels
                            ? ctrl.downloadStatus
                            : (ctrl.missingModels
                                ? win.tr("missing_models_banner")
                                : win.tr("missing_voice_banner", {lang: ctrl.languageName}))
                        color: ctrl.missingModels ? "#fecaca" : "#e0f2fe"
                        font.pixelSize: 15
                        font.bold: true
                        elide: Text.ElideRight
                    }

                    Button {
                        visible: !ctrl.downloadingModels && ctrl.missingModels
                        text: win.tr("btn_download_now")
                        onClicked: ctrl.downloadCoreModels()
                        background: Rectangle { radius: 8; color: "#15803d" }
                        contentItem: Text {
                            text: parent.text; color: "#ffffff"; font.pixelSize: 14; font.bold: true
                            leftPadding: 14; rightPadding: 14
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 34
                    }

                    Button {
                        visible: !ctrl.downloadingModels && !ctrl.missingModels && ctrl.missingVoiceModel
                        text: win.tr("btn_download_voice")
                        onClicked: ctrl.downloadVoice("")
                        background: Rectangle { radius: 8; color: "#0284c7" }
                        contentItem: Text {
                            text: parent.text; color: "#ffffff"; font.pixelSize: 14; font.bold: true
                            leftPadding: 14; rightPadding: 14
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 34
                    }

                    Button {
                        visible: ctrl.downloadingModels
                        text: win.tr("btn_cancel_download")
                        onClicked: ctrl.cancelDownload()
                        background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text {
                            text: parent.text; color: "#cbd5e1"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 30
                    }
                }

                Rectangle {
                    visible: ctrl.downloadingModels
                    Layout.fillWidth: true
                    height: 8
                    radius: 4
                    color: "#1e293b"
                    Rectangle {
                        width: parent.width * ctrl.downloadProgress
                        height: parent.height
                        radius: 4
                        color: "#22c55e"
                        Behavior on width { NumberAnimation { duration: 120 } }
                    }
                }
            }
        }

        // ---------- 1A. PROLONGED FACE-LOST BANNER (>8s without seeing eyes) ----------
        Rectangle {
            visible: ctrl.faceLostAlert && !ctrl.missingModels && !win.anyOverlayOpen() && !ctrl.paused
            Layout.fillWidth: true
            Layout.preferredHeight: 52
            radius: 14
            color: "#451a03"
            border.color: "#f59e0b"
            border.width: 2

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                spacing: 12

                Text {
                    Layout.fillWidth: true
                    text: ctrl.patientName !== ""
                        ? win.tr("face_lost_named", {name: ctrl.patientName})
                        : win.tr("face_lost_generic")
                    color: "#fef3c7"
                    font.pixelSize: 17
                    font.bold: true
                }

                Button {
                    text: win.tr("btn_position_now")
                    onClicked: ctrl.setPositionOpen(true)
                    background: Rectangle { radius: 8; color: "#d97706" }
                    contentItem: Text {
                        text: parent.text; color: "#ffffff"; font.pixelSize: 14; font.bold: true
                        leftPadding: 14; rightPadding: 14
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                    implicitHeight: 34
                }
            }
        }

        // ---------- 1B. GUIDED TEST MISSION BANNER (only during test recording) ----------
        Rectangle {
            visible: ctrl.missionActive
            Layout.fillWidth: true
            Layout.preferredHeight: 54
            radius: 14
            color: "#1e1b4b"
            border.color: "#818cf8"
            border.width: 2

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 18
                anchors.rightMargin: 14
                spacing: 14

                Rectangle {
                    radius: 8
                    color: "#4338ca"
                    Layout.preferredWidth: mTitleTxt.implicitWidth + 24
                    Layout.preferredHeight: 32
                    Text {
                        id: mTitleTxt
                        anchors.centerIn: parent
                        text: ctrl.missionTitle
                        color: "#ffffff"
                        font.pixelSize: 13
                        font.bold: true
                    }
                }

                Text {
                    Layout.fillWidth: true
                    text: ctrl.missionInstruction
                    color: "#e0e7ff"
                    font.pixelSize: 19
                    font.bold: true
                    elide: Text.ElideRight
                }

                // 5 progress dots for missions
                RowLayout {
                    spacing: 6
                    Repeater {
                        model: ctrl.missionTotal
                        delegate: Rectangle {
                            required property int index
                            width: 12; height: 12; radius: 6
                            color: index < ctrl.missionIndex ? "#22c55e"
                                 : (index === ctrl.missionIndex ? "#38bdf8" : "#312e81")
                            border.color: index === ctrl.missionIndex ? "#ffffff" : "transparent"
                            border.width: index === ctrl.missionIndex ? 2 : 0
                        }
                    }
                }

                Button {
                    text: win.tr("btn_skip_step")
                    onClicked: ctrl.skipMissionStep()
                    background: Rectangle { radius: 8; color: "#312e81"; border.color: "#6366f1" }
                    contentItem: Text {
                        text: parent.text; color: "#c7d2fe"; font.pixelSize: 13; font.bold: true
                        leftPadding: 12; rightPadding: 12
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                    implicitHeight: 34
                }
            }
        }

        // ---------- 2. TOP "LOOK UP" BAR ----------
        Rectangle {
            id: upBar
            Layout.fillWidth: true
            Layout.preferredHeight: 54
            radius: 14
            property bool upEnabled: ctrl.currentScreen !== "home"
            property bool isUpActive: (upEnabled && !ctrl.paused && ctrl.activeDirection === "up" && ctrl.controlMode !== "autoscan")
            property bool isScanHighlighted: (ctrl.controlMode === "autoscan" && ctrl.scanSlot === 2)
            color: isScanHighlighted ? "#1e3a5f" : (isUpActive ? "#2e2409" : "#111827")
            border.color: isScanHighlighted ? "#38bdf8" : (isUpActive ? "#fbbf24" : "#1f2937")
            border.width: (isScanHighlighted || isUpActive) ? 3 : 1.5
            clip: true

            Rectangle {
                anchors.left: parent.left
                anchors.top: parent.top
                anchors.bottom: parent.bottom
                width: upBar.isUpActive ? parent.width * ctrl.dwellProgress : 0
                color: "#fbbf24"
                opacity: 0.28
                Behavior on width { NumberAnimation { duration: 45 } }
            }

            MouseArea {
                anchors.fill: parent
                enabled: upBar.upEnabled
                onClicked: ctrl.triggerAction("up")
                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 20
                    anchors.rightMargin: 20
                    spacing: 14
                    Item { Layout.fillWidth: true }
                    // Fixed TOP gaze target dot (bulls-eye to pull eye cleanly upward!)
                    Item {
                        visible: upBar.upEnabled
                        width: 28; height: 28
                        Rectangle {
                            anchors.centerIn: parent
                            width: 26; height: 26; radius: 13
                            color: "transparent"
                            border.color: upBar.isUpActive ? "#fbbf24" : "#64748b"
                            border.width: upBar.isUpActive ? 3 : 2
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: upBar.isUpActive ? (10 + 14 * ctrl.dwellProgress) : 10
                            height: width; radius: width / 2
                            color: upBar.isUpActive ? "#fbbf24" : "#cbd5e1"
                            Behavior on width { NumberAnimation { duration: 45 } }
                        }
                    }
                    Text {
                        text: ctrl.upBarLabel
                        color: (upBar.isUpActive || upBar.isScanHighlighted) ? "#fef08a" : "#cbd5e1"
                        font.pixelSize: 18
                        font.bold: true
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }

        // ---------- 2B. DEDICATED LARGE TYPED SENTENCE BOX (Keyboard screen only) ----------
        Rectangle {
            visible: ctrl.currentScreen === "keyboard"
            Layout.fillWidth: true
            Layout.preferredHeight: 68
            radius: 14
            color: "#0b1324"
            border.color: ctrl.typedText !== "" ? "#22c55e" : "#1e293b"
            border.width: ctrl.typedText !== "" ? 2.5 : 1.5

            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 22
                anchors.rightMargin: 16
                spacing: 14

                Text {
                    Layout.fillWidth: true
                    text: ctrl.typedText !== "" ? (ctrl.typedText + "▌") : ctrl.kbPlaceholder
                    color: ctrl.typedText !== "" ? "#ffffff" : "#64748b"
                    font.pixelSize: ctrl.typedText !== "" ? 34 : 20
                    font.bold: true
                    elide: Text.ElideLeft
                }

                Button {
                    visible: ctrl.typedText !== ""
                    text: win.tr("kb_speak_now")
                    onClicked: ctrl.speakTypedText()
                    background: Rectangle { radius: 10; color: "#15803d"; border.color: "#4ade80" }
                    contentItem: Text {
                        text: parent.text; color: "#ffffff"; font.pixelSize: 15; font.bold: true
                        leftPadding: 16; rightPadding: 16
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                    implicitHeight: 44
                }
            }
        }

        // ---------- 3. MAIN INTERACTIVE STAGE ----------
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true

            // === TWO-HALVES VIEW ===
            RowLayout {
                anchors.fill: parent
                spacing: 18
                visible: ctrl.controlMode !== "navigate" || ctrl.currentScreen === "yesno" || ctrl.currentScreen === "keyboard"

                HalfPanel {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    side: "left"
                    sideLabel: ctrl.currentScreen === "keyboard" && ctrl.leftHalfTitle !== ""
                               ? ("←  " + ctrl.leftHalfTitle)
                               : win.tr("half_left_label")
                    items: ctrl.leftHalfItems
                    isKeyboard: ctrl.currentScreen === "keyboard"
                    isYesNo: ctrl.currentScreen === "yesno"
                    isGazeActive: !ctrl.paused && ctrl.activeDirection === "left" && ctrl.controlMode !== "autoscan"
                    isScanActive: ctrl.controlMode === "autoscan" && ctrl.scanSlot === 0
                    progress: (!ctrl.paused && ctrl.activeDirection === "left") ? ctrl.dwellProgress : 0.0
                    defaultAccent: "#38bdf8"
                    onPicked: ctrl.triggerAction("left")
                }

                // Subtle fixed CENTER resting anchor dot between halves
                Item {
                    Layout.preferredWidth: 22
                    Layout.fillHeight: true

                    Rectangle {
                        anchors.centerIn: parent
                        width: 18; height: 18; radius: 9
                        color: ctrl.activeDirection === "center" ? "#1e293b" : "transparent"
                        border.color: ctrl.activeDirection === "center" ? "#64748b" : "#334155"
                        border.width: 2
                        Rectangle {
                            anchors.centerIn: parent
                            width: 6; height: 6; radius: 3
                            color: ctrl.activeDirection === "center" ? "#22c55e" : "#475569"
                        }
                    }
                }

                HalfPanel {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    side: "right"
                    sideLabel: ctrl.currentScreen === "keyboard" && ctrl.rightHalfTitle !== ""
                               ? (ctrl.rightHalfTitle + "  →")
                               : win.tr("half_right_label")
                    items: ctrl.rightHalfItems
                    isKeyboard: ctrl.currentScreen === "keyboard"
                    isYesNo: ctrl.currentScreen === "yesno"
                    isGazeActive: !ctrl.paused && ctrl.activeDirection === "right" && ctrl.controlMode !== "autoscan"
                    isScanActive: ctrl.controlMode === "autoscan" && ctrl.scanSlot === 1
                    progress: (!ctrl.paused && ctrl.activeDirection === "right") ? ctrl.dwellProgress : 0.0
                    defaultAccent: "#a855f7"
                    onPicked: ctrl.triggerAction("right")
                }
            }

            // === NAVIGATE GRID VIEW ===
            GridLayout {
                anchors.fill: parent
                visible: ctrl.controlMode === "navigate" && ctrl.currentScreen !== "yesno" && ctrl.currentScreen !== "keyboard"
                columns: ctrl.flatItems.length <= 4 ? 2 : 3
                rowSpacing: 14
                columnSpacing: 14

                Repeater {
                    model: ctrl.flatItems
                    delegate: Rectangle {
                        required property var modelData
                        required property int index
                        property bool selected: index === ctrl.navIndex
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        radius: 20
                        color: selected ? "#172554" : "#111827"
                        border.color: selected ? (modelData.accent || "#38bdf8") : "#1e293b"
                        border.width: selected ? 5 : 2

                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 6
                            width: parent.width - 24
                            Text {
                                Layout.fillWidth: true
                                text: modelData.label || ""
                                color: "#f8fafc"
                                font.pixelSize: 28
                                font.bold: true
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.WordWrap
                            }
                            Text {
                                visible: (modelData.subtitle || "") !== ""
                                Layout.fillWidth: true
                                text: modelData.subtitle || ""
                                color: "#94a3b8"
                                font.pixelSize: 15
                                horizontalAlignment: Text.AlignHCenter
                                wrapMode: Text.WordWrap
                            }
                        }

                        MouseArea {
                            anchors.fill: parent
                            onClicked: ctrl.triggerAction("up")
                        }
                    }
                }
            }

            // === POST-SELECTION UNLOCK STATUS PILL (anchored at bottom so it never pulls gaze UP) ===
            Rectangle {
                visible: (ctrl.unlockMode === "double_blink" || ctrl.unlockMode === "blink_or_other")
                    && ctrl.awaitingUnlock
                    && !ctrl.paused
                    && ctrl.controlMode !== "autoscan"
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 8
                z: 25
                radius: 20
                color: "#d90f172a"
                border.color: (ctrl.unlockMode === "double_blink" && ctrl.unlockBlinks >= 1) ? "#22c55e" : "#38bdf8"
                border.width: 2
                width: unlockPillRow.implicitWidth + 30
                height: 36

                RowLayout {
                    id: unlockPillRow
                    anchors.centerIn: parent
                    spacing: 10

                    RowLayout {
                        spacing: 6
                        Rectangle {
                            width: 12; height: 12; radius: 6
                            color: (ctrl.unlockMode === "double_blink" && ctrl.unlockBlinks >= 1) ? "#22c55e" : "#1e293b"
                            border.color: (ctrl.unlockMode === "double_blink" && ctrl.unlockBlinks >= 1) ? "#86efac" : "#38bdf8"
                            border.width: 2
                        }
                        Rectangle {
                            visible: ctrl.unlockMode === "double_blink"
                            width: 12; height: 12; radius: 6
                            color: "#1e293b"
                            border.color: ctrl.unlockBlinks >= 1 ? "#22c55e" : "#475569"
                            border.width: 2
                        }
                    }

                    Text {
                        text: ctrl.unlockMode === "double_blink"
                            ? (ctrl.unlockBlinks >= 1 ? win.tr("unlock_blink_prompt_1") : win.tr("unlock_blink_prompt_0"))
                            : win.tr("unlock_blink_or_other_prompt")
                        color: (ctrl.unlockMode === "double_blink" && ctrl.unlockBlinks >= 1) ? "#dcfce7" : "#e0f2fe"
                        font.pixelSize: 15
                        font.bold: true
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    onClicked: ctrl.unlockSelection()
                }
            }
        }

        // ---------- 4. SUBTLE BOTTOM STATUS LINE ----------
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 24

            Text {
                text: (ctrl.controlMode === "autoscan"
                      ? win.tr("mode_footer_autoscan", {trigger: ctrl.scanTrigger.toUpperCase(), sec: (ctrl.scanIntervalMs / 1000).toFixed(1)})
                      : (ctrl.controlMode === "navigate"
                         ? win.tr("mode_footer_navigate")
                         : win.tr("mode_footer_halves")))
                      + (ctrl.controlMode !== "autoscan"
                         ? (ctrl.unlockMode === "double_blink"
                            ? win.tr("footer_unlock_double_blink")
                            : (ctrl.unlockMode === "blink_or_other" ? win.tr("footer_unlock_blink_or_other") : ""))
                         : "")
                color: "#64748b"
                font.pixelSize: 13
                font.bold: true
            }
            Item { Layout.fillWidth: true }
            Text {
                text: win.tr("shortcuts_footer")
                color: "#475569"
                font.pixelSize: 12
            }
        }
    }

    // ==================== FLOATING SPOKEN TOAST ====================
    Rectangle {
        visible: win.toastVisible
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 34
        width: Math.min(parent.width * 0.78, toastLabel.implicitWidth + 48)
        height: 54
        radius: 14
        color: "#ee0b1220"
        border.color: win.toastColor
        border.width: 2.5
        z: 99

        Text {
            id: toastLabel
            anchors.centerIn: parent
            text: win.toastText
            color: "#ffffff"
            font.pixelSize: 20
            font.bold: true
            elide: Text.ElideRight
            width: Math.min(implicitWidth, parent.width - 28)
            horizontalAlignment: Text.AlignHCenter
        }
    }

    // ==================== DARK REST / SLEEP SCREEN ====================
    Rectangle {
        visible: ctrl.paused && !win.anyOverlayOpen()
        anchors.fill: parent
        color: "#fa020408"
        z: 82

        ColumnLayout {
            anchors.centerIn: parent
            spacing: 16

            Text {
                Layout.alignment: Qt.AlignHCenter
                text: win.tr("rest_title")
                color: "#64748b"
                font.pixelSize: 34
                font.bold: true
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: ctrl.patientName !== ""
                    ? win.tr("rest_desc_named", {name: ctrl.patientName})
                    : win.tr("rest_desc_generic")
                color: "#475569"
                font.pixelSize: 18
            }
            Text {
                Layout.alignment: Qt.AlignHCenter
                text: win.tr("rest_resume_hint")
                color: "#38bdf8"
                font.pixelSize: 18
                font.bold: true
            }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: ctrl.togglePause()
        }
    }

    // ==================== QUICK SPOKEN HISTORY MODAL (Clickable to Replay) ====================
    Rectangle {
        visible: ctrl.historyOpen
        anchors.fill: parent
        color: "#eb050810"
        z: 89

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 80, 760)
            height: Math.min(parent.height - 80, 620)
            radius: 22
            color: "#0f172a"
            border.color: "#38bdf8"
            border.width: 2

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 26
                spacing: 14

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: ctrl.patientName !== ""
                            ? win.tr("history_title_named", {name: ctrl.patientName})
                            : win.tr("history_title_generic")
                        color: "#f8fafc"
                        font.pixelSize: 24
                        font.bold: true
                        Layout.fillWidth: true
                    }
                    Button {
                        text: win.tr("btn_close")
                        onClicked: ctrl.setHistoryOpen(false)
                        background: Rectangle { radius: 10; color: "#0284c7" }
                        contentItem: Text {
                            text: parent.text; color: "#ffffff"; font.pixelSize: 15; font.bold: true
                            leftPadding: 18; rightPadding: 18
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 42
                    }
                }

                Text {
                    visible: ctrl.history.length > 0
                    text: win.tr("history_tap_hint")
                    color: "#94a3b8"
                    font.pixelSize: 13
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 14
                    color: "#0b1120"
                    border.color: "#1e293b"
                    clip: true

                    Text {
                        visible: ctrl.history.length === 0
                        anchors.centerIn: parent
                        text: win.tr("history_empty")
                        color: "#64748b"
                        font.pixelSize: 18
                    }

                    ListView {
                        anchors.fill: parent
                        anchors.margins: 16
                        model: ctrl.history
                        spacing: 12
                        delegate: Rectangle {
                            required property var modelData
                            width: ListView.view.width
                            height: hRow.implicitHeight + 20
                            radius: 12
                            color: hArea.containsMouse ? "#1e293b" : (modelData.alert === "1" ? "#3b0a0a" : "#131c31")
                            border.color: hArea.containsMouse ? "#38bdf8" : (modelData.alert === "1" ? "#ef4444" : "#1e293b")

                            RowLayout {
                                id: hRow
                                anchors.fill: parent
                                anchors.margins: 12
                                spacing: 14
                                Text {
                                    text: modelData.time
                                    color: "#38bdf8"
                                    font.pixelSize: 16
                                    font.bold: true
                                }
                                Text {
                                    Layout.fillWidth: true
                                    text: modelData.text
                                    color: "#f8fafc"
                                    font.pixelSize: 20
                                    font.bold: true
                                    wrapMode: Text.WordWrap
                                }
                                Text {
                                    text: "🔊"
                                    color: "#38bdf8"
                                    font.pixelSize: 18
                                }
                            }

                            MouseArea {
                                id: hArea
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: ctrl.speakHistoryItem(modelData.text)
                            }
                        }
                    }
                }
            }
        }
    }

    // ==================== FIRST-RUN ONBOARDING WIZARD (4 STEPS) ====================
    Rectangle {
        visible: ctrl.onboardingOpen
        anchors.fill: parent
        color: "#f0050810"
        z: 96

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 860)
            height: Math.min(parent.height - 60, 680)
            radius: 22
            color: "#0f172a"
            border.color: "#38bdf8"
            border.width: 2.5

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 28
                spacing: 16

                // Header + Step indicator
                RowLayout {
                    Layout.fillWidth: true
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 4
                        Text {
                            text: win.tr("onb_title")
                            color: "#38bdf8"; font.pixelSize: 15; font.bold: true
                        }
                        Text {
                            text: ctrl.onboardingStep === 0 ? win.tr("onb_step_1_title")
                                : (ctrl.onboardingStep === 1 ? win.tr("onb_step_2_title")
                                : (ctrl.onboardingStep === 2 ? win.tr("onb_step_3_title")
                                : win.tr("onb_step_4_title")))
                            color: "#f8fafc"; font.pixelSize: 26; font.bold: true
                        }
                    }

                    RowLayout {
                        spacing: 8
                        Repeater {
                            model: 4
                            delegate: Rectangle {
                                required property int index
                                width: 14; height: 14; radius: 7
                                color: index < ctrl.onboardingStep ? "#22c55e"
                                     : (index === ctrl.onboardingStep ? "#38bdf8" : "#1e293b")
                                border.color: index === ctrl.onboardingStep ? "#ffffff" : "#334155"
                                border.width: 1.5
                            }
                        }
                    }
                }

                Text {
                    Layout.fillWidth: true
                    text: ctrl.onboardingStep === 0 ? win.tr("onb_step_1_desc")
                        : (ctrl.onboardingStep === 1 ? win.tr("onb_step_2_desc")
                        : (ctrl.onboardingStep === 2 ? win.tr("onb_step_3_desc")
                        : win.tr("onb_step_4_desc")))
                    color: "#94a3b8"; font.pixelSize: 15; wrapMode: Text.WordWrap
                }

                // --- STEP 0: Language & Name ---
                ColumnLayout {
                    visible: ctrl.onboardingStep === 0
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14

                    Text { text: win.tr("section_language"); color: "#cbd5e1"; font.pixelSize: 15; font.bold: true }
                    GridLayout {
                        Layout.fillWidth: true; columns: 3; columnSpacing: 10; rowSpacing: 8
                        Repeater {
                            model: ctrl.availableLanguages
                            delegate: ModeChip {
                                required property var modelData
                                text: modelData.name
                                active: ctrl.language === modelData.code
                                onClicked: ctrl.setLanguage(modelData.code)
                            }
                        }
                    }

                    Text { text: win.tr("section_profile"); color: "#cbd5e1"; font.pixelSize: 15; font.bold: true }
                    TextField {
                        id: onbNameField
                        Layout.fillWidth: true
                        text: ctrl.patientName
                        placeholderText: win.tr("placeholder_name")
                        color: "#f8fafc"; placeholderTextColor: "#64748b"; font.pixelSize: 16
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#334155" }
                        implicitHeight: 46
                        onEditingFinished: ctrl.setPatientName(text)
                    }

                    // Download core models right inside onboarding if missing
                    Rectangle {
                        visible: ctrl.missingModels || ctrl.downloadingModels
                        Layout.fillWidth: true
                        Layout.preferredHeight: 82
                        radius: 12
                        color: "#0b1a2e"
                        border.color: ctrl.missingModels ? "#ef4444" : "#38bdf8"
                        border.width: 1.5

                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 12; spacing: 8
                            RowLayout {
                                Layout.fillWidth: true
                                Text {
                                    Layout.fillWidth: true
                                    text: ctrl.downloadingModels ? ctrl.downloadStatus : win.tr("missing_models_banner")
                                    color: "#f8fafc"; font.pixelSize: 14; font.bold: true; wrapMode: Text.WordWrap
                                }
                                Button {
                                    visible: !ctrl.downloadingModels
                                    text: win.tr("btn_download_now")
                                    onClicked: ctrl.downloadCoreModels()
                                    background: Rectangle { radius: 8; color: "#15803d" }
                                    contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 14; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                    implicitHeight: 36
                                }
                            }
                            Rectangle {
                                visible: ctrl.downloadingModels
                                Layout.fillWidth: true; height: 8; radius: 4; color: "#1e293b"
                                Rectangle { width: parent.width * ctrl.downloadProgress; height: parent.height; radius: 4; color: "#22c55e" }
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }
                }

                // --- STEP 1: Voice & Phrase Preset ---
                ColumnLayout {
                    visible: ctrl.onboardingStep === 1
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 14

                    Text { text: win.tr("section_voice"); color: "#cbd5e1"; font.pixelSize: 15; font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 10
                        Repeater {
                            model: ctrl.availableVoices
                            delegate: ModeChip {
                                required property var modelData
                                text: (modelData.installed ? "" : "↓ ") + modelData.label
                                active: ctrl.voiceName === modelData.id
                                onClicked: ctrl.setVoiceName(modelData.id)
                            }
                        }
                    }

                    Rectangle {
                        visible: ctrl.downloadingModels
                        Layout.fillWidth: true; Layout.preferredHeight: 48; radius: 10
                        color: "#0b1a2e"; border.color: "#38bdf8"
                        ColumnLayout {
                            anchors.fill: parent; anchors.margins: 8; spacing: 4
                            Text { text: ctrl.downloadStatus; color: "#e0f2fe"; font.pixelSize: 13; font.bold: true }
                            Rectangle {
                                Layout.fillWidth: true; height: 6; radius: 3; color: "#1e293b"
                                Rectangle { width: parent.width * ctrl.downloadProgress; height: parent.height; radius: 3; color: "#22c55e" }
                            }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true; spacing: 10
                        Text {
                            text: win.tr("voice_engine_active", {engine: ctrl.ttsEngineName})
                            color: "#94a3b8"; font.pixelSize: 13; Layout.fillWidth: true
                        }
                        Button {
                            text: win.tr("btn_test_voice")
                            onClicked: ctrl.testSpeak("")
                            background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#38bdf8" }
                            contentItem: Text { text: parent.text; color: "#e0f2fe"; font.pixelSize: 13; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            implicitHeight: 36
                        }
                    }

                    Text { text: win.tr("section_presets"); color: "#cbd5e1"; font.pixelSize: 15; font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true; spacing: 10
                        Repeater {
                            model: ctrl.availablePresets
                            delegate: ModeChip {
                                required property var modelData
                                text: modelData.label
                                active: ctrl.phrasePreset === modelData.id
                                onClicked: ctrl.applyPhrasePreset(modelData.id)
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }
                }

                // --- STEP 2: Position Camera ---
                ColumnLayout {
                    visible: ctrl.onboardingStep === 2
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 12

                    Rectangle {
                        Layout.fillWidth: true; Layout.preferredHeight: 50; radius: 12
                        color: ctrl.positionStatus === "ok" ? "#052e16"
                             : (ctrl.positionStatus === "adjust" ? "#172554" : "#450a0a")
                        border.color: ctrl.positionStatus === "ok" ? "#22c55e"
                                    : (ctrl.positionStatus === "adjust" ? "#38bdf8" : "#ef4444")
                        border.width: 2
                        Text {
                            anchors.centerIn: parent
                            text: ctrl.positionHint
                            color: "#ffffff"; font.pixelSize: 19; font.bold: true
                        }
                    }

                    Rectangle {
                        Layout.fillWidth: true; Layout.fillHeight: true; radius: 14
                        color: "#020617"; border.color: ctrl.positionStatus === "ok" ? "#22c55e" : "#334155"
                        border.width: 2; clip: true
                        Image {
                            anchors.fill: parent; cache: false; fillMode: Image.PreserveAspectFit
                            source: (ctrl.onboardingOpen && ctrl.onboardingStep === 2) ? ("image://preview/" + ctrl.previewSeq) : ""
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true; spacing: 8
                        Text { text: win.tr("pos_camera_label"); color: "#94a3b8"; font.pixelSize: 14; font.bold: true }
                        Repeater {
                            model: ctrl.availableCameras
                            delegate: ModeChip {
                                required property var modelData
                                text: modelData.name
                                active: modelData.index === ctrl.cameraIndex
                                onClicked: ctrl.selectCamera(modelData.index)
                            }
                        }
                    }
                }

                // --- STEP 3: Calibrate & Finish ---
                ColumnLayout {
                    visible: ctrl.onboardingStep === 3
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 16

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: onbGuideCol.implicitHeight + 28
                        radius: 14
                        color: "#0b1a2e"
                        border.color: "#0284c7"
                        border.width: 1.5
                        ColumnLayout {
                            id: onbGuideCol
                            anchors.fill: parent; anchors.margins: 14; spacing: 8
                            Text { text: win.tr("guide_step_1"); color: "#e2e8f0"; font.pixelSize: 16; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { text: win.tr("guide_step_2"); color: "#e2e8f0"; font.pixelSize: 16; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                            Text { text: win.tr("guide_step_3"); color: "#e2e8f0"; font.pixelSize: 16; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true; spacing: 12
                        Button {
                            Layout.fillWidth: true
                            text: win.tr("onb_btn_cal_full")
                            onClicked: ctrl.finishOnboarding("full_cal")
                            background: Rectangle { radius: 12; color: "#15803d" }
                            contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 17; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            implicitHeight: 58
                        }
                        Button {
                            Layout.fillWidth: true
                            text: win.tr("onb_btn_cal_quick")
                            onClicked: ctrl.finishOnboarding("quick_center")
                            background: Rectangle { radius: 12; color: "#0369a1" }
                            contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 17; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                            implicitHeight: 58
                        }
                    }

                    Item { Layout.fillHeight: true }
                }

                // Footer nav
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Button {
                        text: win.tr("onb_btn_skip_all")
                        onClicked: {
                            ctrl.setPatientName(onbNameField.text)
                            ctrl.finishOnboarding("")
                        }
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 14; font.bold: true; leftPadding: 16; rightPadding: 16; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 46
                    }

                    Item { Layout.fillWidth: true }

                    Button {
                        visible: ctrl.onboardingStep > 0
                        text: win.tr("onb_btn_back")
                        onClicked: ctrl.setOnboardingStep(ctrl.onboardingStep - 1)
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text { text: parent.text; color: "#f8fafc"; font.pixelSize: 15; font.bold: true; leftPadding: 18; rightPadding: 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 46
                    }

                    Button {
                        visible: ctrl.onboardingStep < 3
                        text: win.tr("onb_btn_next")
                        onClicked: {
                            if (ctrl.onboardingStep === 0) ctrl.setPatientName(onbNameField.text)
                            ctrl.setOnboardingStep(ctrl.onboardingStep + 1)
                        }
                        background: Rectangle { radius: 10; color: "#0284c7" }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 15; font.bold: true; leftPadding: 22; rightPadding: 22; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 46
                    }

                    Button {
                        visible: ctrl.onboardingStep === 3
                        text: win.tr("onb_btn_finish")
                        onClicked: ctrl.finishOnboarding("")
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#38bdf8" }
                        contentItem: Text { text: parent.text; color: "#e0f2fe"; font.pixelSize: 15; font.bold: true; leftPadding: 22; rightPadding: 22; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 46
                    }
                }
            }
        }
    }

    // ==================== TEST WIZARD — STEP 1: INTRO ====================
    Rectangle {
        visible: ctrl.wizardStage === "intro"
        anchors.fill: parent
        color: "#eb050810"
        z: 92

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 760)
            height: Math.min(parent.height - 60, 610)
            radius: 22
            color: "#0f172a"
            border.color: "#38bdf8"
            border.width: 2.5

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 28
                spacing: 16

                Text {
                    text: win.tr("wizard_breadcrumb")
                    color: "#38bdf8"
                    font.pixelSize: 14
                    font.bold: true
                }

                Text {
                    text: win.tr("wizard_title")
                    color: "#f8fafc"
                    font.pixelSize: 26
                    font.bold: true
                }

                Text {
                    Layout.fillWidth: true
                    text: win.tr("wizard_desc")
                    color: "#94a3b8"
                    font.pixelSize: 15
                    wrapMode: Text.WordWrap
                }

                Text { text: win.tr("wizard_profile"); color: "#cbd5e1"; font.pixelSize: 14; font.bold: true }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    ModeChip { text: win.tr("wizard_tester_patient"); active: win.wizardTester === "patient"; onClicked: win.wizardTester = "patient" }
                    ModeChip { text: win.tr("wizard_tester_caregiver"); active: win.wizardTester === "caregiver"; onClicked: win.wizardTester = "caregiver" }
                    ModeChip { text: win.tr("wizard_tester_tech"); active: win.wizardTester === "tech"; onClicked: win.wizardTester = "tech" }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 14
                    color: "#111827"
                    border.color: "#1e293b"
                    clip: true

                    Flickable {
                        id: wizardMissionFlick
                        anchors.fill: parent
                        anchors.margins: 14
                        contentWidth: width
                        contentHeight: wizardMissionCol.implicitHeight + 8
                        boundsBehavior: Flickable.StopAtBounds
                        flickableDirection: Flickable.VerticalFlick
                        clip: true

                        ScrollBar.vertical: ScrollBar {
                            visible: wizardMissionFlick.contentHeight > wizardMissionFlick.height
                            policy: ScrollBar.AlwaysOn
                            width: 6
                            contentItem: Rectangle { radius: 3; color: "#475569" }
                        }

                        ColumnLayout {
                            id: wizardMissionCol
                            width: Math.max(0, wizardMissionFlick.width - 12)
                            spacing: 6
                            Text { text: win.tr("wizard_missions_header"); color: "#38bdf8"; font.pixelSize: 14; font.bold: true }
                            Repeater {
                                model: ctrl.missionList
                                delegate: Text {
                                    required property var modelData
                                    required property int index
                                    text: (index + 1) + ". " + modelData.instruction
                                    color: "#e2e8f0"; font.pixelSize: 14; wrapMode: Text.WordWrap; Layout.fillWidth: true
                                }
                            }
                        }
                    }
                }

                CheckBox {
                    text: win.tr("wizard_record_webcam")
                    checked: ctrl.recordWebcam
                    onToggled: ctrl.setRecordWebcam(checked)
                    contentItem: Text {
                        text: parent.text; color: "#e2e8f0"; font.pixelSize: 14
                        leftPadding: parent.indicator.width + 8; verticalAlignment: Text.AlignVCenter
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    Button {
                        text: win.tr("btn_cancel")
                        onClicked: ctrl.cancelWizard()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 15; font.bold: true; leftPadding: 18; rightPadding: 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 48
                    }
                    Item { Layout.fillWidth: true }
                    Button {
                        text: win.tr("wizard_btn_start")
                        onClicked: {
                            var label = win.wizardTester === "patient" ? win.tr("wizard_tester_patient")
                                      : (win.wizardTester === "caregiver" ? win.tr("wizard_tester_caregiver")
                                      : win.tr("wizard_tester_tech"))
                            ctrl.startWizardPositionStep(label)
                        }
                        background: Rectangle { radius: 10; color: "#15803d" }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 16; font.bold: true; leftPadding: 22; rightPadding: 22; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 48
                    }
                }
            }
        }
    }

    // ==================== BEDSIDE STAND POSITIONING ASSISTANT (Standalone OR Wizard Step 2) ====================
    Rectangle {
        visible: ctrl.positionOpen || ctrl.wizardStage === "position"
        anchors.fill: parent
        color: "#eb050810"
        z: 91

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 980)
            height: Math.min(parent.height - 50, 720)
            radius: 22
            color: "#0f172a"
            border.color: ctrl.positionStatus === "ok" ? "#22c55e" : "#38bdf8"
            border.width: 2.5

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 24
                spacing: 14

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: ctrl.wizardStage === "position"
                              ? win.tr("pos_title_wizard")
                              : win.tr("pos_title_standalone")
                        color: "#f8fafc"
                        font.pixelSize: 24
                        font.bold: true
                        Layout.fillWidth: true
                    }
                    Button {
                        visible: ctrl.wizardStage !== "position"
                        text: win.tr("btn_done_use")
                        onClicked: ctrl.setPositionOpen(false)
                        background: Rectangle { radius: 10; color: ctrl.positionStatus === "ok" ? "#15803d" : "#0284c7" }
                        contentItem: Text {
                            text: parent.text; color: "#fff"; font.pixelSize: 15; font.bold: true
                            leftPadding: 18; rightPadding: 18
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 44
                    }
                    Button {
                        visible: ctrl.wizardStage === "position"
                        text: win.tr("btn_cancel")
                        onClicked: ctrl.cancelWizard()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text {
                            text: parent.text; color: "#cbd5e1"; font.pixelSize: 14; font.bold: true
                            leftPadding: 14; rightPadding: 14
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 42
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 64
                    radius: 14
                    color: ctrl.positionStatus === "ok" ? "#052e16"
                         : (ctrl.positionStatus === "adjust" ? "#172554" : "#450a0a")
                    border.color: ctrl.positionStatus === "ok" ? "#22c55e"
                                : (ctrl.positionStatus === "adjust" ? "#38bdf8" : "#ef4444")
                    border.width: 2

                    Text {
                        anchors.centerIn: parent
                        width: parent.width - 24
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                        text: ctrl.positionHint
                        color: "#ffffff"
                        font.pixelSize: 21
                        font.bold: true
                    }
                }

                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 16
                    color: "#020617"
                    border.color: ctrl.positionStatus === "ok" ? "#22c55e" : "#334155"
                    border.width: 2
                    clip: true

                    Image {
                        anchors.fill: parent
                        cache: false
                        fillMode: Image.PreserveAspectFit
                        source: (ctrl.positionOpen || ctrl.wizardStage === "position") ? ("image://preview/" + ctrl.previewSeq) : ""
                    }

                    Rectangle {
                        anchors.left: parent.left
                        anchors.bottom: parent.bottom
                        anchors.margins: 12
                        radius: 8
                        color: "#cc020617"
                        width: posStats.implicitWidth + 20
                        height: 30
                        Text {
                            id: posStats
                            anchors.centerIn: parent
                            text: win.tr("pos_stats", {yaw: ctrl.headYaw, fps: ctrl.cameraFps})
                                  + (ctrl.lowLightBoost ? win.tr("pos_stats_night") : "")
                            color: "#e2e8f0"
                            font.pixelSize: 13
                        }
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10

                    Text { text: win.tr("pos_camera_label"); color: "#94a3b8"; font.pixelSize: 14; font.bold: true }

                    Repeater {
                        model: ctrl.availableCameras
                        delegate: ModeChip {
                            required property var modelData
                            text: modelData.name
                            active: modelData.index === ctrl.cameraIndex
                            onClicked: ctrl.selectCamera(modelData.index)
                        }
                    }

                    Button {
                        visible: ctrl.wizardStage !== "position"
                        text: win.tr("btn_refresh_cameras")
                        onClicked: ctrl.refreshCameras()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 13; font.bold: true; leftPadding: 12; rightPadding: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 40
                    }

                    Button {
                        visible: ctrl.wizardStage !== "position"
                        text: win.tr("btn_quick_center")
                        onClicked: ctrl.startQuickCenterCalibration()
                        background: Rectangle { radius: 10; color: "#0f766e" }
                        contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; leftPadding: 12; rightPadding: 12; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 40
                    }

                    Button {
                        visible: ctrl.wizardStage !== "position"
                        text: win.tr("btn_calibrate_15s")
                        onClicked: ctrl.startCalibration()
                        background: Rectangle { radius: 10; color: "#0369a1" }
                        contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 40
                    }

                    // Wizard navigation buttons
                    Button {
                        visible: ctrl.wizardStage === "position"
                        text: win.tr("wizard_skip_cal")
                        onClicked: ctrl.wizardStartMissions()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 14; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 44
                    }

                    Button {
                        visible: ctrl.wizardStage === "position"
                        text: win.tr("wizard_next_cal")
                        onClicked: ctrl.wizardGoToCalibration()
                        background: Rectangle { radius: 10; color: "#15803d" }
                        contentItem: Text { text: parent.text; color: "#ffffff"; font.pixelSize: 15; font.bold: true; leftPadding: 18; rightPadding: 18; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                        implicitHeight: 44
                    }
                }
            }
        }
    }

    // ==================== POST-SESSION FEEDBACK MODAL ====================
    Rectangle {
        visible: ctrl.feedbackOpen
        anchors.fill: parent
        color: "#eb050810"
        z: 95

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 740)
            height: Math.min(parent.height - 60, 620)
            radius: 20
            color: "#0f172a"
            border.color: "#38bdf8"
            border.width: 2

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 26
                spacing: 14

                Text {
                    text: win.tr("fb_title", {session: ctrl.lastSessionName})
                    color: "#f8fafc"
                    font.pixelSize: 21
                    font.bold: true
                }

                Rectangle {
                    visible: ctrl.missionResults.length > 0
                    Layout.fillWidth: true
                    Layout.preferredHeight: Math.min(150, 26 + ctrl.missionResults.length * 24)
                    radius: 12
                    color: "#111827"
                    border.color: "#1e293b"
                    clip: true

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        spacing: 4
                        Repeater {
                            model: ctrl.missionResults
                            delegate: Text {
                                required property var modelData
                                text: (modelData.status === "ok" ? "✓ " : "✗ ")
                                      + modelData.index + ". " + modelData.instruction
                                      + "  (" + modelData.duration_s + "s · " + modelData.gestures + " " + win.tr("fb_looks_unit") + ")"
                                color: modelData.status === "ok" ? "#86efac" : "#fca5a5"
                                font.pixelSize: 13
                                elide: Text.ElideRight
                                Layout.fillWidth: true
                            }
                        }
                    }
                }

                Text { text: win.tr("fb_task_question"); color: "#cbd5e1"; font.pixelSize: 14; font.bold: true }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    ModeChip { text: win.tr("fb_task_type"); active: win.fbTask === "type"; onClicked: win.fbTask = "type" }
                    ModeChip { text: win.tr("fb_task_home"); active: win.fbTask === "home"; onClicked: win.fbTask = "home" }
                    ModeChip { text: win.tr("fb_task_urgent"); active: win.fbTask === "urgent"; onClicked: win.fbTask = "urgent" }
                    ModeChip { text: win.tr("fb_task_free"); active: win.fbTask === "free"; onClicked: win.fbTask = "free" }
                }

                Text { text: win.tr("fb_rating_question"); color: "#cbd5e1"; font.pixelSize: 14; font.bold: true }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    Repeater {
                        model: [1, 2, 3, 4, 5]
                        delegate: ModeChip {
                            required property int modelData
                            text: String(modelData)
                            active: win.fbRating === modelData
                            onClicked: win.fbRating = modelData
                        }
                    }
                }

                Text { text: win.tr("fb_notes_question"); color: "#cbd5e1"; font.pixelSize: 14; font.bold: true }
                Rectangle {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    radius: 10
                    color: "#1e293b"
                    border.color: "#334155"
                    clip: true

                    TextArea {
                        id: fbNotesArea
                        anchors.fill: parent
                        anchors.margins: 8
                        placeholderText: win.tr("fb_notes_placeholder")
                        color: "#f8fafc"
                        placeholderTextColor: "#64748b"
                        font.pixelSize: 15
                        wrapMode: TextEdit.Wrap
                        background: null
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Button {
                        text: ctrl.voiceRecording ? win.tr("fb_btn_stop_audio")
                            : (ctrl.hasVoiceNote ? win.tr("fb_btn_rerecord_audio") : win.tr("fb_btn_record_audio"))
                        onClicked: ctrl.toggleVoiceFeedback()
                        background: Rectangle {
                            radius: 10
                            color: ctrl.voiceRecording ? "#b91c1c" : "#1e293b"
                            border.color: ctrl.voiceRecording ? "#f87171" : "#38bdf8"
                        }
                        contentItem: Text {
                            text: parent.text; color: "#f8fafc"; font.pixelSize: 14; font.bold: true
                            leftPadding: 14; rightPadding: 14
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 42
                    }

                    Text {
                        text: ctrl.voiceRecording ? win.tr("fb_audio_recording")
                            : (ctrl.hasVoiceNote ? win.tr("fb_audio_saved") : win.tr("fb_audio_optional"))
                        color: ctrl.voiceRecording ? "#fca5a5" : (ctrl.hasVoiceNote ? "#86efac" : "#64748b")
                        font.pixelSize: 13
                        Layout.fillWidth: true
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12

                    Button {
                        text: win.tr("btn_skip")
                        onClicked: {
                            fbNotesArea.text = ""
                            ctrl.closeFeedback()
                        }
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text {
                            text: parent.text; color: "#cbd5e1"; font.pixelSize: 15; font.bold: true
                            leftPadding: 18; rightPadding: 18
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 46
                    }

                    Item { Layout.fillWidth: true }

                    Button {
                        text: win.tr("btn_save_feedback")
                        onClicked: {
                            ctrl.submitFeedback(win.fbTask, win.fbRating, fbNotesArea.text)
                            fbNotesArea.text = ""
                        }
                        background: Rectangle { radius: 10; color: "#15803d" }
                        contentItem: Text {
                            text: parent.text; color: "#ffffff"; font.pixelSize: 16; font.bold: true
                            leftPadding: 24; rightPadding: 24
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 46
                    }
                }
            }
        }
    }

    // ==================== GUIDED CALIBRATION OVERLAY ====================
    Rectangle {
        visible: ctrl.calActive
        anchors.fill: parent
        color: "#f2060910"
        z: 88

        Item {
            width: 110; height: 110
            x: parent.width * ctrl.calDotX - width / 2
            y: parent.height * ctrl.calDotY - height / 2
            Behavior on x { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }
            Behavior on y { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

            Rectangle {
                anchors.centerIn: parent
                width: 96; height: 96; radius: 48
                color: "transparent"
                border.color: "#38bdf8"
                border.width: 4
                opacity: 0.5 + 0.5 * ctrl.calProgress
            }
            Rectangle {
                anchors.centerIn: parent
                width: 34 + 34 * ctrl.calProgress
                height: width; radius: width / 2
                color: "#22c55e"; opacity: 0.35
            }
            Rectangle {
                anchors.centerIn: parent
                width: 26; height: 26; radius: 13
                color: "#38bdf8"; border.color: "#ffffff"; border.width: 3
            }
        }

        ColumnLayout {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: ctrl.calDotY < 0.3 ? 110 : (ctrl.calDotY === 0.5 && ctrl.calDotX === 0.5 ? 150 : 0)
            spacing: 14
            width: 560

            Text {
                Layout.fillWidth: true
                text: ctrl.calTitle
                color: "#38bdf8"; font.pixelSize: 20; font.bold: true
                horizontalAlignment: Text.AlignHCenter
            }
            Text {
                Layout.fillWidth: true
                text: ctrl.calInstruction
                color: "#ffffff"; font.pixelSize: 30; font.bold: true
                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
            }

            Rectangle {
                Layout.fillWidth: true; height: 12; radius: 6; color: "#1e293b"
                Rectangle { width: parent.width * ctrl.calProgress; height: parent.height; radius: 6; color: "#22c55e" }
            }

            Rectangle {
                Layout.alignment: Qt.AlignHCenter
                width: 320; height: 180; radius: 12
                color: "#0f172a"
                border.color: ctrl.faceDetected ? "#22c55e" : "#ef4444"; border.width: 2; clip: true
                Image {
                    anchors.fill: parent; cache: false; fillMode: Image.PreserveAspectFit
                    source: ctrl.calActive ? ("image://preview/" + ctrl.previewSeq) : ""
                }
            }

            RowLayout {
                Layout.alignment: Qt.AlignHCenter; spacing: 14
                Button {
                    visible: ctrl.calIsOptional
                    text: win.tr("cal_skip_blink")
                    onClicked: ctrl.skipCalibrationStep()
                    background: Rectangle { radius: 10; color: "#15803d" }
                    contentItem: Text {
                        text: parent.text; color: "#ffffff"; font.pixelSize: 16; font.bold: true
                        leftPadding: 18; rightPadding: 18
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                    implicitHeight: 46
                }
                Button {
                    text: win.tr("btn_cancel")
                    onClicked: ctrl.cancelCalibration()
                    background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                    contentItem: Text {
                        text: parent.text; color: "#e2e8f0"; font.pixelSize: 16; font.bold: true
                        leftPadding: 18; rightPadding: 18
                        horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    }
                    implicitHeight: 46
                }
            }
        }
    }

    // ==================== CAREGIVER SETTINGS MODAL ====================
    Rectangle {
        visible: ctrl.caregiverOpen
        anchors.fill: parent
        color: "#dd050810"
        z: 90

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(parent.width - 60, 1180)
            height: Math.min(parent.height - 50, 760)
            radius: 20
            color: "#0f172a"
            border.color: "#334155"
            border.width: 2

            ColumnLayout {
                anchors.fill: parent
                anchors.margins: 24
                spacing: 16

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 10
                    GearIcon {
                        width: 22
                        height: 22
                        iconColor: "#38bdf8"
                    }
                    Text {
                        text: win.tr("caregiver_title")
                        color: "#f8fafc"; font.pixelSize: 21; font.bold: true
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Button {
                        text: win.tr("btn_onboarding")
                        onClicked: ctrl.openOnboarding()
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#38bdf8" }
                        contentItem: Text {
                            text: parent.text; color: "#e0f2fe"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }
                    Button {
                        text: win.tr("btn_record_test")
                        onClicked: {
                            ctrl.setCaregiverOpen(false)
                            ctrl.toggleRecording()
                        }
                        background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                        contentItem: Text {
                            text: parent.text; color: "#cbd5e1"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }
                    Button {
                        text: win.tr("btn_quit_app")
                        onClicked: Qt.quit()
                        background: Rectangle { radius: 10; color: "#450a0a"; border.color: "#991b1b" }
                        contentItem: Text {
                            text: parent.text; color: "#fca5a5"; font.pixelSize: 13; font.bold: true
                            leftPadding: 12; rightPadding: 12
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 40
                    }
                    Button {
                        text: ctrl.patientName !== ""
                            ? win.tr("btn_back_named", {name: ctrl.patientName})
                            : win.tr("btn_back_comm")
                        onClicked: ctrl.setCaregiverOpen(false)
                        background: Rectangle { radius: 10; color: "#0284c7" }
                        contentItem: Text {
                            text: parent.text; color: "#ffffff"; font.pixelSize: 15; font.bold: true
                            leftPadding: 16; rightPadding: 16
                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                        }
                        implicitHeight: 42
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 20

                    // --- LEFT COLUMN (FIXED-WIDTH LIVE CAMERA & TEST SIDEBAR) ---
                    ColumnLayout {
                        Layout.fillWidth: false
                        Layout.preferredWidth: 368
                        Layout.minimumWidth: 340
                        Layout.maximumWidth: 380
                        Layout.fillHeight: true
                        spacing: 10

                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 206; radius: 14
                            color: "#020617"
                            border.color: ctrl.faceDetected ? (ctrl.positionStatus === "ok" ? "#22c55e" : "#38bdf8") : "#ef4444"
                            border.width: 2.5; clip: true

                            Image {
                                anchors.fill: parent; anchors.margins: 3; cache: false; fillMode: Image.PreserveAspectFit
                                source: ctrl.caregiverOpen ? ("image://preview/" + ctrl.previewSeq) : ""
                            }

                            Rectangle {
                                anchors.left: parent.left; anchors.bottom: parent.bottom; anchors.margins: 8
                                radius: 6; color: "#cc020617"
                                width: camInfo.implicitWidth + 16; height: 26
                                Text {
                                    id: camInfo; anchors.centerIn: parent
                                    text: (ctrl.faceDetected ? win.tr("cam_face_ok") : win.tr("cam_no_face"))
                                          + " · " + ctrl.cameraFps + " fps · yaw " + ctrl.headYaw + "°"
                                    color: "#e2e8f0"; font.pixelSize: 12
                                }
                            }
                        }

                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 104; radius: 12
                            color: "#111827"; border.color: "#1e293b"
                            ColumnLayout {
                                anchors.fill: parent; anchors.margins: 10; spacing: 7
                                MeterRow { label: win.tr("meter_horizontal"); value: (ctrl.normX + 1.0) / 2.0; barColor: "#38bdf8" }
                                MeterRow { label: win.tr("meter_up"); value: Math.max(0, -ctrl.normY); barColor: "#fbbf24" }
                                MeterRow { label: win.tr("meter_blink"); value: Math.max(0, Math.min(1, ctrl.normBlink)); barColor: "#a855f7" }
                            }
                        }

                        // 2x2 grid for Calibration & Positioning (never cramped!)
                        GridLayout {
                            Layout.fillWidth: true
                            columns: 2
                            rowSpacing: 8
                            columnSpacing: 8

                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_quick_center")
                                onClicked: ctrl.startQuickCenterCalibration()
                                background: Rectangle { radius: 10; color: "#0f766e" }
                                contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_cal_short")
                                onClicked: ctrl.startCalibration()
                                background: Rectangle { radius: 10; color: "#15803d" }
                                contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_position")
                                onClicked: ctrl.setPositionOpen(true)
                                background: Rectangle { radius: 10; color: "#0369a1" }
                                contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_default_short")
                                onClicked: ctrl.resetCalibration()
                                background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                                contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                        }

                        RowLayout {
                            Layout.fillWidth: true; spacing: 8
                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_test_voice")
                                onClicked: ctrl.testSpeak("")
                                background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#38bdf8" }
                                contentItem: Text { text: parent.text; color: "#e0f2fe"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                            Button {
                                Layout.fillWidth: true; text: win.tr("btn_test_alert")
                                onClicked: ctrl.triggerEmergencyAlert()
                                background: Rectangle { radius: 10; color: "#7f1d1d"; border.color: "#ef4444" }
                                contentItem: Text { text: parent.text; color: "#fecaca"; font.pixelSize: 13; font.bold: true; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                implicitHeight: 38
                            }
                        }

                        Text { text: win.tr("caregiver_last_spoken"); color: "#94a3b8"; font.pixelSize: 13; font.bold: true }
                        Rectangle {
                            Layout.fillWidth: true; Layout.fillHeight: true; radius: 10
                            color: "#0b1120"; border.color: "#1e293b"; clip: true
                            ListView {
                                anchors.fill: parent; anchors.margins: 8; model: ctrl.history; spacing: 4
                                delegate: Text {
                                    required property var modelData
                                    width: parent ? parent.width : 300
                                    text: "[" + modelData.time + "] " + modelData.text
                                    color: modelData.alert === "1" ? "#fca5a5" : "#cbd5e1"
                                    font.pixelSize: 13; wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }

                    // --- RIGHT COLUMN (TABBED SETTINGS WITH VISIBLE SCROLLBAR) ---
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumWidth: 420
                        spacing: 12

                        // Clean 4-tab segmented bar
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 48
                            radius: 12
                            color: "#0b1120"
                            border.color: "#1e293b"

                            RowLayout {
                                anchors.fill: parent
                                anchors.margins: 4
                                spacing: 6

                                Button {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    onClicked: { win.settingsTab = 0; settingsFlick.contentY = 0 }
                                    background: Rectangle {
                                        radius: 9
                                        color: win.settingsTab === 0 ? "#0369a1" : "transparent"
                                        border.color: win.settingsTab === 0 ? "#38bdf8" : "transparent"
                                        border.width: win.settingsTab === 0 ? 1.5 : 0
                                    }
                                    contentItem: RowLayout {
                                        spacing: 7
                                        Item { Layout.fillWidth: true }
                                        EyeIcon {
                                            width: 18; height: 14
                                            iconColor: win.settingsTab === 0 ? "#ffffff" : "#94a3b8"
                                        }
                                        Text {
                                            text: win.tr("settings_tab_gaze")
                                            color: win.settingsTab === 0 ? "#ffffff" : "#94a3b8"
                                            font.pixelSize: 13; font.bold: true
                                            elide: Text.ElideRight
                                        }
                                        Item { Layout.fillWidth: true }
                                    }
                                }

                                Button {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    onClicked: { win.settingsTab = 1; settingsFlick.contentY = 0 }
                                    background: Rectangle {
                                        radius: 9
                                        color: win.settingsTab === 1 ? "#0369a1" : "transparent"
                                        border.color: win.settingsTab === 1 ? "#38bdf8" : "transparent"
                                        border.width: win.settingsTab === 1 ? 1.5 : 0
                                    }
                                    contentItem: RowLayout {
                                        spacing: 7
                                        Item { Layout.fillWidth: true }
                                        GlobeIcon {
                                            width: 16; height: 16
                                            iconColor: win.settingsTab === 1 ? "#ffffff" : "#94a3b8"
                                        }
                                        Text {
                                            text: win.tr("settings_tab_lang_voice")
                                            color: win.settingsTab === 1 ? "#ffffff" : "#94a3b8"
                                            font.pixelSize: 13; font.bold: true
                                            elide: Text.ElideRight
                                        }
                                        Item { Layout.fillWidth: true }
                                    }
                                }

                                Button {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    onClicked: { win.settingsTab = 2; settingsFlick.contentY = 0 }
                                    background: Rectangle {
                                        radius: 9
                                        color: win.settingsTab === 2 ? "#0369a1" : "transparent"
                                        border.color: win.settingsTab === 2 ? "#38bdf8" : "transparent"
                                        border.width: win.settingsTab === 2 ? 1.5 : 0
                                    }
                                    contentItem: Text {
                                        text: win.tr("settings_tab_phrases")
                                        color: win.settingsTab === 2 ? "#ffffff" : "#94a3b8"
                                        font.pixelSize: 13; font.bold: true
                                        elide: Text.ElideRight
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }

                                Button {
                                    Layout.fillWidth: true
                                    Layout.fillHeight: true
                                    onClicked: { win.settingsTab = 3; settingsFlick.contentY = 0 }
                                    background: Rectangle {
                                        radius: 9
                                        color: win.settingsTab === 3 ? "#0369a1" : "transparent"
                                        border.color: win.settingsTab === 3 ? "#38bdf8" : "transparent"
                                        border.width: win.settingsTab === 3 ? 1.5 : 0
                                    }
                                    contentItem: Text {
                                        text: win.tr("settings_tab_system")
                                        color: win.settingsTab === 3 ? "#ffffff" : "#94a3b8"
                                        font.pixelSize: 13; font.bold: true
                                        elide: Text.ElideRight
                                        horizontalAlignment: Text.AlignHCenter
                                        verticalAlignment: Text.AlignVCenter
                                    }
                                }
                            }
                        }

                        Flickable {
                            id: settingsFlick
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            contentWidth: width
                            contentHeight: rightCol.implicitHeight + 16
                            boundsBehavior: Flickable.StopAtBounds
                            flickableDirection: Flickable.VerticalFlick
                            clip: true

                            ScrollBar.vertical: ScrollBar {
                                id: settingsScrollBar
                                visible: settingsFlick.contentHeight > settingsFlick.height
                                policy: ScrollBar.AlwaysOn
                                width: 8
                                contentItem: Rectangle {
                                    radius: 4
                                    color: settingsScrollBar.pressed ? "#38bdf8" : "#475569"
                                }
                                background: Rectangle {
                                    radius: 4
                                    color: "#0b1120"
                                }
                            }

                            ColumnLayout {
                                id: rightCol
                                width: Math.max(0, settingsFlick.width - 14)
                                spacing: 14

                                // ==================== TAB 0: GAZE & UNLOCK ====================
                                ColumnLayout {
                                    visible: win.settingsTab === 0
                                    Layout.fillWidth: true
                                    spacing: 14

                                    // Card 1: Post-selection unlock mode
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: unlockCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: unlockCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text {
                                                text: win.tr("section_unlock_mode")
                                                color: "#e2e8f0"; font.pixelSize: 14; font.bold: true
                                            }

                                            UnlockOptionRow {
                                                title: win.tr("unlock_mode_blink_or_other")
                                                description: win.tr("unlock_mode_blink_or_other_desc")
                                                active: ctrl.unlockMode === "blink_or_other"
                                                onSelected: ctrl.setUnlockMode("blink_or_other")
                                            }

                                            UnlockOptionRow {
                                                title: win.tr("unlock_mode_neutral")
                                                description: win.tr("unlock_mode_neutral_desc")
                                                active: ctrl.unlockMode === "neutral"
                                                onSelected: ctrl.setUnlockMode("neutral")
                                            }

                                            UnlockOptionRow {
                                                title: win.tr("unlock_mode_double_blink")
                                                description: win.tr("unlock_mode_double_blink_desc")
                                                active: ctrl.unlockMode === "double_blink"
                                                onSelected: ctrl.setUnlockMode("double_blink")
                                            }

                                            // Extra slider only when 2-blink mode is active
                                            Rectangle {
                                                visible: ctrl.unlockMode === "double_blink"
                                                Layout.fillWidth: true
                                                Layout.preferredHeight: dblTuneCol.implicitHeight + 20
                                                radius: 10
                                                color: "#0b1a2e"
                                                border.color: "#1e3a5f"

                                                ColumnLayout {
                                                    id: dblTuneCol
                                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                                    anchors.margins: 10
                                                    spacing: 4

                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: win.tr("double_blink_window_label", {sec: (ctrl.doubleBlinkWindowMs / 1000).toFixed(1)})
                                                        color: "#e2e8f0"; font.pixelSize: 13; font.bold: true
                                                    }
                                                    Slider {
                                                        Layout.fillWidth: true
                                                        from: 800; to: 2200; stepSize: 100
                                                        value: ctrl.doubleBlinkWindowMs
                                                        onMoved: ctrl.setDoubleBlinkWindowMs(Math.round(value))
                                                    }
                                                    Text {
                                                        Layout.fillWidth: true
                                                        text: win.tr("double_blink_tip")
                                                        color: "#94a3b8"; font.pixelSize: 12
                                                        wrapMode: Text.WordWrap
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    // Card 2: Pace, Dwell & Sensitivity
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: speedCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: speedCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("card_gaze_speed"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }

                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                ModeChip { text: win.tr("comfort_normal"); active: ctrl.dwellMs <= 850 && ctrl.sensitivity === "media"; onClicked: ctrl.applyComfortPreset("normal") }
                                                ModeChip { text: win.tr("comfort_tired"); active: ctrl.dwellMs >= 950 && ctrl.sensitivity === "alta"; onClicked: ctrl.applyComfortPreset("tired") }
                                            }

                                            ColumnLayout {
                                                Layout.fillWidth: true; spacing: 2
                                                Text { text: win.tr("dwell_time_label", {sec: (ctrl.dwellMs / 1000).toFixed(2)}); color: "#cbd5e1"; font.pixelSize: 13; font.bold: true }
                                                Slider { Layout.fillWidth: true; from: 450; to: 1600; stepSize: 50; value: ctrl.dwellMs; onMoved: ctrl.setDwellMs(Math.round(value)) }
                                            }

                                            Text { text: win.tr("section_sensitivity"); color: "#94a3b8"; font.pixelSize: 13; font.bold: true }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                ModeChip { text: win.tr("sens_high"); active: ctrl.sensitivity === "alta"; onClicked: ctrl.setSensitivity("alta") }
                                                ModeChip { text: win.tr("sens_medium"); active: ctrl.sensitivity === "media"; onClicked: ctrl.setSensitivity("media") }
                                                ModeChip { text: win.tr("sens_low"); active: ctrl.sensitivity === "baixa"; onClicked: ctrl.setSensitivity("baixa") }
                                            }
                                        }
                                    }

                                    // Card 3: Control Mode & Sound
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: ctrlCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: ctrlCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("card_control_sound"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                ModeChip { text: win.tr("mode_halves"); active: ctrl.controlMode === "halves"; onClicked: ctrl.setControlMode("halves") }
                                                ModeChip { text: win.tr("mode_navigate"); active: ctrl.controlMode === "navigate"; onClicked: ctrl.setControlMode("navigate") }
                                                ModeChip { text: win.tr("mode_autoscan"); active: ctrl.controlMode === "autoscan"; onClicked: ctrl.setControlMode("autoscan") }
                                            }

                                            ColumnLayout {
                                                visible: ctrl.controlMode === "autoscan"
                                                Layout.fillWidth: true; spacing: 8
                                                Text { text: win.tr("scan_trigger_label"); color: "#94a3b8"; font.pixelSize: 13; font.bold: true }
                                                RowLayout {
                                                    Layout.fillWidth: true; spacing: 8
                                                    ModeChip { text: win.tr("trigger_up"); active: ctrl.scanTrigger === "up"; onClicked: ctrl.setScanTrigger("up") }
                                                    ModeChip { text: win.tr("trigger_left"); active: ctrl.scanTrigger === "left"; onClicked: ctrl.setScanTrigger("left") }
                                                    ModeChip { text: win.tr("trigger_right"); active: ctrl.scanTrigger === "right"; onClicked: ctrl.setScanTrigger("right") }
                                                    ModeChip { text: win.tr("trigger_blink"); active: ctrl.scanTrigger === "blink"; onClicked: ctrl.setScanTrigger("blink") }
                                                }
                                                RowLayout {
                                                    Layout.fillWidth: true
                                                    Text { text: win.tr("scan_speed_label", {sec: (ctrl.scanIntervalMs / 1000).toFixed(1)}); color: "#e2e8f0"; font.pixelSize: 13 }
                                                    Slider { Layout.fillWidth: true; from: 1000; to: 4000; stepSize: 200; value: ctrl.scanIntervalMs; onMoved: ctrl.setScanIntervalMs(Math.round(value)) }
                                                }
                                            }

                                            CheckBox {
                                                text: win.tr("chk_sound_cues")
                                                checked: ctrl.soundCues
                                                onToggled: ctrl.setSoundCues(checked)
                                                contentItem: Text { text: parent.text; color: "#e2e8f0"; font.pixelSize: 13; leftPadding: parent.indicator.width + 8; verticalAlignment: Text.AlignVCenter }
                                            }
                                        }
                                    }
                                }

                                // ==================== TAB 1: LANGUAGE & VOICE ====================
                                ColumnLayout {
                                    visible: win.settingsTab === 1
                                    Layout.fillWidth: true
                                    spacing: 14

                                    // Card 1: Language
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: langCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: langCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("section_language"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }
                                            GridLayout {
                                                Layout.fillWidth: true; columns: 3; columnSpacing: 8; rowSpacing: 8
                                                Repeater {
                                                    model: ctrl.availableLanguages
                                                    delegate: ModeChip {
                                                        required property var modelData
                                                        text: modelData.name
                                                        active: ctrl.language === modelData.code
                                                        onClicked: ctrl.setLanguage(modelData.code)
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    // Card 2: Offline Voice & Speed
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: voiceCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: voiceCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text { text: win.tr("section_voice"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true; Layout.fillWidth: true }
                                                Text { text: win.tr("voice_engine_active", {engine: ctrl.ttsEngineName}); color: "#64748b"; font.pixelSize: 12 }
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Repeater {
                                                    model: ctrl.availableVoices
                                                    delegate: ModeChip {
                                                        required property var modelData
                                                        text: (modelData.installed ? "" : "↓ ") + modelData.label
                                                        active: ctrl.voiceName === modelData.id
                                                        onClicked: ctrl.setVoiceName(modelData.id)
                                                    }
                                                }
                                            }
                                            Rectangle {
                                                visible: ctrl.downloadingModels
                                                Layout.fillWidth: true; Layout.preferredHeight: 46; radius: 10
                                                color: "#0b1a2e"; border.color: "#38bdf8"
                                                ColumnLayout {
                                                    anchors.fill: parent; anchors.margins: 8; spacing: 4
                                                    RowLayout {
                                                        Layout.fillWidth: true
                                                        Text { text: ctrl.downloadStatus; color: "#e0f2fe"; font.pixelSize: 12; font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight }
                                                        Button {
                                                            text: win.tr("btn_cancel_download")
                                                            onClicked: ctrl.cancelDownload()
                                                            background: Rectangle { radius: 6; color: "#1e293b" }
                                                            contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 11; leftPadding: 8; rightPadding: 8; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                            implicitHeight: 22
                                                        }
                                                    }
                                                    Rectangle {
                                                        Layout.fillWidth: true; height: 6; radius: 3; color: "#1e293b"
                                                        Rectangle { width: parent.width * ctrl.downloadProgress; height: parent.height; radius: 3; color: "#22c55e" }
                                                    }
                                                }
                                            }

                                            ColumnLayout {
                                                Layout.fillWidth: true; spacing: 2
                                                Text { text: win.tr("speech_speed_label", {speed: ctrl.speechSpeed.toFixed(2)}); color: "#cbd5e1"; font.pixelSize: 13; font.bold: true }
                                                Slider { Layout.fillWidth: true; from: 0.70; to: 1.40; stepSize: 0.05; value: ctrl.speechSpeed; onMoved: ctrl.setSpeechSpeed(value) }
                                            }
                                        }
                                    }

                                    // Card 3: User Profile
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: profileCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: profileCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("section_profile"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                TextField {
                                                    id: patientNameField
                                                    Layout.fillWidth: true
                                                    text: ctrl.patientName
                                                    placeholderText: win.tr("placeholder_name")
                                                    color: "#f8fafc"; placeholderTextColor: "#64748b"; font.pixelSize: 14
                                                    background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#334155" }
                                                    implicitHeight: 38
                                                    onEditingFinished: ctrl.setPatientName(text)
                                                }
                                                Button {
                                                    text: win.tr("btn_save")
                                                    onClicked: ctrl.setPatientName(patientNameField.text)
                                                    background: Rectangle { radius: 8; color: "#0284c7" }
                                                    contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 38
                                                }
                                            }
                                        }
                                    }
                                }

                                // ==================== TAB 2: PHRASES ====================
                                ColumnLayout {
                                    visible: win.settingsTab === 2
                                    Layout.fillWidth: true
                                    spacing: 14

                                    // Card 1: Presets
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: presetCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: presetCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("section_presets"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Repeater {
                                                    model: ctrl.availablePresets
                                                    delegate: ModeChip {
                                                        required property var modelData
                                                        text: modelData.label
                                                        active: ctrl.phrasePreset === modelData.id
                                                        onClicked: ctrl.applyPhrasePreset(modelData.id)
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    // Card 2: Phrase Manager
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: phraseMgrCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: phraseMgrCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Text { text: win.tr("section_manage_phrases"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true; Layout.fillWidth: true }
                                                Button {
                                                    text: win.tr("btn_export_phrases")
                                                    onClicked: exportDialog.open()
                                                    background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#475569" }
                                                    contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 12; font.bold: true; leftPadding: 10; rightPadding: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 32
                                                }
                                                Button {
                                                    text: win.tr("btn_import_phrases")
                                                    onClicked: importDialog.open()
                                                    background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#38bdf8" }
                                                    contentItem: Text { text: parent.text; color: "#e0f2fe"; font.pixelSize: 12; font.bold: true; leftPadding: 10; rightPadding: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 32
                                                }
                                            }

                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                ModeChip { text: win.tr("cat_conversa"); active: ctrl.managePhrasesCategory === "conversa"; onClicked: ctrl.setManagePhrasesCategory("conversa") }
                                                ModeChip { text: win.tr("cat_urgente"); active: ctrl.managePhrasesCategory === "urgente"; onClicked: ctrl.setManagePhrasesCategory("urgente") }
                                                ModeChip { text: win.tr("cat_dor"); active: ctrl.managePhrasesCategory === "dor"; onClicked: ctrl.setManagePhrasesCategory("dor") }
                                                ModeChip { text: win.tr("cat_temperatura"); active: ctrl.managePhrasesCategory === "temperatura"; onClicked: ctrl.setManagePhrasesCategory("temperatura") }
                                            }

                                            Text {
                                                text: win.editingPhraseId !== "" ? win.tr("phrase_editor_edit") : win.tr("phrase_editor_add")
                                                color: win.editingPhraseId !== "" ? "#fbbf24" : "#38bdf8"
                                                font.pixelSize: 13; font.bold: true
                                            }
                                            TextField {
                                                id: customLabelField; Layout.fillWidth: true
                                                placeholderText: win.tr("placeholder_card_label")
                                                color: "#f8fafc"; placeholderTextColor: "#64748b"; font.pixelSize: 14
                                                background: Rectangle { radius: 8; color: "#1e293b"; border.color: win.editingPhraseId !== "" ? "#fbbf24" : "#334155" }
                                                implicitHeight: 38
                                            }
                                            TextField {
                                                id: customSpeakField; Layout.fillWidth: true
                                                placeholderText: win.tr("placeholder_card_speak")
                                                color: "#f8fafc"; placeholderTextColor: "#64748b"; font.pixelSize: 14
                                                background: Rectangle { radius: 8; color: "#1e293b"; border.color: win.editingPhraseId !== "" ? "#fbbf24" : "#334155" }
                                                implicitHeight: 38
                                            }
                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 10
                                                Button {
                                                    visible: win.editingPhraseId === ""
                                                    text: win.tr("btn_add_phrase")
                                                    onClicked: {
                                                        if (customLabelField.text.trim() !== "" && customSpeakField.text.trim() !== "") {
                                                            ctrl.addCustomPhrase(customLabelField.text, customSpeakField.text, ctrl.managePhrasesCategory)
                                                            customLabelField.text = ""; customSpeakField.text = ""
                                                        }
                                                    }
                                                    background: Rectangle { radius: 10; color: "#15803d" }
                                                    contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; leftPadding: 16; rightPadding: 16; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 38
                                                }
                                                Button {
                                                    visible: win.editingPhraseId !== ""
                                                    text: win.tr("btn_update_phrase")
                                                    onClicked: {
                                                        if (customLabelField.text.trim() !== "" && customSpeakField.text.trim() !== "") {
                                                            ctrl.updatePhrase(win.editingPhraseId, customLabelField.text, customSpeakField.text, win.editingPhraseCat)
                                                            win.editingPhraseId = ""
                                                            customLabelField.text = ""; customSpeakField.text = ""
                                                        }
                                                    }
                                                    background: Rectangle { radius: 10; color: "#0284c7" }
                                                    contentItem: Text { text: parent.text; color: "#fff"; font.pixelSize: 13; font.bold: true; leftPadding: 16; rightPadding: 16; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 38
                                                }
                                                Button {
                                                    visible: win.editingPhraseId !== ""
                                                    text: win.tr("btn_cancel_edit")
                                                    onClicked: {
                                                        win.editingPhraseId = ""
                                                        customLabelField.text = ""; customSpeakField.text = ""
                                                    }
                                                    background: Rectangle { radius: 10; color: "#1e293b"; border.color: "#475569" }
                                                    contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 13; font.bold: true; leftPadding: 14; rightPadding: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 38
                                                }
                                            }

                                            ColumnLayout {
                                                Layout.fillWidth: true
                                                spacing: 6
                                                Repeater {
                                                    model: ctrl.managedPhrases
                                                    delegate: Rectangle {
                                                        required property var modelData
                                                        Layout.fillWidth: true
                                                        Layout.preferredHeight: 48
                                                        radius: 10
                                                        color: win.editingPhraseId === modelData.id ? "#1e293b" : "#0b1120"
                                                        border.color: win.editingPhraseId === modelData.id ? "#fbbf24" : "#1e293b"

                                                        RowLayout {
                                                            anchors.fill: parent
                                                            anchors.leftMargin: 12; anchors.rightMargin: 8
                                                            spacing: 8
                                                            ColumnLayout {
                                                                Layout.fillWidth: true; spacing: 1
                                                                Text {
                                                                    text: modelData.label_flat
                                                                    color: "#f8fafc"; font.pixelSize: 13; font.bold: true; elide: Text.ElideRight; Layout.fillWidth: true
                                                                }
                                                                Text {
                                                                    text: modelData.speak
                                                                    color: "#94a3b8"; font.pixelSize: 11; elide: Text.ElideRight; Layout.fillWidth: true
                                                                }
                                                            }
                                                            Button {
                                                                text: win.tr("btn_edit")
                                                                onClicked: {
                                                                    win.editingPhraseId = modelData.id
                                                                    win.editingPhraseCat = modelData.category
                                                                    customLabelField.text = modelData.label_flat
                                                                    customSpeakField.text = modelData.speak
                                                                }
                                                                background: Rectangle { radius: 6; color: "#1e293b"; border.color: "#38bdf8" }
                                                                contentItem: Text { text: parent.text; color: "#e0f2fe"; font.pixelSize: 12; font.bold: true; leftPadding: 10; rightPadding: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                                implicitHeight: 30
                                                            }
                                                            Button {
                                                                text: win.tr("btn_delete")
                                                                onClicked: {
                                                                    if (win.editingPhraseId === modelData.id) {
                                                                        win.editingPhraseId = ""
                                                                        customLabelField.text = ""; customSpeakField.text = ""
                                                                    }
                                                                    ctrl.deletePhrase(modelData.id)
                                                                }
                                                                background: Rectangle { radius: 6; color: "#450a0a"; border.color: "#991b1b" }
                                                                contentItem: Text { text: parent.text; color: "#fca5a5"; font.pixelSize: 12; font.bold: true; leftPadding: 10; rightPadding: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                                implicitHeight: 30
                                                            }
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }

                                // ==================== TAB 3: SYSTEM & GUIDE ====================
                                ColumnLayout {
                                    visible: win.settingsTab === 3
                                    Layout.fillWidth: true
                                    spacing: 14

                                    // Card 1: Camera selector
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: camCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: camCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            RowLayout {
                                                Layout.fillWidth: true
                                                Text { text: win.tr("card_system_camera"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true; Layout.fillWidth: true }
                                                Button {
                                                    text: win.tr("btn_refresh_cameras")
                                                    onClicked: ctrl.refreshCameras()
                                                    background: Rectangle { radius: 8; color: "#1e293b"; border.color: "#475569" }
                                                    contentItem: Text { text: parent.text; color: "#cbd5e1"; font.pixelSize: 12; font.bold: true; leftPadding: 10; rightPadding: 10; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
                                                    implicitHeight: 32
                                                }
                                            }

                                            RowLayout {
                                                Layout.fillWidth: true; spacing: 8
                                                Repeater {
                                                    model: ctrl.availableCameras
                                                    delegate: ModeChip {
                                                        required property var modelData
                                                        text: modelData.name
                                                        active: modelData.index === ctrl.cameraIndex
                                                        onClicked: ctrl.selectCamera(modelData.index)
                                                    }
                                                }
                                            }
                                        }
                                    }

                                    // Card 2: Setup & Diagnostics
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: toolsCardCol.implicitHeight + 28
                                        radius: 14
                                        color: "#111827"
                                        border.color: "#1e293b"

                                        ColumnLayout {
                                            id: toolsCardCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 10

                                            Text { text: win.tr("card_system_tools"); color: "#e2e8f0"; font.pixelSize: 14; font.bold: true }

                                            CheckBox {
                                                text: win.tr("chk_record_webcam")
                                                checked: ctrl.recordWebcam
                                                onToggled: ctrl.setRecordWebcam(checked)
                                                contentItem: Text { text: parent.text; color: "#e2e8f0"; font.pixelSize: 13; leftPadding: parent.indicator.width + 8; verticalAlignment: Text.AlignVCenter; wrapMode: Text.WordWrap }
                                            }
                                        }
                                    }

                                    // Card 3: 3-step quick guide
                                    Rectangle {
                                        Layout.fillWidth: true
                                        Layout.preferredHeight: guideCol.implicitHeight + 24
                                        radius: 14
                                        color: "#0b1a2e"
                                        border.color: "#0284c7"
                                        border.width: 1.5

                                        ColumnLayout {
                                            id: guideCol
                                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                            anchors.margins: 14
                                            spacing: 6
                                            Text {
                                                text: ctrl.patientName !== ""
                                                    ? win.tr("guide_title_named", {name: ctrl.patientName})
                                                    : win.tr("guide_title_generic")
                                                color: "#38bdf8"; font.pixelSize: 14; font.bold: true
                                            }
                                            Text { text: win.tr("guide_step_1"); color: "#e2e8f0"; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                            Text { text: win.tr("guide_step_2"); color: "#e2e8f0"; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                            Text { text: win.tr("guide_step_3"); color: "#e2e8f0"; font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // ==================== REUSABLE COMPONENTS ====================

    component HalfPanel: Rectangle {
        id: hp
        property string side: "left"
        property string sideLabel: ""
        property var items: []
        property bool isKeyboard: false
        property bool isYesNo: false
        property bool isGazeActive: false
        property bool isScanActive: false
        property real progress: 0.0
        property color defaultAccent: "#38bdf8"
        signal picked()

        property color singleAccent: (items.length === 1 && items[0].accent) ? items[0].accent : defaultAccent
        property bool lit: isGazeActive || isScanActive

        property var kbWords: isKeyboard ? items.filter(function(x) { return x.kind === "word" }) : []
        property var kbLetters: isKeyboard ? items.filter(function(x) { return x.kind === "letter" }) : []
        property var kbActions: isKeyboard ? items.filter(function(x) { return x.kind === "action" }) : []

        radius: 24
        color: lit ? "#142038" : "#0e1525"
        border.color: lit ? singleAccent : "#1e293b"
        border.width: lit ? 5 : 2
        clip: true

        // Outer edge dwell progress bar + Fixed Gaze Anchor Target Dot
        Rectangle {
            anchors.top: parent.top; anchors.bottom: parent.bottom
            anchors.left: hp.side === "left" ? parent.left : undefined
            anchors.right: hp.side === "right" ? parent.right : undefined
            width: 58
            color: hp.lit ? "#101b30" : "#0b1220"

            Rectangle {
                anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                height: parent.height * (hp.isGazeActive ? hp.progress : (hp.isScanActive ? 1.0 : 0.0))
                color: hp.singleAccent
                opacity: 0.35
                Behavior on height { NumberAnimation { duration: 45 } }
            }

            Item {
                anchors.centerIn: parent
                width: 48; height: 48

                Rectangle {
                    anchors.centerIn: parent
                    width: 44; height: 44; radius: 22
                    color: "transparent"
                    border.color: hp.lit ? hp.singleAccent : "#475569"
                    border.width: hp.lit ? 3.5 : 2
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: hp.isGazeActive ? (14 + 28 * hp.progress) : 14
                    height: width; radius: width / 2
                    color: hp.lit ? hp.singleAccent : "#94a3b8"
                    opacity: hp.isGazeActive ? 0.92 : 0.75
                    Behavior on width { NumberAnimation { duration: 45 } }
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: 8; height: 8; radius: 4
                    color: "#ffffff"
                }
            }
        }

        Rectangle {
            anchors.fill: parent
            color: hp.singleAccent
            opacity: hp.isGazeActive ? (0.06 + 0.16 * hp.progress) : (hp.isScanActive ? 0.10 : 0.0)
        }

        ColumnLayout {
            anchors.fill: parent
            anchors.leftMargin: hp.side === "left" ? 74 : 20
            anchors.rightMargin: hp.side === "right" ? 74 : 20
            anchors.topMargin: 18
            anchors.bottomMargin: 18
            spacing: 14

            Text {
                Layout.fillWidth: true
                text: hp.sideLabel
                color: hp.lit ? "#ffffff" : "#94a3b8"
                font.pixelSize: hp.isKeyboard ? 24 : 18
                font.bold: true
                font.letterSpacing: 1.2
                horizontalAlignment: hp.side === "left" ? Text.AlignLeft : Text.AlignRight
            }

            // CASE 1: Single massive item
            Item {
                visible: hp.items.length === 1
                Layout.fillWidth: true
                Layout.fillHeight: true

                ColumnLayout {
                    anchors.centerIn: parent
                    width: parent.width - 20
                    spacing: 12

                    Text {
                        Layout.fillWidth: true
                        text: hp.items.length === 1 ? (hp.items[0].label || "") : ""
                        color: hp.isYesNo ? hp.singleAccent : "#ffffff"
                        font.pixelSize: hp.isYesNo ? 96 : (hp.isKeyboard && (hp.items[0].label || "").length === 1 ? 110 : 54)
                        font.bold: true
                        horizontalAlignment: Text.AlignHCenter
                        wrapMode: Text.WordWrap
                    }
                    Text {
                        visible: hp.items.length === 1 && (hp.items[0].subtitle || "") !== ""
                        Layout.fillWidth: true
                        text: hp.items.length === 1 ? (hp.items[0].subtitle || "") : ""
                        color: "#94a3b8"; font.pixelSize: 22
                        horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                    }
                }
            }

            // CASE 2: Non-keyboard card list
            GridLayout {
                visible: !hp.isKeyboard && hp.items.length > 1
                Layout.fillWidth: true; Layout.fillHeight: true
                columns: hp.items.length <= 2 ? 1 : 2
                rowSpacing: 14; columnSpacing: 14

                Repeater {
                    model: (!hp.isKeyboard && hp.items.length > 1) ? hp.items : []
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true; Layout.fillHeight: true
                        radius: 18; color: "#151f33"
                        border.color: modelData.accent || "#334155"; border.width: 2.5

                        ColumnLayout {
                            anchors.centerIn: parent; width: parent.width - 20; spacing: 6
                            Text {
                                Layout.fillWidth: true
                                text: modelData.label || ""
                                color: "#f8fafc"
                                font.pixelSize: hp.items.length <= 2 ? 36 : 24
                                font.bold: true
                                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                            }
                            Text {
                                visible: (modelData.subtitle || "") !== ""
                                Layout.fillWidth: true
                                text: modelData.subtitle || ""
                                color: "#94a3b8"; font.pixelSize: 15
                                horizontalAlignment: Text.AlignHCenter; wrapMode: Text.WordWrap
                            }
                        }
                    }
                }
            }

            // CASE 3: CLEAN 3-ZONE ALPHABETICAL KEYBOARD
            ColumnLayout {
                visible: hp.isKeyboard && hp.items.length > 1
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 14

                ColumnLayout {
                    visible: hp.kbWords.length > 0
                    Layout.fillWidth: true
                    Layout.fillHeight: hp.kbLetters.length === 0 && hp.kbActions.length === 0
                    spacing: 8
                    Text {
                        text: win.tr("kb_suggested_words")
                        color: "#4ade80"; font.pixelSize: 13; font.bold: true; font.letterSpacing: 1.0
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: hp.kbLetters.length === 0 && hp.kbActions.length === 0
                        spacing: 12
                        Repeater {
                            model: hp.kbWords
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.fillHeight: hp.kbLetters.length === 0 && hp.kbActions.length === 0
                                Layout.preferredHeight: hp.kbLetters.length === 0 ? 180 : 66
                                radius: 16
                                color: "#064e3b"
                                border.color: "#22c55e"
                                border.width: 2.5
                                Text {
                                    anchors.centerIn: parent
                                    text: modelData.label || ""
                                    color: "#ffffff"
                                    font.pixelSize: hp.kbLetters.length === 0 ? 44 : 26
                                    font.bold: true
                                }
                            }
                        }
                    }
                }

                GridLayout {
                    visible: hp.kbLetters.length > 0
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    columns: hp.kbLetters.length <= 3 ? hp.kbLetters.length : (hp.kbLetters.length <= 6 ? 3 : 4)
                    rowSpacing: 12
                    columnSpacing: 12

                    Repeater {
                        model: hp.kbLetters
                        delegate: Rectangle {
                            required property var modelData
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: 16
                            color: "#151f33"
                            border.color: "#38bdf8"
                            border.width: 2
                            Text {
                                anchors.centerIn: parent
                                text: modelData.label || ""
                                color: "#f8fafc"
                                font.pixelSize: hp.kbLetters.length <= 3 ? 64 : (hp.kbLetters.length <= 6 ? 48 : 38)
                                font.bold: true
                            }
                        }
                    }
                }

                ColumnLayout {
                    visible: hp.kbActions.length > 0
                    Layout.fillWidth: true
                    Layout.fillHeight: hp.kbLetters.length === 0
                    spacing: 12
                    Text {
                        text: win.tr("kb_actions_header")
                        color: "#94a3b8"; font.pixelSize: 13; font.bold: true; font.letterSpacing: 1.0
                    }
                    GridLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: hp.kbLetters.length === 0
                        columns: 1
                        rowSpacing: 14
                        Repeater {
                            model: hp.kbActions
                            delegate: Rectangle {
                                required property var modelData
                                Layout.fillWidth: true
                                Layout.fillHeight: hp.kbLetters.length === 0
                                Layout.preferredHeight: hp.kbLetters.length === 0 ? 110 : 58
                                radius: 16
                                color: modelData.value === "__SPEAK__" ? "#065f46"
                                     : (modelData.value === "__HOME__" ? "#1e293b" : "#1e1b4b")
                                border.color: modelData.accent || "#818cf8"
                                border.width: 2.5
                                ColumnLayout {
                                    anchors.centerIn: parent
                                    spacing: 4
                                    Text {
                                        Layout.alignment: Qt.AlignHCenter
                                        text: modelData.label || ""
                                        color: "#ffffff"
                                        font.pixelSize: hp.kbLetters.length === 0 ? 32 : 20
                                        font.bold: true
                                        horizontalAlignment: Text.AlignHCenter
                                    }
                                    Text {
                                        visible: (modelData.subtitle || "") !== ""
                                        Layout.alignment: Qt.AlignHCenter
                                        text: modelData.subtitle || ""
                                        color: "#94a3b8"
                                        font.pixelSize: 15
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: hp.picked()
        }
    }

    component ModeChip: Button {
        id: chip
        property bool active: false
        Layout.fillWidth: true
        implicitHeight: 40
        background: Rectangle {
            radius: 10
            color: chip.active ? "#0369a1" : "#1e293b"
            border.color: chip.active ? "#38bdf8" : "#334155"
            border.width: chip.active ? 2 : 1
        }
        contentItem: Text {
            text: chip.text
            color: chip.active ? "#ffffff" : "#cbd5e1"
            font.pixelSize: 13
            font.bold: true
            elide: Text.ElideRight
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
        }
    }

    component MeterRow: RowLayout {
        id: mr
        property string label: ""
        property real value: 0.0
        property color barColor: "#38bdf8"
        Layout.fillWidth: true
        spacing: 10

        Text { text: mr.label; color: "#94a3b8"; font.pixelSize: 12; Layout.preferredWidth: 130 }
        Rectangle {
            Layout.fillWidth: true; height: 12; radius: 6; color: "#1e293b"
            Rectangle {
                width: parent.width * Math.max(0, Math.min(1, mr.value))
                height: parent.height; radius: 6; color: mr.barColor
            }
        }
    }

    component GearIcon: Canvas {
        id: gear
        property color iconColor: "#f8fafc"
        onIconColorChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var cx = width / 2
            var cy = height / 2
            var rOuter = Math.min(width, height) * 0.46
            var rInner = rOuter * 0.72
            var rHole = rOuter * 0.34
            var teeth = 8

            ctx.fillStyle = iconColor
            ctx.beginPath()
            for (var i = 0; i < teeth; i++) {
                var a0 = (i / teeth) * Math.PI * 2
                var step = (Math.PI * 2) / teeth
                var a1 = a0 + step * 0.18
                var a2 = a0 + step * 0.32
                var a3 = a0 + step * 0.68
                var a4 = a0 + step * 0.82
                if (i === 0)
                    ctx.moveTo(cx + Math.cos(a0) * rInner, cy + Math.sin(a0) * rInner)
                else
                    ctx.lineTo(cx + Math.cos(a0) * rInner, cy + Math.sin(a0) * rInner)
                ctx.lineTo(cx + Math.cos(a1) * rOuter, cy + Math.sin(a1) * rOuter)
                ctx.lineTo(cx + Math.cos(a2) * rOuter, cy + Math.sin(a2) * rOuter)
                ctx.lineTo(cx + Math.cos(a3) * rInner, cy + Math.sin(a3) * rInner)
                ctx.lineTo(cx + Math.cos(a4) * rInner, cy + Math.sin(a4) * rInner)
            }
            ctx.closePath()
            ctx.fill()

            ctx.globalCompositeOperation = "destination-out"
            ctx.beginPath()
            ctx.arc(cx, cy, rHole, 0, Math.PI * 2)
            ctx.fill()
        }
    }

    component GlobeIcon: Canvas {
        id: globe
        property color iconColor: "#f8fafc"
        onIconColorChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var cx = width / 2
            var cy = height / 2
            var r = Math.min(width, height) * 0.43

            ctx.strokeStyle = iconColor
            ctx.lineWidth = Math.max(1.4, r * 0.18)

            // Outer circle
            ctx.beginPath()
            ctx.arc(cx, cy, r, 0, Math.PI * 2)
            ctx.stroke()

            // Equator
            ctx.beginPath()
            ctx.moveTo(cx - r, cy)
            ctx.lineTo(cx + r, cy)
            ctx.stroke()

            // Meridian ellipse
            ctx.save()
            ctx.translate(cx, cy)
            ctx.scale(0.48, 1.0)
            ctx.beginPath()
            ctx.arc(0, 0, r, 0, Math.PI * 2)
            ctx.stroke()
            ctx.restore()
        }
    }

    component EyeIcon: Canvas {
        id: eyeIc
        property color iconColor: "#f8fafc"
        onIconColorChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var w = width
            var h = height
            var cy = h / 2

            ctx.strokeStyle = iconColor
            ctx.fillStyle = iconColor
            ctx.lineWidth = Math.max(1.5, h * 0.13)

            ctx.beginPath()
            ctx.moveTo(w * 0.08, cy)
            ctx.quadraticCurveTo(w * 0.5, h * 0.02, w * 0.92, cy)
            ctx.quadraticCurveTo(w * 0.5, h * 0.98, w * 0.08, cy)
            ctx.closePath()
            ctx.stroke()

            ctx.beginPath()
            ctx.arc(w * 0.5, cy, h * 0.22, 0, Math.PI * 2)
            ctx.fill()
        }
    }

    component UnlockOptionRow: Rectangle {
        id: opt
        property string title: ""
        property string description: ""
        property bool active: false
        signal selected()

        Layout.fillWidth: true
        Layout.preferredHeight: optRow.implicitHeight + 20
        radius: 10
        color: opt.active ? "#0b2a4a" : "#0b1120"
        border.color: opt.active ? "#38bdf8" : "#1e293b"
        border.width: opt.active ? 2 : 1

        RowLayout {
            id: optRow
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 10
            spacing: 12

            Rectangle {
                width: 18; height: 18; radius: 9
                Layout.alignment: Qt.AlignVCenter
                color: "transparent"
                border.color: opt.active ? "#38bdf8" : "#475569"
                border.width: 2
                Rectangle {
                    anchors.centerIn: parent
                    visible: opt.active
                    width: 8; height: 8; radius: 4
                    color: "#38bdf8"
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Text {
                    Layout.fillWidth: true
                    text: opt.title
                    color: opt.active ? "#ffffff" : "#e2e8f0"
                    font.pixelSize: 13; font.bold: true
                    wrapMode: Text.WordWrap
                }
                Text {
                    Layout.fillWidth: true
                    text: opt.description
                    color: opt.active ? "#bae6fd" : "#94a3b8"
                    font.pixelSize: 12
                    wrapMode: Text.WordWrap
                }
            }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: opt.selected()
        }
    }
}
