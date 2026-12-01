import { useState } from "react";

const labels = ['Direção °', 'Rolagem °', 'Inclinação °', 'Aceleração X m/s²', 'Aceleração Y m/s²', 'Aceleração Z m/s²', 'Giro X °/s', 'Giro Y °/s', 'Giro Z °/s'];
export function ImuSimulationDialog({ onClose }: { onClose: () => void }) {
  const [values, setValues] = useState([0, 0, 0, 0, 0, 9.81, 0, 0, 0]);
  const [fault, setFault] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return <div className="absolute inset-0 z-50 flex items-center justify-center bg-black/60 p-3">
    <form role="dialog" aria-modal="true" aria-label="Simular IMU" className="grid w-[600px] gap-3 rounded-2xl border border-border bg-popover p-4" onSubmit={async event => {
      event.preventDefault(); setBusy(true); setError("");
      try {
        const response = await fetch('/api/simulation/pi/imu', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ values: {
          heading_deg: values[0], roll_deg: values[1], pitch_deg: values[2], acceleration_m_s2: values.slice(3, 6), gyroscope_deg_s: values.slice(6, 9), fault,
        } }) });
        if (!response.ok) throw Error('Valores da IMU inválidos.');
        onClose();
      } catch (cause) { setError(String(cause)); } finally { setBusy(false); }
    }}>
      <h2 className="font-semibold">Simular IMU · BNO055</h2>
      <div className="grid grid-cols-3 gap-3">{labels.map((label, index) => <label className="grid gap-1 text-xs" key={label}>{label}
        <input className="h-10 w-full rounded-xl border border-border bg-secondary px-3 text-base" type="number" required step="0.01"
          min={index < 3 ? -180 : -327} max={index < 3 ? 360 : 327} value={values[index]}
          onChange={event => setValues(values.map((value, item) => item === index ? Number(event.target.value) : value))} />
      </label>)}</div>
      <label className="flex h-10 items-center gap-3 text-sm"><input type="checkbox" checked={fault} className="size-5 accent-primary" onChange={event => setFault(event.target.checked)} />Simular dispositivo indisponível</label>
      <p className="h-5 text-xs text-err" role="status">{error}</p>
      <footer className="flex justify-end gap-3"><button type="button" onClick={onClose} disabled={busy} className="h-10 rounded-xl bg-secondary px-5">Cancelar</button>
        <button type="submit" disabled={busy} className="h-10 rounded-xl bg-primary px-5 text-primary-foreground">Aplicar</button></footer>
    </form>
  </div>;
}
