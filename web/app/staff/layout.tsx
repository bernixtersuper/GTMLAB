import type { Metadata } from "next";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "GTM Lab: Staff" };

export default function StaffLayout({ children }: { children: React.ReactNode }) {
  return <RoleGate roles={["organizer", "mentor"]}>{children}</RoleGate>;
}
