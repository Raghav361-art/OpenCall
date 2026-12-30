import { useEffect, useState } from "react";
import { Dashboard } from "./pages/Dashboard";
import { Landing } from "./pages/Landing";
import type { ThemeMode } from "./types";

function isAppRoute(): boolean {
  return window.location.pathname.startsWith("/app");
}

function getInitialTheme(): ThemeMode {
  const saved = window.localStorage.getItem("opencall-theme");
  if (saved === "light" || saved === "dark" || saved === "system") return saved;
  return "light";
}

export function App() {
  const [inApp, setInApp] = useState(isAppRoute);
  const [theme, setTheme] = useState<ThemeMode>(getInitialTheme);

  useEffect(() => {
    const onPop = () => setInApp(isAppRoute());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    const mq = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const dark = theme === "dark" || (theme === "system" && mq.matches);
      root.classList.toggle("dark", dark);
    };
    apply();
    window.localStorage.setItem("opencall-theme", theme);
    mq.addEventListener("change", apply);
    return () => mq.removeEventListener("change", apply);
  }, [theme]);

  function navigate(path: string) {
    if (window.location.pathname !== path) {
      window.history.pushState({}, "", path);
    }
    setInApp(path.startsWith("/app"));
    window.scrollTo({ top: 0 });
  }

  if (inApp) {
    return <Dashboard onGoHome={() => navigate("/")} theme={theme} onThemeChange={setTheme} />;
  }
  return <Landing onOpenApp={() => navigate("/app")} />;
}
