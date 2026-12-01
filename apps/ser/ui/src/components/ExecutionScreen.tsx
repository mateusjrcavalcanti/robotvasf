import { RunningLogoScreen } from "./RunningLogoScreen";
import type { DisplayState } from "../lib/ser-api";
import type { CSSProperties } from "react";
import { useEffect, useRef, useState } from "react";

export function ExecutionScreen({ text, display }: { text: string | null; display?: DisplayState }) {
  const media = display?.media;
  const video = useRef<HTMLVideoElement>(null);
  const [needsStart, setNeedsStart] = useState(false);
  useEffect(() => {
    setNeedsStart(false);
    if (media?.kind === "video") void video.current?.play().catch(() => setNeedsStart(true));
  }, [media?.revision, media?.kind]);
  const failed = () => {
    if (media) void fetch('/api/display/failure', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ revision: media.revision }) });
  };
  const position = display?.position ?? "center";
  const style: CSSProperties = { position: "absolute", width: display?.width ?? 800, height: display?.height ?? 480,
    objectFit: "contain", maxWidth: 800, maxHeight: 480 };
  if (position === "custom") { style.left = display?.x; style.top = display?.y; }
  else if (position === "center") { style.left = "50%"; style.top = "50%"; style.transform = "translate(-50%, -50%)"; }
  else {
    if (position.endsWith("center")) { style.left = "50%"; style.transform = "translateX(-50%)"; }
    else style[position.endsWith("right") ? "right" : "left"] = 0;
    if (position.startsWith("middle")) { style.top = "50%"; style.transform = "translateY(-50%)"; }
    else style[position.startsWith("bottom") ? "bottom" : "top"] = 0;
  }
  const url = media ? `/api/assets/${media.sha256}/${encodeURIComponent(media.name)}` : "";
  return (
    <main className="absolute inset-0 flex items-center justify-center overflow-hidden bg-[#181825]" aria-label="Tela de execução do SER">
      {media ? media.kind === "image" ? <img key={media.revision} src={url} alt={media.name} style={style} onError={failed} /> :
        <video ref={video} key={media.revision} src={url} style={style} autoPlay playsInline loop={media.loop} onError={failed} /> : text === null ? <RunningLogoScreen /> : (
        <output className="flex h-full w-full items-center justify-center whitespace-pre-wrap break-words p-6 text-center text-5xl text-white">{text}</output>
      )}
      {needsStart && media?.kind === "video" && <button className="absolute bottom-4 rounded-xl bg-white px-5 py-3 text-black" onClick={() => {
        void video.current?.play().then(() => setNeedsStart(false));
      }}>Toque para iniciar o vídeo</button>}
    </main>
  );
}
