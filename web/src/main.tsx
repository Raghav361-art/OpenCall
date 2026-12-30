import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import "./styles/theme.css";

// Drive cursor-tracked glow CSS variables (--glow-x / --glow-y) for every .btn
document.addEventListener(
  "pointermove",
  (event) => {
    const target = event.target;
    if (!(target instanceof Element)) return;
    const btn = target.closest(".btn");
    if (!(btn instanceof HTMLElement)) return;
    const rect = btn.getBoundingClientRect();
    btn.style.setProperty("--glow-x", `${event.clientX - rect.left}px`);
    btn.style.setProperty("--glow-y", `${event.clientY - rect.top}px`);
  },
  { passive: true },
);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
