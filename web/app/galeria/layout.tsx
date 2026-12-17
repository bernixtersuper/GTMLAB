import type { Metadata } from "next";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "GTM Lab: Galería" };

export default function GaleriaLayout({ children }: { children: React.ReactNode }) {
  return <RoleGate roles={["juror", "mentor", "organizer"]}>{children}</RoleGate>;
}
