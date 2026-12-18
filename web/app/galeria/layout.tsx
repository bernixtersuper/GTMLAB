import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { RoleGate } from "@/components/jury/role-gate";
import { GALLERY_ENABLED } from "@/lib/features";

export const metadata: Metadata = GALLERY_ENABLED ? { title: "GTM Lab: Galería" } : {};

export default function GaleriaLayout({ children }: { children: React.ReactNode }) {
  if (!GALLERY_ENABLED) notFound();
  return <RoleGate roles={["juror", "mentor", "organizer"]}>{children}</RoleGate>;
}
