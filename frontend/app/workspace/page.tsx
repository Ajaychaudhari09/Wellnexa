"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import App from "../../src/App";
import { BootLoading } from "../../src/workspace-loading";

function Workspace() {
  const mode = useSearchParams().get("mode");
  return <App initialAuthMode={mode === "register" ? "register" : undefined} />;
}

export default function WorkspacePage() {
  return (
    <Suspense fallback={<BootLoading/>}>
      <Workspace />
    </Suspense>
  );
}
