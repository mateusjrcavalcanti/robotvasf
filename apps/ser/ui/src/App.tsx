import { useEffect, useState } from "react";
import { SerNavigation, type SerScreen as Screen } from "./components/SerNavigation";

import { ConnectivityPanel } from "./components/ConnectivityPanel";
import { ModulePanel } from "./components/ModulePanel";
import { StatusBar } from "./components/StatusBar";
import { DiagnosticsPanel } from "./components/DiagnosticsPanel";
import { FullScreenLogoLoader } from "./components/FullScreenLogoLoader";
import { ExecutionScreen } from "./components/ExecutionScreen";
import { KioskHomeScreen } from "./components/kiosk/home-screen";
import { OfflineScreen } from "./components/kiosk/offline-screen";
import { readSer, type SerStatus } from "./lib/ser-api";


const SerLogo = ({ className }: { className?: string }) => (
  <img className={className} src={import.meta.env.BASE_URL + "logo.png"} alt="RobotVASF" />
);

export function SerApp() {
  const [state, setState] = useState<SerStatus | null>(null);
  const [online, setOnline] = useState(false);
  const [connectionFailed, setConnectionFailed] = useState(false);
  const [screen, setScreen] = useState<Screen>("home");
  const running = state?.execution.status === "running";
  const hasState = state !== null;

  useEffect(() => {
    const frame = requestAnimationFrame(() => {
      const bounds = document.querySelector(".ser-display")?.getBoundingClientRect();
      console.info("SER UI rendered", JSON.stringify({
        phase: hasState ? "connected" : "loading",
        viewport: [window.innerWidth, window.innerHeight],
        display: bounds ? [Math.round(bounds.width), Math.round(bounds.height)] : null,
      }));
    });
    return () => cancelAnimationFrame(frame);
  }, [hasState]);

  useEffect(() => {
    if (running) setScreen("home");
  }, [running]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      try {
        const next = await readSer<SerStatus>("/api/status", controller.signal);
        setState(next);
        setOnline(true);
        setConnectionFailed(false);
      } catch {
        if (!controller.signal.aborted) {
          setOnline(false);
          setConnectionFailed(true);
        }
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(refresh, 500);
      }
    }
    refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, []);

  if (connectionFailed) {
    return <main className="fixed inset-0"><OfflineScreen status="disconnected" /></main>;
  }

  if (!state) {
    return <FullScreenLogoLoader Logo={SerLogo} />;
  }

  const { mode, wifi, bluetooth, modules, text } = state;
  if (state.pairing?.pin) {
    return <main className="ser-splash">
      <SerLogo className="mx-auto" />
      <h1>Autorizar conexão do SPW</h1>
      <p>Digite este PIN no SPW</p>
      <strong className="text-5xl font-mono">{state.pairing.pin}</strong>
      <p>Expira em {state.pairing.seconds} segundos</p>
    </main>;
  }
  if (running) {
    return <ExecutionScreen text={text} display={state.display} />;
  }
  return (
    <SerNavigation screen={screen} onNavigate={setScreen}>
      <StatusBar online={online} mode={mode} wifi={wifi} bluetooth={bluetooth} metrics={state.metrics}
        wifi_network={state.wifi_network} bluetooth_connected={state.bluetooth_connected} navigate={setScreen} />
      <div className="ser-workspace">
        <main
          className={screen === "home" ? "ser-home" : "ser-content"}
        >
          {screen === "home" && <KioskHomeScreen />}
          {screen === "modules" && <ModulePanel modules={online ? modules : []} simulated={mode === "simulation"} onBack={() => setScreen("home")} />}
          {(screen === "wifi" || screen === "bluetooth") && (
            <ConnectivityPanel key={screen} radio={screen} status={screen === "wifi" ? wifi : bluetooth} simulated={mode === "simulation"} onBack={() => setScreen("home")} />
          )}
          {screen === "diagnostics" && <DiagnosticsPanel state={state} onBack={() => setScreen("home")} />}
        </main>
      </div>
    </SerNavigation>
  );
}
