import type { ComponentType } from "react";

export type FullScreenLogoLoaderProps = {
  Logo?: ComponentType<{ className?: string }>;
  className?: string;
};

export function FullScreenLogoLoader({ Logo, className }: FullScreenLogoLoaderProps) {
  return (
    <div
      className={`fixed inset-0 z-[9999] flex items-center justify-center bg-[#181825] select-none ${className ?? ""}`}
    >
      <div className="relative flex items-center justify-center">
        {/* Glow ambient background pulse */}
        <div className="absolute size-48 rounded-full bg-[#8be9fd]/20 blur-3xl animate-pulse" />

        {/* Pulsing Logo container without text or secondary spinners */}
        <div className="relative z-10 animate-pulse transition-transform duration-700">
          {Logo ? (
            <Logo className="h-16 w-auto max-w-[200px] object-contain" />
          ) : (
            <div className="flex items-center gap-3">
              <div className="size-20 bg-[#1e1e2e] border-2 border-[#8be9fd]/40 rounded-2xl flex items-center justify-center shadow-2xl">
                <span className="text-3xl font-black text-[#8be9fd] font-mono">SER</span>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
