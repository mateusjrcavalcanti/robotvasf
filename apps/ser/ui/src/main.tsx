import { createRoot } from "react-dom/client";

import { SerApp } from "./App";
import { SerViewport } from "./components/SerViewport";
import "./styles/globals.css";
import "./ser.css";

const root = document.getElementById("root");
if (!root) throw new Error("Elemento raiz da interface SER indisponível");
createRoot(root).render(<SerViewport><SerApp /></SerViewport>);
