import { Blocks, Code2, Cpu, FolderOpen, Info } from "lucide-react";
import { Dialog, DialogBody, DialogClose, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "./ui/dialog";
import { Button } from "./ui/button";
import robotvasfLogo from "../../../ser/ui/assets/logo.png";
import robotvasfVertical from "../../../ser/ui/assets/logo_quadrada.png";

export function HelpDialog({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  return <Dialog open={open} onOpenChange={onOpenChange}><DialogContent className="sm:max-w-xl">
    <DialogHeader icon={Info}><DialogTitle>Sobre o RobotVASF</DialogTitle><DialogDescription>Programação visual para criar, testar e executar projetos no SER.</DialogDescription></DialogHeader>
    <DialogBody className="space-y-4">
      <div className="flex items-center justify-center gap-4">
        <img src={robotvasfVertical} alt="Marca vertical RobotVASF, original do SER" className="h-24 w-auto" />
        <img src={robotvasfLogo} alt="RobotVASF" className="h-20 w-auto max-w-[60%] object-contain" />
      </div>
      <div className="spw-dialog-card flex items-center gap-3"><Blocks className="size-10 shrink-0 text-primary" /><div><p className="font-semibold">Dos blocos ao robô</p><p className="mt-1 text-sm text-muted-foreground">Monte seu programa no editor Blockly e acompanhe o código Python gerado.</p></div></div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="spw-dialog-card space-y-2"><FolderOpen className="size-5 text-primary" /><h3 className="text-sm font-semibold">Seus projetos</h3><p className="text-sm text-muted-foreground">Projetos e abas abertas são restaurados neste navegador. Escolha Salvar em para guardar um projeto no SER.</p></div>
        <div className="spw-dialog-card space-y-2"><Cpu className="size-5 text-primary" /><h3 className="text-sm font-semibold">Execução no SER</h3><p className="text-sm text-muted-foreground">Conecte o dispositivo, associe os módulos e execute. Consulte o log pelo menu Ver.</p></div>
      </div>
      <p className="flex items-center gap-2 text-xs text-muted-foreground"><Code2 className="size-4" />O código Python está disponível em Ver → Código Python.</p>
    </DialogBody>
    <DialogFooter><DialogClose asChild><Button variant="outline">Fechar</Button></DialogClose></DialogFooter>
  </DialogContent></Dialog>;
}
