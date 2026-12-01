import { useEffect, useRef, useState, type ReactNode } from "react";
import { Activity, Boxes, House } from "lucide-react";

export type SerScreen = "home" | "modules" | "diagnostics" | "wifi" | "bluetooth";
const screens = [
  ["home", "Início", House],
  ["modules", "Módulos", Boxes],
  ["diagnostics", "Diagnóstico", Activity],
] as const;

export function SerNavigation({ screen, onNavigate, children }: {
  screen: SerScreen; onNavigate: (screen: SerScreen) => void; children: ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const keyboard = useRef(true);
  const gesture = useRef<{ id: number; x: number; y: number; scale: number } | null>(null);
  useEffect(() => {
    if (!open) return;
    const escape = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [open]);

  return <div className="ser-shell"
    onPointerEnter={event => { if (event.pointerType === "mouse") setOpen(true); }}
    onPointerMoveCapture={event => {
      if (event.pointerType === "mouse") { setOpen(true); return; }
      const start = gesture.current;
      if (!start || start.id !== event.pointerId) return;
      const dx = (event.clientX - start.x) / start.scale;
      const dy = (event.clientY - start.y) / start.scale;
      if (dx <= -48 && Math.abs(dx) > Math.abs(dy) * 1.5) {
        setOpen(true);
        gesture.current = null;
      }
    }}
    onPointerLeave={event => { if (event.pointerType === "mouse") setOpen(false); }}
    onPointerDownCapture={event => {
      keyboard.current = false;
      if (event.pointerType !== "touch") return;
      if ((event.target as Element).closest(".ser-navigation")) return;
      setOpen(false);
      const bounds = event.currentTarget.getBoundingClientRect();
      const scale = bounds.width / 800;
      if ((bounds.right - event.clientX) / scale <= 24) {
        gesture.current = { id: event.pointerId, x: event.clientX, y: event.clientY, scale };
        event.currentTarget.setPointerCapture(event.pointerId);
      }
    }}
    onPointerUp={event => {
      gesture.current = null;
      if (event.currentTarget.hasPointerCapture(event.pointerId)) event.currentTarget.releasePointerCapture(event.pointerId);
    }}
    onPointerCancel={() => { gesture.current = null; }}
    onKeyDownCapture={event => {
      keyboard.current = true;
      if (event.key === "Tab") setOpen(true);
    }}
    onFocusCapture={event => {
      if (keyboard.current && (event.target as Element).matches(":focus-visible")) setOpen(true);
    }}
    onBlurCapture={event => {
      if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setOpen(false);
    }}
  >
    {children}
    <div className="ser-navigation-edge" aria-hidden="true" />
    <nav className="ser-navigation" data-open={open} inert={!open} aria-hidden={!open} aria-label="Telas do SER">
      {screens.map(([id, label, Icon]) => <button key={id} type="button"
        aria-current={screen === id ? "page" : undefined} aria-label={label} title={label}
        onClick={() => { onNavigate(id); setOpen(false); }}>
        <Icon size={22} aria-hidden="true" />
      </button>)}
    </nav>
  </div>;
}
