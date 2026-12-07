import QtQuick 2.15
import "../components"
ScreenContext {
    id: page; width: parent.width; spacing: 12
    Repeater {
        model: [
            {label:"Conectividade", items:[{name:"Wi-Fi", icon:"wifi", color:"#7dd3fc", detail:"Redes e conexão"}, {name:"Bluetooth", icon:"bluetooth", color:"#93c5fd", detail:"Acesso do SPW e dispositivos"}]},
            {label:"Dispositivo e interface", items:[{name:"Dispositivo",icon:"device",color:"#c4b5fd",detail:"Nome e informações"},{name:"Som",icon:"volume",color:"#6ee7b7",detail:"Volume e teste de saída"},{name:"Tela",icon:"display",color:"#f9a8d4",detail:"Texto e inatividade"}]},
            {label:"Hardware",items:[{name:"Módulos",icon:"modules",color:"#fdba74",detail:"Sensores e atuadores"},{name:"Câmera e IA",icon:"camera",color:"#67e8f9",detail:"Câmera e modelos"},{name:"Orientação",icon:"orientation",color:"#a5b4fc",detail:"Inclinação e movimento"}]},
            {label:"Operação e suporte",items:[{name:"Execução",icon:"history",color:"#c4b5fd",detail:"Estado e histórico"},{name:"Diagnóstico",icon:"info",color:"#7dd3fc",detail:"Falhas, testes e desempenho"},{name:"Sobre",icon:"device",color:"#cbd5e1",detail:"Versão e plataforma"},{name:"Manutenção",icon:"power",color:"#fda4af",detail:"Reiniciar ou desligar"}]}
        ]
        Column {
            required property var modelData
            width: page.width; spacing: 6
            Text { text: modelData.label; color: Theme.muted; font.pixelSize: 13 * page.textScale; font.bold: true }
            Grid {
                width: parent.width; columns: width >= 680 && page.textScale === 1 ? 3 : 2; spacing: 8
                property real cellWidth: (width - (columns - 1) * spacing) / columns
                Repeater {
                    model: modelData.items
                    MenuRow { required property var modelData; width: parent.cellWidth; title: modelData.name; subtitle: modelData.detail; iconName: modelData.icon; accent: modelData.color; onActivated: page.screens.navigate(modelData.name) }
                }
            }
        }
    }
}
