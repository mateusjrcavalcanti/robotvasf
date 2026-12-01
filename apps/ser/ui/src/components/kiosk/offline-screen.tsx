import logoUrl from "../../../public/logo.png";

export function OfflineScreen({
  onRetry,
  status,
}: {
  onRetry?: () => void;
  status?: "connecting" | "disconnected" | "error";
} = {}) {
  return (
    <div className="flex h-full w-full items-center justify-center bg-[#07070a] select-none">
      <img src={logoUrl} alt="RobotVASF" className="max-h-56 max-w-[280px] object-contain animate-pulse" />
    </div>
  );
}
