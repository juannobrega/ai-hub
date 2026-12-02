"use client";

import { useEffect, useState } from "react";
import { Monitor, Moon, Sun } from "lucide-react";
import { applyTheme, readTheme, type Theme } from "@/lib/theme";
import { SegmentedControl } from "./Field";

export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>("system");

  useEffect(() => setTheme(readTheme()), []);

  function pick(next: Theme) {
    setTheme(next);
    applyTheme(next);
  }

  return (
    <SegmentedControl
      ariaLabel="Tema"
      value={theme}
      onChange={pick}
      options={[
        { value: "light", label: <Sun size={13} aria-hidden />, title: "Tema claro" },
        { value: "system", label: <Monitor size={13} aria-hidden />, title: "Seguir o sistema" },
        { value: "dark", label: <Moon size={13} aria-hidden />, title: "Tema escuro" },
      ]}
    />
  );
}
