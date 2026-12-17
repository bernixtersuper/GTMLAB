import type { Metadata } from "next";
import { SectionScope } from "@/components/section-scope";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "GTM Lab: Staff" };

export default function StaffLayout({ children }: { children: React.ReactNode }) {
  return (
    <SectionScope id="staff">
      <RoleGate roles={["organizer", "mentor"]}>{children}</RoleGate>
    </SectionScope>
  );
}
