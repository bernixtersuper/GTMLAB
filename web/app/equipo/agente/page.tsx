import { redirect } from "next/navigation";

/** The agent is a drawer now (FR-15 rev 2). Old links land on the Lab. */
export default function Agente() {
  redirect("/equipo/lab");
}
