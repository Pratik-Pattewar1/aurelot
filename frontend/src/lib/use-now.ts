"use client";

import { useSyncExternalStore } from "react";

// One shared 1-second clock for every component on the page.
function subscribe(onTick: () => void) {
  const id = window.setInterval(onTick, 1000);
  return () => window.clearInterval(id);
}
const getNowSeconds = () => Math.floor(Date.now() / 1000);
const getServerNow = () => null; // no clock during SSR: avoids hydration mismatch

/** Current time in ms, updated every second; null during server rendering. */
export function useNow(): number | null {
  const seconds = useSyncExternalStore(subscribe, getNowSeconds, getServerNow);
  return seconds === null ? null : seconds * 1000;
}
