import { createRoot } from "react-dom/client";
import { App } from "./app/app";
import "./styles/theme.css";
import "./styles/blockly.css";
import "./styles/app.css";
import "./styles/code-preview.css";

createRoot(document.getElementById("root")!).render(<App />);
