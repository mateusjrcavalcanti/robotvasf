import { useEffect, useState, type ReactNode } from "react";

const WIDTH = 800;
const HEIGHT = 480;
const viewportScale = () => Math.min(window.innerWidth / WIDTH, window.innerHeight / HEIGHT);

export function SerViewport({ children }: { children: ReactNode }) {
  const [scale, setScale] = useState(viewportScale);
  useEffect(() => {
    const resize = () => setScale(viewportScale());
    window.addEventListener("resize", resize);
    return () => window.removeEventListener("resize", resize);
  }, []);

  return (
    <div className="ser-viewport">
      <div className="ser-display-frame" style={{ width: WIDTH * scale, height: HEIGHT * scale }}>
        <div className="ser-display" style={{ transform: `scale(${scale})` }}>
          {children}
        </div>
      </div>
    </div>
  );
}
