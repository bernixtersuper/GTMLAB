"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { SectionScope } from "@/components/section-scope";
import { GalleryView } from "@/components/gallery";
import { Button } from "@/components/ui/button";
import { getSession } from "@/lib/api";

/** Spec 006 FR-08: jury and staff open the gallery from their own views, anytime. */
export default function GaleriaStaff() {
  const role = getSession()?.role;
  const back = role === "juror" ? "/jurado" : "/staff";
  return (
    <SectionScope id="gallery">
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 lg:px-6 lg:py-8">
      <Button variant="ghost" size="sm" asChild>
        <Link href={back}>
          <ArrowLeft /> Volver
        </Link>
      </Button>
      <GalleryView canSwitch={role === "organizer"} />
    </main>
    </SectionScope>
  );
}
