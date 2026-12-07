import { useCallback, useEffect, useRef, useState } from "react";
import { readSerResume, writeSerResume, type LastSerDevice } from "../lib/storage";

const RETRY_DELAYS = [1000, 3000, 7000];

/** Recover a dropped session or resume this tab after reload; explicit disconnect revokes intent. */
export function useSerReconnection(options: {
  attempt: (device: LastSerDevice) => Promise<boolean>;
  onExhausted: () => void;
}) {
  const callbacks = useRef(options);
  callbacks.current = options;
  const device = useRef<LastSerDevice | null>(null);
  const generation = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const recovering = useRef(false);
  const mounted = useRef(true);
  const [reconnecting, setReconnecting] = useState(false);

  const cancel = useCallback(() => {
    generation.current++;
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    recovering.current = false;
    if (mounted.current) setReconnecting(false);
  }, []);
  const stop = useCallback(() => { device.current = null; writeSerResume(null); cancel(); }, [cancel]);
  const suspend = useCallback(() => { if (device.current) writeSerResume(device.current); cancel(); }, [cancel]);
  const connected = useCallback((value: LastSerDevice) => {
    cancel(); device.current = value; writeSerResume(value);
  }, [cancel]);
  const lost = useCallback(() => {
    const target = device.current;
    if (!target || recovering.current || !mounted.current) return;
    const token = ++generation.current;
    recovering.current = true;
    setReconnecting(true);
    const schedule = (index: number) => {
      timer.current = setTimeout(async () => {
        timer.current = null;
        if (!mounted.current || token !== generation.current) return;
        let success = false;
        try { success = await callbacks.current.attempt(target); } catch { /* Retry transient failures. */ }
        if (!mounted.current || token !== generation.current) return;
        if (success) { cancel(); return; }
        if (index + 1 < RETRY_DELAYS.length) schedule(index + 1);
        else { stop(); callbacks.current.onExhausted(); }
      }, RETRY_DELAYS[index]);
    };
    schedule(0);
  }, [cancel, stop]);
  useEffect(() => {
    mounted.current = true;
    const resume = readSerResume();
    if (resume) { device.current = resume; lost(); }
    return () => { mounted.current = false; cancel(); };
  }, [cancel, lost]);
  return { reconnecting, connected, lost, stop, suspend };
}
