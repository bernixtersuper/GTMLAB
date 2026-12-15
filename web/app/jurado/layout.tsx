import type { Metadata } from "next";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "GTM Lab: Jurado" };

export default function JuradoLayout({ children }: { children: React.ReactNode }) {
  return <RoleGate roles={["juror", "organizer"]}>{children}</RoleGate>;
}
