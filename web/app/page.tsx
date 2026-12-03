"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getSession, post, setSession, type Session } from "@/lib/api";

const HOME: Record<string, string> = { team: "/equipo/lab" };

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const s = getSession();
    if (s?.role === "team") router.replace(HOME.team);
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await post<Session>("/auth/login", { code });
      if (s.role !== "team") {
        setError("Por ahora esta pantalla es solo para equipos. La vista del jurado llega pronto.");
        return;
      }
      setSession(s);
      router.push(HOME.team);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No pudimos ingresar.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col justify-center px-6 py-16">
      <p className="num text-sm font-semibold tracking-widest text-primary">TECH TREK · GTM LAB</p>
      <h1 className="mt-4 text-4xl">Tu startup arranca en blanco.</h1>
      <p className="mt-3 text-lg text-muted-foreground">
        Esta noche la armás pieza por pieza, la lanzás a un mercado simulado y respondés a lo que pase.
        Todo lo que decidas queda registrado para el jurado.
      </p>
      <form onSubmit={submit} className="mt-10 space-y-4">
        <div className="space-y-2">
          <Label htmlFor="code" className="eyebrow">
            Código de equipo
          </Label>
          <Input
            id="code"
            autoFocus
            autoComplete="off"
            autoCapitalize="characters"
            placeholder="EQ1A2B"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="num h-14 border-input bg-surface text-xl tracking-[0.3em] uppercase"
          />
        </div>
        {error && <p className="text-danger">{error}</p>}
        <Button type="submit" size="lg" className="h-12 w-full text-base font-semibold" disabled={busy || !code.trim()}>
          {busy ? "Entrando…" : "Entrar al Lab"}
        </Button>
      </form>
    </main>
  );
}
