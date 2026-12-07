import { useCallback, useEffect, useRef, useState } from "react";

export function useSerPin() {
  const [open, setOpen] = useState(false);
  const pending = useRef<((pin: string | null) => void) | null>(null);

  const finish = useCallback((pin: string | null) => {
    const resolve = pending.current;
    pending.current = null;
    setOpen(false);
    resolve?.(pin);
  }, []);

  const requestPin = useCallback(() => new Promise<string | null>(resolve => {
    pending.current?.(null);
    pending.current = resolve;
    setOpen(true);
  }), []);

  useEffect(() => () => {
    pending.current?.(null);
    pending.current = null;
  }, []);

  return { open, requestPin, finish };
}
