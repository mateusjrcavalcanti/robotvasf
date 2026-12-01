import { useState } from "react";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "./ui/dialog";
import { importSerAsset, MAX_PROJECT_MEDIA, type ProjectAsset } from "../lib/ser-assets";

export function SerMediaDialog({ assets, onChange, onClose }: {
  assets: ProjectAsset[]; onChange: (assets: ProjectAsset[]) => void; onClose: () => void;
}) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose(); }}>
    <DialogContent>
      <DialogHeader><DialogTitle>Arquivos do programa</DialogTitle>
        <DialogDescription>PNG/JPEG, MP4 e WAV. Use o nome do arquivo no bloco. Até 32 MiB por arquivo e 64 MiB por programa. Os arquivos ficam neste navegador.</DialogDescription>
      </DialogHeader>
      <input aria-label="Adicionar arquivos de mídia" type="file" accept=".png,.jpg,.jpeg,.mp4,.wav" multiple disabled={busy}
        onChange={async event => {
          const files = Array.from(event.target.files ?? []);
          event.target.value = "";
          setBusy(true); setError("");
          try {
            let next = [...assets];
            for (const file of files) {
              const count = next.filter(asset => asset.name !== file.name);
              if (count.length >= 32 || count.reduce((sum, asset) => sum + asset.size, file.size) > MAX_PROJECT_MEDIA)
                throw Error("Limite de 32 arquivos ou 64 MiB excedido.");
              const imported = await importSerAsset(file);
              next = [...count, imported];
            }
            onChange(next);
          } catch (cause) { setError(cause instanceof Error ? cause.message : "Falha ao importar mídia."); }
          finally { setBusy(false); }
        }} />
      <ul className="grid max-h-72 gap-2 overflow-y-auto">
        {assets.map(asset => <li key={asset.name} className="flex items-center justify-between gap-3 text-sm">
          <span className="min-w-0 break-all">{asset.name} <small>({(asset.size / 1024).toFixed(0)} KiB)</small></span>
          <Button variant="outline" disabled={busy} onClick={() => onChange(assets.filter(item => item.name !== asset.name))}>Remover</Button>
        </li>)}
      </ul>
      {busy && <p role="status">Importando arquivos…</p>}
      {error && <p role="alert" className="text-destructive">{error}</p>}
      <Button onClick={onClose} disabled={busy}>Concluir</Button>
    </DialogContent>
  </Dialog>;
}
