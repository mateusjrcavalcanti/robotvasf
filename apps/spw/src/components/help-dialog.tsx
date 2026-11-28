import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";

export function HelpDialog({
  open: helpOpen,
  onOpenChange: setHelpOpen,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Dialog open={helpOpen} onOpenChange={setHelpOpen}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Sobre o RobotVASF</DialogTitle>
          <DialogDescription>
            Editor de programação visual com Blockly e geração de código Python. Seus projetos ficam
            salvos neste navegador.
          </DialogDescription>
        </DialogHeader>
      </DialogContent>
    </Dialog>
  );
}
