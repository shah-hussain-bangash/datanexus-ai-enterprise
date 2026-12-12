import { useEffect, useRef, useState } from "react";

export function useMobileNavigation(maxWidth: number) {
  const [open, setOpen] = useState(false);
  const panel = useRef<HTMLElement>(null);
  const main = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!open) return;
    const navigation = panel.current;
    const content = main.current;
    if (!navigation || !content) return;
    const mobile = window.matchMedia(`(max-width: ${maxWidth}px)`);
    const focusable = () => Array.from(navigation.querySelectorAll<HTMLElement>(
      "button:not(:disabled), a[href]",
    )).filter(element => element.getClientRects().length > 0);

    content.inert = true;
    focusable()[0]?.focus();
    const closeOnResize = () => { if (!mobile.matches) setOpen(false); };
    const handleKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        setOpen(false);
      } else if (event.key === "Tab") {
        const items = focusable();
        const target = event.shiftKey ? items[0] : items.at(-1);
        if (document.activeElement === target) {
          event.preventDefault();
          (event.shiftKey ? items.at(-1) : items[0])?.focus();
        }
      }
    };
    navigation.addEventListener("keydown", handleKey);
    mobile.addEventListener("change", closeOnResize);
    return () => {
      navigation.removeEventListener("keydown", handleKey);
      mobile.removeEventListener("change", closeOnResize);
      content.inert = false;
      if (mobile.matches) trigger.current?.focus();
    };
  }, [maxWidth, open]);

  return { open, setOpen, panel, main, trigger };
}
