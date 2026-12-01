import logoUrl from "../../public/logo.png";

export function RunningLogoScreen() {
  return (
    <div className="w-full h-full bg-[#181825] flex items-center justify-center overflow-hidden p-6 select-none">
      <img
        src={logoUrl}
        alt="RobotVASF"
        className="max-h-60 max-w-[320px] object-contain drop-shadow-2xl"
      />
    </div>
  );
}
