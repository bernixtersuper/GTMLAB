import type { Metadata } from "next";
import { Suspense } from "react";
import { SurpriseSlides } from "@/components/staff/surprise-slide";

export const metadata: Metadata = { title: "Slide sorpresa · GTM Lab" };

export default function SlidePage() {
  return (
    <Suspense fallback={<p className="py-10 text-center text-muted-foreground">Cargando…</p>}>
      <SurpriseSlides />
    </Suspense>
  );
}
