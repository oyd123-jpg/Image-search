import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs

Window {
    id: root
    width: 1080
    height: 650
    minimumWidth: 900
    minimumHeight: 520
    visible: true
    color: "#F4F4F2"
    title: qsTr("appfile")

    // ===== 变体：标准（yellow / neutral / standard / contours / full）=====
    // 纸 #F4F4F2、板 #FFFFFF、墨 #161616、唯一强调色 #FFFA00（只做填充）
    property bool searched: false

    FontLoader {
        id: saira
        source: "fonts/Saira.ttf"
    }
    readonly property string uiFont: saira.status === FontLoader.Ready ? saira.name : "Microsoft YaHei"

    // 建库分段进度状态
    readonly property bool unknownProgress: backend.building && backend.buildSent <= 0
    readonly property real buildFrac: (backend.building && backend.buildSent > 0)
                                      ? Math.min(1, backend.buildDone / backend.buildSent) : 0
    property int unknownPhase: 0
    readonly property string buildReadout: {
        if (backend.buildSent <= 0)
            return "---%"
        return pad3(Math.min(100, Math.round(backend.buildDone * 100 / backend.buildSent))) + "%"
    }

    function pad3(n) {
        return n < 10 ? "00" + n : (n < 100 ? "0" + n : "" + n)
    }
    function no3(i) {
        return pad3(i + 1)
    }
    function segLit(i) {
        if (root.unknownProgress) {
            var start = root.unknownPhase
            return i >= start && i < start + 4
        }
        return i < Math.round(root.buildFrac * 24)
    }

    Timer {
        interval: 90
        repeat: true
        running: root.unknownProgress
        onTriggered: root.unknownPhase = (root.unknownPhase + 1) % 24
    }

    // 启动时检查上次选择的目录有没有库，没有就询问是否建库
    Component.onCompleted: {
        if (backend.imageDir.length > 0 && !backend.libraryExists())
            buildDialog.open()
    }

    function doSearch() {
        if (searchInput.text.trim().length === 0) {
            backend.findText(searchInput.text)   // 空输入交给后端提示
            return
        }
        root.searched = true
        backend.findText(searchInput.text)
    }

    // ===== 基础部件 =====
    // 右下角切角的块：表示可以按（圆角一律为 0）
    component CutPanel: Canvas {
        id: cp
        property color fill: "#E4E4E0"
        property color stroke: "transparent"
        property int cut: 8
        property real wipe: 0
        onFillChanged: requestPaint()
        onStrokeChanged: requestPaint()
        onCutChanged: requestPaint()
        onWipeChanged: requestPaint()
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onPaint: {
            var ctx = getContext("2d");
            var w = width, h = height, c = Math.min(cut, w, h);
            ctx.clearRect(0, 0, w, h);
            function path() {
                ctx.beginPath();
                ctx.moveTo(0, 0);
                ctx.lineTo(w, 0);
                ctx.lineTo(w, h - c);
                ctx.lineTo(w - c, h);
                ctx.lineTo(0, h);
                ctx.closePath();
            }
            path();
            ctx.fillStyle = fill;
            ctx.fill();
            if (wipe > 0.001) {
                var wp = w * Math.max(0, Math.min(1, wipe));
                ctx.save();
                path();
                ctx.clip();
                ctx.fillStyle = "#FFFA00";
                ctx.fillRect(0, 0, wp, h);
                if (wp < w) {                 // 前面带一条亮边扫过
                    ctx.fillStyle = "#FFFFFF";
                    ctx.fillRect(wp - 2, 0, 2, h);
                }
                ctx.restore();
            }
            if (stroke !== "transparent") {
                path();
                ctx.strokeStyle = stroke;
                ctx.lineWidth = 1;
                ctx.stroke();
            }
        }
    }

    // 切角按钮：默认浅灰/墨底，悬停时黄色从左擦入，按下略微下沉
    component EfButton: Button {
        id: b
        property bool primary: false
        property bool ghost: false        // 深色命令栏上的按钮
        property int cut: 8
        property color baseColor: ghost ? "#2E2E2E" : (primary ? "#161616" : "#E4E4E0")
        property color labelColor: ghost ? "#EDEDED" : ((primary && !(b.hovered || b.down)) ? "#FFFFFF" : "#161616")
        implicitWidth: 96
        implicitHeight: 40
        font.family: root.uiFont
        font.pixelSize: 14
        font.weight: Font.Bold
        scale: b.down ? 0.985 : 1.0
        Behavior on scale { NumberAnimation { duration: 100 } }
        background: CutPanel {
            fill: b.enabled ? b.baseColor : (b.ghost ? "#222222" : "#EDEDEA")
            cut: b.cut
            wipe: (b.hovered || b.down) && b.enabled ? 1 : 0
            Behavior on wipe { NumberAnimation { duration: 280; easing.type: Easing.InOutQuad } }
        }
        contentItem: Text {
            text: b.text
            font: b.font
            color: !b.enabled ? "#9A9A96" : ((b.hovered || b.down) ? "#161616" : b.labelColor)
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            leftPadding: 12
            rightPadding: 12 + b.cut * 0.5
        }
    }

    // 眉标：宽体大写英文小字（上面一行）
    component Eyebrow: Text {
        color: "#5C5C5C"
        font.family: root.uiFont
        font.pixelSize: 11
        font.weight: Font.DemiBold
        font.letterSpacing: 1.6
        font.capitalization: Font.AllUppercase
    }

    // 字段：宽体小字
    component FieldText: Text {
        color: "#5C5C5C"
        font.family: root.uiFont
        font.pixelSize: 13
        font.weight: Font.DemiBold
        font.letterSpacing: 0.4
    }

    // 45° 斜线纹（墨 22%）
    component HatchFill: Canvas {
        property color lineColor: "#38161616"
        onPaint: {
            var ctx = getContext("2d");
            var w = width, h = height;
            ctx.clearRect(0, 0, w, h);
            ctx.strokeStyle = lineColor;
            ctx.lineWidth = 1.5;
            for (var x = -h; x < w + h; x += 9.2) {
                ctx.beginPath();
                ctx.moveTo(x, h);
                ctx.lineTo(x + h, 0);
                ctx.stroke();
            }
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    // ===== 背景：纸色 + 两角极淡等高线（墨 9%，不闭合）=====
    Rectangle {
        anchors.fill: parent
        color: "#F4F4F2"
    }
    Canvas {
        id: contours
        anchors.fill: parent
        opacity: 0.09
        onPaint: {
            var ctx = getContext("2d");
            var w = width, h = height;
            ctx.clearRect(0, 0, w, h);
            ctx.strokeStyle = "#161616";
            ctx.lineWidth = 1;
            function bundle(cx, cy, r0, count, gap, a0, a1, wobble) {
                for (var k = 0; k < count; ++k) {
                    var r = r0 + k * gap;
                    ctx.globalAlpha = 1.0 - k / (count + 2);
                    ctx.beginPath();
                    var steps = 64;
                    for (var s = 0; s <= steps; ++s) {
                        var t = s / steps;
                        var a = a0 + (a1 - a0) * t;
                        var rr = r + Math.sin(a * 3.1 + k * 0.4) * wobble * Math.sin(t * Math.PI);
                        var x = cx + Math.cos(a) * rr;
                        var y = cy + Math.sin(a) * rr;
                        if (s === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
                    }
                    ctx.stroke();
                }
            }
            bundle(w + 40, -60, 120, 12, 15, Math.PI * 0.60, Math.PI * 1.04, 20);   // 右上角一大片
            bundle(-30, h + 30, 70, 9, 14, -Math.PI * 0.62, -Math.PI * 0.03, 12);     // 左下角一小片
        }
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
    }

    // ===== 顶部三色条：3px，品红 / 黄 / 薄荷绿，开场从左扫过 600ms =====
    Item {
        id: triStrip
        x: 0
        y: 0
        width: parent.width
        height: 3
        property real reveal: 0
        Rectangle {
            width: parent.width * triStrip.reveal
            height: 3
            clip: true
            color: "transparent"
            Row {
                width: root.width
                height: 3
                Rectangle { width: root.width / 3; height: 3; color: "#FF00F0" }
                Rectangle { width: root.width / 3; height: 3; color: "#FFFA00" }
                Rectangle { width: root.width / 3; height: 3; color: "#00FFA2" }
            }
        }
        Component.onCompleted: triAnim.start()
        NumberAnimation {
            id: triAnim
            target: triStrip
            property: "reveal"
            from: 0
            to: 1
            duration: 600
            easing.type: Easing.OutCubic
        }
    }

    // ===== 深色命令栏（两套主题都深色）=====
    Rectangle {
        id: cmdBar
        x: 0
        y: 3
        width: parent.width
        height: 48
        color: "#161616"

        Row {
            anchors.left: parent.left
            anchors.leftMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            spacing: 14

            Item {
                width: 28
                height: 28
                anchors.verticalCenter: parent.verticalCenter
                CutPanel {
                    anchors.fill: parent
                    fill: "#FFFA00"
                    cut: 6
                }
                Text {
                    anchors.centerIn: parent
                    text: "A"
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 16
                    font.weight: Font.ExtraBold
                }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "APPFILE"
                color: "#EDEDED"
                font.family: root.uiFont
                font.pixelSize: 16
                font.weight: Font.ExtraBold
                font.letterSpacing: 1.6
            }
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 1
                height: 20
                color: "#3A3A3A"
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: backend.text
                color: "#EDEDED"
                font.family: root.uiFont
                font.pixelSize: 13
                font.weight: Font.DemiBold
            }
            EfButton {
                ghost: true
                cut: 6
                width: 94
                height: 30
                font.pixelSize: 12
                text: backend.modelRunning ? "关闭模型" : "重连模型"
                onClicked: backend.modelRunning ? backend.stopModel() : backend.startModel()
            }
        }

        EfButton {
            ghost: true
            cut: 7
            text: "设置"
            width: 76
            height: 30
            font.pixelSize: 13
            anchors.right: parent.right
            anchors.rightMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            onClicked: settingsDialog.open()
        }
    }

    // ===== 首屏标题区（第一次搜索前显示，搜索后隐去）=====
    Item {
        id: hero
        x: searchBar.x
        width: searchBar.width
        height: heroCol.implicitHeight
        y: searchBar.y - height - 30
        opacity: root.searched ? 0 : 1
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 160; easing.type: Easing.InOutQuad } }

        Column {
            id: heroCol
            spacing: 0

            Eyebrow { text: "// IMAGE SEARCH" }
            Item { width: 1; height: 10 }
            Text {
                text: "以文搜图"
                color: "#161616"
                font.family: root.uiFont
                font.pixelSize: 44
                font.weight: Font.ExtraBold
                font.letterSpacing: 2
            }
            Item { width: 1; height: 14 }
            // 马克笔一句（全页仅此一处）
            Item {
                width: markText.implicitWidth + 14
                height: markText.implicitHeight + 6
                Rectangle {
                    anchors.fill: parent
                    color: "#8CFFFA00"
                }
                Text {
                    id: markText
                    x: 7
                    anchors.verticalCenter: parent.verticalCenter
                    text: "用一句话找到那张图"
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 15
                    font.weight: Font.Bold
                }
            }
            Item { width: 1; height: 20 }
            Row {
                spacing: 10
                FieldText { text: "图库"; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 320
                    text: backend.imageDir.length > 0 ? backend.imageDir : "未选择目录"
                    color: backend.imageDir.length > 0 ? "#161616" : "#5C5C5C"
                    elide: Text.ElideMiddle
                    font.family: root.uiFont
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                FieldText { text: "│"; anchors.verticalCenter: parent.verticalCenter }
                FieldText { text: "阈值"; anchors.verticalCenter: parent.verticalCenter }
                FieldText { text: backend.threshold.toFixed(2); color: "#161616"; anchors.verticalCenter: parent.verticalCenter }
            }
        }
    }

    // ===== 搜索框：白底细框，前缀 //，聚焦时下边变 2px 墨线；首次搜索前居中，搜索后移到顶部居中 =====
    Rectangle {
        id: searchBar
        width: Math.min(parent.width - 500, 620)
        height: 50
        radius: 0
        color: "#FFFFFF"
        border.width: 1
        border.color: searchInput.activeFocus ? "#161616" : "#D9D9D6"

        x: (parent.width - width) / 2
        y: root.searched ? 64 : (parent.height - height) / 2 - 18
        Behavior on y { NumberAnimation { duration: 280; easing.type: Easing.InOutQuad } }

        // 聚焦时的 2px 墨色下划线
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 2
            color: "#161616"
            visible: searchInput.activeFocus
        }

        Text {
            id: searchPrefix
            anchors.left: parent.left
            anchors.leftMargin: 16
            anchors.verticalCenter: parent.verticalCenter
            text: "//"
            color: searchInput.activeFocus ? "#161616" : "#5C5C5C"
            font.family: root.uiFont
            font.pixelSize: 16
            font.weight: Font.Bold
            font.letterSpacing: 1
        }

        TextField {
            id: searchInput
            anchors.left: searchPrefix.right
            anchors.leftMargin: 10
            anchors.right: searchBtn.left
            anchors.rightMargin: 10
            anchors.verticalCenter: parent.verticalCenter
            height: parent.height - 6
            placeholderText: "输入文字描述图片内容，回车搜索"
            placeholderTextColor: "#8A8A86"
            color: "#161616"
            font.family: root.uiFont
            font.pixelSize: 16
            verticalAlignment: TextInput.AlignVCenter
            background: Rectangle { color: "transparent" }
            onAccepted: root.doSearch()
        }

        EfButton {
            id: searchBtn
            primary: true
            cut: 10
            text: "搜索"
            width: 104
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.rightMargin: -1
            anchors.topMargin: -1
            anchors.bottomMargin: -1
            onClicked: root.doSearch()
        }
    }

    // ===== 结果标题：眉标 + 中文粗体 + 右侧真实字段 + 底部墨线 =====
    Item {
        id: resultsHead
        x: 40
        y: 130
        width: root.width - 80
        height: headCol.implicitHeight + 12
        opacity: root.searched ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 280; easing.type: Easing.OutCubic } }

        Column {
            id: headCol
            width: resultsHead.width
            spacing: 0
            Eyebrow { text: "// RESULTS" }
            Item { width: 1; height: 4 }
            Item {
                width: parent.width
                height: resultsTitle.implicitHeight
                Text {
                    id: resultsTitle
                    text: "搜索结果"
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 24
                    font.weight: Font.Bold
                }
                FieldText {
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    text: "共 " + backend.resultPaths.length + " 张  │  阈值 " + backend.threshold.toFixed(2)
                }
            }
        }
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#161616"
        }
    }

    // ===== 结果网格：3:4 方格，直角细线，逐张亮起 =====
    GridView {
        id: resultGrid
        anchors.top: parent.top
        anchors.topMargin: 200
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.leftMargin: 40
        anchors.rightMargin: 40
        anchors.bottomMargin: 24
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        model: backend.resultPaths
        opacity: root.searched ? 1 : 0
        visible: opacity > 0
        Behavior on opacity { NumberAnimation { duration: 240; easing.type: Easing.OutCubic } }

        readonly property int columns: Math.max(1, Math.floor(width / 216))
        readonly property real cardW: cellWidth - 18
        cellWidth: width / columns
        cellHeight: cardW * 4 / 3 + 18

        delegate: Item {
            id: cell
            width: resultGrid.cardW
            height: resultGrid.cardW * 4 / 3
            property real appear: 0
            property bool hovered: false
            opacity: appear
            transform: Translate { y: (1 - cell.appear) * 10 }

            Component.onCompleted: {
                openPause.duration = Math.min(index, 8) * 38
                openAnim.start()
            }
            SequentialAnimation {
                id: openAnim
                PauseAnimation { id: openPause; duration: 0 }
                NumberAnimation {
                    target: cell
                    property: "appear"
                    from: 0
                    to: 1
                    duration: 320
                    easing.type: Easing.OutExpo
                }
            }

            Rectangle {
                anchors.fill: parent
                color: "#E4E4E0"
                border.width: 1
                border.color: cell.hovered ? "#161616" : "#D9D9D6"
                clip: true

                Image {
                    id: thumb
                    anchors.fill: parent
                    // 用 fromLocalFile 生成 URL，中文/空格/特殊字符路径才不会加载失败
                    source: backend.localFileUrl(modelData)
                    sourceSize.width: 320
                    sourceSize.height: 427
                    fillMode: Image.PreserveAspectCrop
                    asynchronous: true
                    cache: false
                }

                Text {
                    anchors.centerIn: parent
                    visible: thumb.status === Image.Error
                    text: "无法加载"
                    color: "#5C5C5C"
                    font.family: root.uiFont
                    font.pixelSize: 14
                }

                // 底部信息条：编号标签 + 相似度；悬停变黄
                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 30
                    color: cell.hovered ? "#FFFA00" : "#161616"

                    Text {
                        x: 10
                        anchors.verticalCenter: parent.verticalCenter
                        text: "No." + no3(index)
                        color: cell.hovered ? "#161616" : "#FFFFFF"
                        font.family: root.uiFont
                        font.pixelSize: 12
                        font.weight: Font.Bold
                        font.letterSpacing: 1
                    }
                    Text {
                        anchors.right: parent.right
                        anchors.rightMargin: 10
                        anchors.verticalCenter: parent.verticalCenter
                        text: backend.resultScores[index].toFixed(4)
                        color: cell.hovered ? "#161616" : "#EDEDED"
                        font.family: root.uiFont
                        font.pixelSize: 13
                        font.weight: Font.Bold
                        font.letterSpacing: 0.6
                    }
                }

                HoverHandler {
                    onHoveredChanged: cell.hovered = hovered
                }
            }

            ToolTip.visible: cell.hovered
            ToolTip.delay: 450
            ToolTip.text: modelData
        }
    }

    // ===== 空状态：细线框铺斜线纹 + 一句完整的话 =====
    Item {
        id: emptyState
        visible: root.searched && backend.resultPaths.length === 0
        x: 40
        y: 204
        width: root.width - 80
        height: 210

        Rectangle {
            anchors.fill: parent
            color: "#F4F4F2"
            border.width: 1
            border.color: "#161616"
            clip: true

            HatchFill { anchors.fill: parent }

            Rectangle {
                anchors.centerIn: parent
                width: emptyText.implicitWidth + 56
                height: emptyText.implicitHeight + 36
                color: "#F4F4F2"

                Text {
                    id: emptyText
                    anchors.centerIn: parent
                    text: "没有找到相似度高于阈值的图片。\n可以调低相似度阈值，或者换一句描述再搜索。"
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 15
                    lineHeight: 1.5
                    horizontalAlignment: Text.AlignHCenter
                }
            }
            EfButton {
                anchors.right: parent.right
                anchors.rightMargin: 14
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 14
                width: 104
                height: 36
                text: "调整阈值"
                onClicked: settingsDialog.open()
            }
        }
    }

    // ===== 建库进度：24 格分段条 + 读数，放在底部居中 =====
    Item {
        id: buildProgress
        visible: backend.building
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        width: 520
        height: progCol.implicitHeight + 32
        z: 15

        Rectangle {
            anchors.fill: parent
            color: "#FFFFFF"
            border.width: 1
            border.color: "#161616"
        }

        Column {
            id: progCol
            x: 16
            y: 16
            width: parent.width - 32
            spacing: 10

            Item {
                width: parent.width
                height: 16
                Eyebrow {
                    anchors.left: parent.left
                    anchors.verticalCenter: parent.verticalCenter
                    text: "// BUILDING / 建库中"
                }
                FieldText {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: root.buildReadout
                    color: "#161616"
                }
            }
            Row {
                id: segBar
                width: parent.width
                height: 8
                spacing: 2
                Repeater {
                    model: 24
                    Rectangle {
                        width: (segBar.width - 23 * 2) / 24
                        height: 8
                        color: root.segLit(index) ? "#FFFA00" : "#E4E4E0"
                    }
                }
            }
            Text {
                width: parent.width
                text: backend.buildMessage
                color: "#161616"
                font.family: root.uiFont
                font.pixelSize: 13
                elide: Text.ElideRight
            }
        }
    }

    // ===== 建库结果提示条：深色条 + 左侧 6px 黄条，从左擦入 =====
    Item {
        id: buildToast
        visible: !backend.building && backend.buildMessage.length > 0
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 24
        width: toastText.implicitWidth + 50
        height: 44
        z: 20
        property real reveal: 0
        onVisibleChanged: reveal = visible ? 1 : 0
        Behavior on reveal { NumberAnimation { duration: 280; easing.type: Easing.InOutQuad } }

        Rectangle {
            width: parent.width * buildToast.reveal
            height: parent.height
            clip: true
            color: "#161616"

            Rectangle {
                width: 6
                height: parent.height
                color: "#FFFA00"
            }
            Text {
                id: toastText
                x: 18
                anchors.verticalCenter: parent.verticalCenter
                text: backend.buildMessage
                color: "#EDEDED"
                font.family: root.uiFont
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
        }
    }

    // ===== 选择图片目录的系统弹窗 =====
    FolderDialog {
        id: folderDialog
        title: "选择图片目录"
        currentFolder: backend.imageDir.length > 0 ? backend.localFileUrl(backend.imageDir) : ""
        onAccepted: backend.imageDir = selectedFolder.toString()
    }

    // ===== 对话框通用外观（白板 + 顶边粗墨页签 + 右下切角）=====
    component DialogFrame: Item {
        CutPanel {
            anchors.fill: parent
            fill: "#FFFFFF"
            cut: 26
        }
        Rectangle {
            width: parent.width * 0.14
            height: 5
            color: "#161616"
        }
    }

    // ===== 没有库时的询问弹窗 =====
    Dialog {
        id: buildDialog
        title: "提示"
        header: null
        modal: true
        width: 540
        padding: 28
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        background: DialogFrame {}
        Overlay.modal: Rectangle { color: "#80161616" }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 280; easing.type: Easing.InOutQuad } }
        exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 180; easing.type: Easing.InOutQuad } }

        contentItem: Column {
            width: buildDialog.availableWidth
            spacing: 0

            Eyebrow { text: "// LIBRARY" }
            Item { width: 1; height: 8 }
            Text {
                text: "还没有图库"
                color: "#161616"
                font.family: root.uiFont
                font.pixelSize: 22
                font.weight: Font.Bold
            }
            Item { width: 1; height: 14 }
            Text {
                width: parent.width
                wrapMode: Text.WrapAnywhere
                color: "#161616"
                font.family: root.uiFont
                font.pixelSize: 15
                lineHeight: 1.5
                text: "当前图片目录还没有向量库或路径库：\n" + backend.imageDir + "\n是否现在建库？将扫描该文件夹下的所有图片。"
            }
            Item { width: 1; height: 22 }
            Item {
                width: parent.width
                height: 40
                Row {
                    anchors.right: parent.right
                    spacing: 10
                    EfButton {
                        text: "暂不"
                        width: 96
                        height: 40
                        onClicked: buildDialog.close()
                    }
                    EfButton {
                        primary: true
                        text: "建库"
                        width: 96
                        height: 40
                        onClicked: {
                            buildDialog.close()
                            settingsDialog.close()
                            backend.scanImages(backend.imageDir)
                        }
                    }
                }
            }
        }
    }

    // ===== 设置对话框：图片目录 + 建库 + 相似度阈值 =====
    Dialog {
        id: settingsDialog
        title: "设置"
        header: null
        modal: true
        width: 640
        padding: 30
        anchors.centerIn: Overlay.overlay
        standardButtons: Dialog.NoButton
        background: DialogFrame {}
        Overlay.modal: Rectangle { color: "#80161616" }
        enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 280; easing.type: Easing.InOutQuad } }
        exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 180; easing.type: Easing.InOutQuad } }

        contentItem: Column {
            width: settingsDialog.availableWidth
            spacing: 0

            Eyebrow { text: "// SETTINGS" }
            Item { width: 1; height: 6 }
            Text {
                text: "设置"
                color: "#161616"
                font.family: root.uiFont
                font.pixelSize: 30
                font.weight: Font.Bold
            }
            Item { width: 1; height: 22 }

            // 图片目录
            FieldText { text: "图片目录"; color: "#5C5C5C" }
            Item { width: 1; height: 8 }
            Row {
                spacing: 10
                TextField {
                    id: dirField
                    width: 356
                    height: 42
                    readOnly: true
                    text: backend.imageDir
                    placeholderText: "未选择图片目录"
                    placeholderTextColor: "#8A8A86"
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 14
                    verticalAlignment: TextInput.AlignVCenter
                    background: Rectangle {
                        radius: 0
                        color: "#FFFFFF"
                        border.color: dirField.activeFocus ? "#161616" : "#D9D9D6"
                        border.width: 1
                    }
                }
                EfButton {
                    text: "选择目录"
                    width: 100
                    height: 42
                    onClicked: folderDialog.open()
                }
                EfButton {
                    primary: true
                    text: "建库"
                    width: 100
                    height: 42
                    enabled: backend.imageDir.length > 0
                    onClicked: {
                        settingsDialog.close()
                        backend.scanImages(backend.imageDir)
                    }
                }
            }
            Item { width: 1; height: 22 }

            // 相似度阈值
            Row {
                width: parent.width
                FieldText {
                    text: "相似度阈值"
                    color: "#5C5C5C"
                    anchors.verticalCenter: parent.verticalCenter
                }
                Text {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: backend.threshold.toFixed(2)
                    color: "#161616"
                    font.family: root.uiFont
                    font.pixelSize: 15
                    font.weight: Font.Bold
                    font.letterSpacing: 0.8
                }
            }
            Item { width: 1; height: 8 }
            Slider {
                id: thrSlider
                width: parent.width
                height: 26
                from: 0
                to: 1
                stepSize: 0.01
                value: backend.threshold
                onMoved: backend.threshold = value

                background: Rectangle {
                    x: 0
                    y: (thrSlider.height - height) / 2
                    width: thrSlider.width
                    height: 4
                    color: "#E4E4E0"
                    Rectangle {
                        width: Math.round(thrSlider.visualPosition * thrSlider.width)
                        height: parent.height
                        color: "#161616"
                    }
                }
                handle: Rectangle {
                    x: thrSlider.visualPosition * (thrSlider.width - width)
                    y: (thrSlider.height - height) / 2
                    width: 10
                    height: 22
                    color: thrSlider.pressed ? "#FFFA00" : "#161616"
                    border.width: 1
                    border.color: "#161616"
                }
            }
            Item { width: 1; height: 6 }
            Text {
                width: parent.width
                wrapMode: Text.Wrap
                text: "只显示相似度大于该阈值的图片，修改后下次搜索生效。"
                color: "#5C5C5C"
                font.family: root.uiFont
                font.pixelSize: 12
            }
            Item { width: 1; height: 24 }

            Item {
                width: parent.width
                height: 42
                Row {
                    anchors.right: parent.right
                    spacing: 10
                    EfButton {
                        text: "关闭"
                        width: 96
                        height: 42
                        onClicked: settingsDialog.close()
                    }
                }
            }
        }
    }

    // 选了没有库的新目录时，设置里点完目录也弹窗询问
    Connections {
        target: backend
        function onLibraryMissing() {
            buildDialog.open()
        }
    }
}
