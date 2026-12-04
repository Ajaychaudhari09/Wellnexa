"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import App from "../../src/App";

function Workspace() {
  const mode = useSearchParams().get("mode");
  return <App initialAuthMode={mode === "register" ? "register" : undefined} />;
}

export default function WorkspacePage() {
  return (
    <Suspense fallback={<p className="boot" role="status">Opening your workspace…</p>}>
      <Workspace />
    </Suspense>
  );
}
