import { notFound } from "next/navigation";
import { GalleryView } from "@/components/gallery";
import { GALLERY_ENABLED } from "@/lib/features";

export default function Galeria() {
  if (!GALLERY_ENABLED) notFound();
  return <GalleryView canPublish />;
}
