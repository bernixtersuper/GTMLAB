"use client";

import { useEffect } from "react";
import { sectionColor, sectionStyle, type SectionId } from "@/lib/section";

/**
 * Sets the page accent (`--section`, see lib/section.ts) for everything inside, and on <body> so
 * sheets and dialogs, which render in a portal, pick it up too. Adds no box to the layout.
 */
export function SectionScope({ id, children }: { id: SectionId | null; children: React.ReactNode }) {
  useEffect(() => {
    if (!id) return;
    const body = document.body;
    body.style.setProperty("--section", sectionColor(id));
    body.dataset.section = id;
    return () => {
      body.style.removeProperty("--section");
      delete body.dataset.section;
    };
  }, [id]);
  return (
    <div className="contents" data-section={id ?? undefined} style={id ? sectionStyle(id) : undefined}>
      {children}
    </div>
  );
}
