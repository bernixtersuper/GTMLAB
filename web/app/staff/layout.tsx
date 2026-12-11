import type { Metadata } from "next";
import { RoleGate } from "@/components/jury/role-gate";

export const metadata: Metadata = { title: "Staff · GTM Lab" };

export default function StaffLayout({ children }: { children: React.ReactNode }) {
  return <RoleGate roles={["organizer", "mentor"]}>{children}</RoleGate>;
}
