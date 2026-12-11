"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { getSession, post, setSession, type Session } from "@/lib/api";
import { homeFor } from "@/lib/session";

export default function Login() {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const s = getSession();
    if (s && homeFor(s.role) !== "/") router.replace(homeFor(s.role));
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const s = await post<Session>("/auth/login", { code: code.trim() });
      const home = homeFor(s.role);
      if (home === "/") {
        setError("Este código no tiene una vista asignada. Hablá con la organización.");
        return;
      }
      setSession(s);
      router.push(home);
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
            Código de acceso
          </Label>
          <Input
            id="code"
            aria-describedby="code-hint"
            autoFocus
            autoComplete="off"
            autoCapitalize="characters"
            placeholder="EQ1A2B"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            className="num h-14 border-input bg-surface text-xl tracking-[0.3em] uppercase"
          />
          <p id="code-hint" className="text-sm text-muted-foreground">
            Equipos, jurado y organización entran con el código que les dimos.
          </p>
        </div>
        {error && <p className="text-danger">{error}</p>}
        <Button type="submit" size="lg" className="h-12 w-full text-base font-semibold" disabled={busy || !code.trim()}>
          {busy ? "Entrando…" : "Entrar"}
        </Button>
      </form>
    </main>
  );
}
