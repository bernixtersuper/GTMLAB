import { Suspense } from "react";
import { JuryApp } from "@/components/jury/jury-app";

export default function JuradoPage() {
  return (
    <Suspense fallback={<div className="h-dvh bg-background" aria-busy="true" />}>
      <JuryApp />
    </Suspense>
  );
}
