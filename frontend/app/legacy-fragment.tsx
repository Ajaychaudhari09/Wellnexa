"use client";

import { useEffect } from "react";

// Email links and workspace bookmarks from before the landing page used root fragments.
const workspaceSections = new Set([
  "overview", "records", "medicines", "care", "reminders", "nutrition", "fitness",
  "wellness", "preventive", "assistant", "settings", "appointments", "patients",
  "prescriptions", "profile", "verifications", "users", "knowledge", "audit",
]);

export default function LegacyFragment() {
  useEffect(() => {
    const { hash, search } = window.location;
    if (hash.startsWith("#reset=") || workspaceSections.has(hash.slice(1))) {
      window.location.replace("/workspace" + search + hash);
    }
  }, []);
  return null;
}
