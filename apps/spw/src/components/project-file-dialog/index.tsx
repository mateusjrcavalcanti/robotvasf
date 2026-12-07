import { useEffect, useState } from "react";
import { FolderOpen, HardDrive, Save, X, RefreshCw, File } from "lucide-react";
import { Button } from "../ui/button";
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "../ui/dialog";
import { Input } from "../ui/input";
import type { RobotProject } from "../../lib/project";
import type { SerClient } from "../../lib/ser-client";
import { importSerAsset, sendSerAssets } from "../../lib/ser-assets";
import { listSerLibrary, listSerProjects, readSerProject, saveSerProject,
  type SerDirectory, type SerFileEntry, type SerProjectSummary } from "../../lib/ser-projects";
import { ProjectTile } from "./project-tile";

type ProjectFileDialogProps = {
  mode: "open" | "save" | "manage";
  name: string;
  projects: RobotProject[];
  busy: boolean;
  device: SerClient | null;
  onClose: () => void;
  onOpen: (project: RobotProject, origin: "local" | "device") => void;
  onSave: (name: string) => Promise<boolean>;
  onSaveDevice: (name: string) => Promise<boolean>;
  onDeviceAssetsChanged: () => Promise<void>;
  onRename: (project: RobotProject, name: string) => Promise<boolean>;
  onDuplicate: (project: RobotProject) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
};

const directories: SerDirectory[] = ["programs", "images", "videos", "audio"];
const directoryNames: Record<SerDirectory, string> = {
  "": "Dispositivo", programs: "Programas", images: "Imagens", videos: "Vídeos", audio: "Áudio",
};
const accepts: Partial<Record<SerDirectory, string>> = {
  images: ".png,.jpg,.jpeg", videos: ".mp4", audio: ".wav",
};
const extensions: Partial<Record<SerDirectory, RegExp>> = {
  images: /\.(png|jpe?g)$/i, videos: /\.mp4$/i, audio: /\.wav$/i,
};

export function ProjectFileDialog({ mode, name: initialName, projects, busy, device, onClose,
  onOpen, onSave, onSaveDevice, onDeviceAssetsChanged, onRename, onDuplicate, onDelete }: ProjectFileDialogProps) {
  const [location, setLocation] = useState<"local" | "device">(mode === "manage" ? "device" : "local");
  const [directory, setDirectory] = useState<SerDirectory>("");
  const [remoteProjects, setRemoteProjects] = useState<SerProjectSummary[]>([]);
  const [entries, setEntries] = useState<SerFileEntry[]>([]);
  const [name, setName] = useState(initialName);
  const [loading, setLoading] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const [rename, setRename] = useState<{ id: string; name: string } | null>(null);
  const [pendingFile, setPendingFile] = useState<SerFileEntry | null>(null);
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const savingAs = mode === "save";
  const occupied = busy || pending;
  const shownEntries = directory ? entries.filter(entry => entry.directory === directory) : entries;

  async function refresh(folder = directory) {
    if (!device) return;
    if (mode === "manage") setEntries(await listSerLibrary(device));
    else setRemoteProjects(await listSerProjects(device));
  }
  useEffect(() => {
    if (location !== "device" || !device) return;
    let active = true;
    setLoading(true); setError("");
    const load = mode === "manage" ? listSerLibrary(device) : listSerProjects(device);
    void load.then(items => {
      if (!active) return;
      if (mode === "manage") setEntries(items as SerFileEntry[]);
      else setRemoteProjects(items as SerProjectSummary[]);
    }).catch(cause => { if (active) setError(String(cause)); }).finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [device, location, mode]);

  async function perform(action: () => Promise<unknown>, done?: () => void) {
    setError(""); setPending(true);
    try { await action(); done?.(); }
    catch (cause) { setError(cause instanceof Error ? cause.message : "Falha ao concluir operação."); }
    finally { setPending(false); }
  }
  async function openRemote(id: string) {
    if (!device) return;
    await perform(async () => { onOpen(await readSerProject(device, id), "device"); onClose(); });
  }
  async function renameRemote(id: string, value: string) {
    if (!device) return;
    await perform(async () => {
      const project = await readSerProject(device, id);
      await saveSerProject(device, { ...project, name: value.trim(), updatedAt: new Date().toISOString() });
      await refresh();
    }, () => setRename(null));
  }
  async function duplicateRemote(id: string) {
    if (!device) return;
    await perform(async () => {
      const project = await readSerProject(device, id);
      const now = new Date().toISOString();
      await saveSerProject(device, { ...project, id: crypto.randomUUID(), workspace: project.workspace.moduleResources ? { ...project.workspace, moduleResources: { ...(project.workspace.moduleResources as object), key: crypto.randomUUID() } } : project.workspace, name: `${project.name} cópia`, createdAt: now, updatedAt: now });
      await refresh();
    });
  }
  async function deleteRemote(id: string) {
    if (!device) return;
    await perform(async () => {
      await device.command("project.delete", { id });
      await refresh();
    }, () => setPendingDelete(null));
  }
  async function uploadFiles(files: File[]) {
    if (!device || !files.length || !extensions[directory]) return;
    await perform(async () => {
      for (const file of files) {
        if (!extensions[directory]!.test(file.name)) throw Error(`Arquivo incompatível com ${directoryNames[directory]}.`);
        await sendSerAssets(device, [await importSerAsset(file)], () => {});
      }
      await onDeviceAssetsChanged();
      await refresh();
    });
  }

  const shown = location === "local" ? projects : remoteProjects;
  return <Dialog open onOpenChange={open => { if (!open && !occupied) onClose(); }}>
    <DialogContent showCloseButton={false}
      className="grid max-h-[calc(100dvh-2rem)] min-h-[min(36rem,calc(100dvh-2rem))] max-w-[min(60rem,calc(100dvw-2rem))] grid-rows-[auto_minmax(0,1fr)_auto] gap-0 overflow-hidden p-0 shadow-2xl sm:max-w-[min(60rem,calc(100dvw-2rem))]">
      <DialogHeader icon={mode === "manage" ? HardDrive : savingAs ? Save : FolderOpen}>
        <DialogClose aria-label="Fechar janela" title="Fechar janela" disabled={occupied}
          className="absolute right-4 top-4 grid size-7 place-items-center rounded text-muted-foreground hover:bg-secondary outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50">
          <X aria-hidden="true" className="size-3" />
        </DialogClose>
        <DialogTitle>{mode === "manage" ? "Arquivos do dispositivo" : savingAs ? "Salvar projeto" : "Abrir projeto"}</DialogTitle>
        <DialogDescription>{mode === "manage" ? "Organize os projetos e arquivos de mídia armazenados no SER." : savingAs ? "Defina o nome do projeto e escolha onde salvar." : "Escolha um projeto do navegador ou do dispositivo."}</DialogDescription>
      </DialogHeader>
      <div className="grid min-h-0 grid-cols-1 grid-rows-[auto_minmax(0,1fr)] sm:grid-cols-[13rem_minmax(0,1fr)] sm:grid-rows-[minmax(0,1fr)]">
        <aside className="border-b border-border bg-muted/35 p-2.5 sm:border-r sm:border-b-0" aria-label="Locais">
          <p className="hidden px-2 pb-2 text-xs font-medium text-muted-foreground sm:block">Locais</p>
          {mode !== "manage" && <button type="button" className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm ${location === "local" ? "bg-accent text-accent-foreground" : "hover:bg-muted"}`}
            onClick={() => { setLocation("local"); setError(""); }}><FolderOpen className="size-4" /> Neste navegador</button>}
          {device && <button type="button" className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm ${location === "device" ? "bg-accent text-accent-foreground" : "hover:bg-muted"}`}
            onClick={() => { setLocation("device"); setDirectory(""); setError(""); }}><HardDrive className="size-4" /> No dispositivo</button>}
          {mode === "manage" && <nav aria-label="Tipos de arquivo" className="mt-3 grid gap-1">
            <button type="button" className={`rounded-md px-2 py-2 text-left text-sm ${!directory ? "bg-secondary font-semibold" : "hover:bg-muted"}`} onClick={() => {setDirectory("");setPendingFile(null);}}>Todos os arquivos <span className="text-xs text-muted-foreground">({entries.length})</span></button>
            {directories.map(folder => <button key={folder} type="button" className={`flex items-center gap-2 rounded-md px-2 py-2 text-left text-sm ${directory === folder ? "bg-secondary font-semibold" : "hover:bg-muted"}`} onClick={() => {setDirectory(folder);setPendingFile(null);}}>
              <FolderOpen className="size-4" />{directoryNames[folder]}<span className="ml-auto text-xs text-muted-foreground">{entries.filter(entry=>entry.directory===folder).length}</span>
            </button>)}
          </nav>}
        </aside>
        <div className="min-h-0 min-w-0 overflow-y-auto">
          {mode === "manage" ? <section className="p-4">
            <div className="mb-4 flex items-center justify-between gap-2"><h3 className="font-semibold">{directory ? directoryNames[directory] : "Todos os arquivos"}</h3>
              <Button variant="outline" size="sm" disabled={loading || occupied} onClick={() => void perform(() => refresh())}><RefreshCw />Atualizar</Button>
            </div>
            {loading && <p role="status" className="mb-3 text-sm text-muted-foreground">Carregando arquivos do SER</p>}
            {accepts[directory] && <label className="mb-4 block text-sm">Enviar arquivos para {directoryNames[directory].toLowerCase()}
              <Input type="file" multiple accept={accepts[directory]} disabled={occupied} onChange={event => {
                const files = Array.from(event.target.files ?? []); void uploadFiles(files); event.target.value = "";
              }} /></label>}
            <ul className="grid gap-2">{shownEntries.map(entry => <li key={entry.id ?? entry.sha256 ?? entry.name} className="flex flex-wrap items-center gap-2 rounded-md border p-2 text-sm">
              <File className="size-5 shrink-0 text-primary" aria-hidden="true" />
              <span className="min-w-0 flex-1 break-all">{entry.name}<span className="mt-1 block text-xs text-muted-foreground">{directoryNames[entry.directory ?? ""]}{typeof entry.size === "number" ? ` · ${(entry.size/1024).toLocaleString("pt-BR",{maximumFractionDigits:1})} KB` : ""}</span></span>
              {entry.kind === "program" && entry.id && <Button variant="outline" disabled={occupied} onClick={() => void openRemote(entry.id!)}>Abrir</Button>}
              {entry.kind !== "directory" && <Button variant="outline" disabled={occupied} onClick={() => setPendingFile(entry)}>Excluir</Button>}
            </li>)}</ul>
            {!loading && !error && !shownEntries.length && <p className="text-sm text-muted-foreground">{directory ? "Nenhum arquivo deste tipo no SER." : "Nenhum arquivo salvo no SER."}</p>}
          </section> : shown.length === 0 ? <p className="p-6 text-sm text-muted-foreground">Nenhum programa salvo {location === "local" ? "neste navegador" : "no dispositivo"}.</p> :
            <ul className="grid content-start gap-2 p-4" aria-label="Programas salvos">
              {[...shown].sort((a, b) => Date.parse(b.updatedAt) - Date.parse(a.updatedAt)).map(project => <ProjectTile key={project.id}
                project={project} savingAs={savingAs} disabled={occupied}
                onOpen={() => { if (location === "local") { onOpen(project as RobotProject, "local"); onClose(); } else void openRemote(project.id); }}
                onRename={() => { setRename({ id: project.id, name: project.name }); setPendingDelete(null); }}
                onDelete={() => { setPendingDelete(project.id); setRename(null); }}
                onDuplicate={() => {
                  if (location === "local") void perform(() => onDuplicate(project as RobotProject));
                  else void duplicateRemote(project.id);
                }} />)}
            </ul>}
        </div>
      </div>
      <footer className="space-y-2 border-t border-border bg-muted/20 px-5 py-4">
        {mode === "manage" && pendingFile && <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="mr-auto break-all">Excluir “{pendingFile.name}” do dispositivo?</span>
          <Button variant="outline" disabled={occupied} onClick={() => setPendingFile(null)}>Cancelar</Button>
          <Button variant="destructive" disabled={occupied} onClick={() => void perform(async () => {
            if (!device) throw Error("Dispositivo desconectado.");
            if (pendingFile.kind === "program") await device.command("project.delete", { id: pendingFile.id });
            else { await device.command("asset.delete", { name: pendingFile.name }); await onDeviceAssetsChanged(); }
            await refresh();
          }, () => setPendingFile(null))}>Excluir</Button>
        </div>}
        {mode === "open" && rename && <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          if (location === "device") void renameRemote(rename.id, rename.name);
          else { const project = projects.find(item => item.id === rename.id); if (project) void perform(() => onRename(project, rename.name), () => setRename(null)); }
        }}><label className="grid min-w-0 flex-1 gap-1 text-sm">Novo nome<Input value={rename.name} disabled={occupied} onChange={event => setRename({ ...rename, name: event.target.value })} /></label>
          <Button type="button" variant="outline" onClick={() => setRename(null)}>Cancelar</Button>
          <Button disabled={occupied || !rename.name.trim()}>Renomear</Button></form>}
        {mode === "open" && pendingDelete && <div className="flex flex-wrap items-center gap-2 text-sm"><span className="mr-auto">Excluir “{shown.find(item => item.id === pendingDelete)?.name}”?</span>
          <Button variant="outline" onClick={() => setPendingDelete(null)}>Cancelar</Button>
          <Button variant="destructive" disabled={occupied} onClick={() => {
            if (location === "device") void deleteRemote(pendingDelete);
            else void perform(() => onDelete(pendingDelete), () => setPendingDelete(null));
          }}>Excluir</Button></div>}
        {savingAs && <form className="flex flex-wrap items-end gap-2" onSubmit={event => {
          event.preventDefault();
          void perform(async () => {
            const saved = location === "device" ? await onSaveDevice(name) : await onSave(name);
            if (!saved) throw Error("Não foi possível salvar o programa.");
            onClose();
          });
        }}><label className="grid min-w-0 flex-1 gap-1 text-sm">Salvar como<Input value={name} disabled={occupied} onChange={event => setName(event.target.value)} /></label>
          <Button type="button" variant="outline" disabled={occupied} onClick={onClose}>Cancelar</Button>
          <Button disabled={occupied || !name.trim()}><Save /> Salvar</Button></form>}
        {mode === "open" && <span className="text-xs text-muted-foreground">{shown.length} {shown.length === 1 ? "programa" : "programas"}</span>}
        {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
      </footer>
    </DialogContent>
  </Dialog>;
}
