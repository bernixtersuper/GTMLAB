import type { Metadata } from "next";
import { SectionScope } from "@/components/section-scope";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "GTM Lab: Jurado" };

export default function JuradoLayout({ children }: { children: React.ReactNode }) {
  return (
    <SectionScope id="jury">
      <RoleGate roles={["juror", "organizer"]}>{children}</RoleGate>
    </SectionScope>
  );
}
