import QtQuick 2.15
import "../components"
ScreenContext {
    id:page;width:parent.width;spacing:10;requestKey:"settings"
    property bool running:(status.execution || {}).status === "running"
    MenuRow { title:"Reiniciar";subtitle:page.running ? "Pare o programa antes de reiniciar" : (page.responses.settings || {}).reboot_available ? "Reinicia o Raspberry Pi" : "Operação indisponível nesta sessão";iconName:"refresh";accent:"#fdba74";actionText:"Reiniciar";actionEnabled:!!(page.responses.settings || {}).reboot_available && !page.running;interactive:false;onActionActivated:page.screens.requestConfirm("reboot") }
    MenuRow { title:"Desligar";subtitle:page.running ? "Pare o programa antes de desligar" : (page.responses.settings || {}).poweroff_available ? "Encerra o sistema com segurança" : "Operação indisponível nesta sessão";iconName:"power";accent:"#fda4af";actionText:"Desligar";actionEnabled:!!(page.responses.settings || {}).poweroff_available && !page.running;interactive:false;onActionActivated:page.screens.requestConfirm("poweroff") }
}
