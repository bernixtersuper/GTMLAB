import type { Metadata } from "next";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "Jurado · GTM Lab" };

export default function JuradoLayout({ children }: { children: React.ReactNode }) {
  return <RoleGate roles={["juror", "organizer"]}>{children}</RoleGate>;
}
