import { useEffect, useState } from 'react';
import { Building2, Database, RefreshCw, ShieldCheck } from 'lucide-react';
import { checkHealth } from './api';

type Status = 'checking' | 'ready' | 'unavailable';

export default function App() {
  const [status, setStatus] = useState<Status>('checking');
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    checkHealth(controller.signal).then(ok => {
      if (!controller.signal.aborted) setStatus(ok ? 'ready' : 'unavailable');
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('unavailable');
    });
    return () => controller.abort();
  }, [attempt]);
  return (
    <div className="min-h-screen bg-ivory text-forest">
      <header className="sticky top-0 z-10 border-b border-emerald-900/10 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3"><img src="/logo.svg" alt="" width="42" height="42" /><div><p className="font-bold tracking-wide">IMMO MALI PRO</p><p className="text-xs text-gray-600">Une solution BTDIGIT</p></div></div>
          <span className="rounded-full bg-forest/5 px-3 py-1 text-xs font-semibold">P01</span>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-8">
        <section className="rounded-3xl bg-forest p-6 text-white sm:p-10">
          <p className="mb-2 text-sm font-semibold tracking-widest text-gold">FONDATIONS TECHNIQUES</p>
          <h1 className="text-3xl font-bold sm:text-5xl">L’immobilier, autrement.</h1>
          <p className="mt-3 max-w-xl text-emerald-50">Le socle de la plateforme immobilière adaptée au Mali. Les interfaces métier validées en P00 seront intégrées progressivement.</p>
        </section>
        <section aria-label="État du socle" className="mt-6 grid gap-4 md:grid-cols-3">
          <article className="rounded-2xl border border-gray-200 bg-white p-5"><Database aria-hidden="true" /><h2 className="mt-3 font-semibold">Services API</h2><p role="status" className="mt-2 text-sm">{status === 'checking' ? 'Vérification…' : status === 'ready' ? 'API, base et Redis disponibles' : 'Services indisponibles'}</p><button type="button" className="mt-4 inline-flex items-center gap-2 rounded-lg border px-3 py-2 text-sm font-semibold" onClick={() => {setStatus('checking');setAttempt(n => n+1);}}><RefreshCw size={16} /> Réessayer</button></article>
          <article className="rounded-2xl border border-gray-200 bg-white p-5"><Building2 aria-hidden="true" /><h2 className="mt-3 font-semibold">Gestion immobilière</h2><p className="mt-2 text-sm">Patrimoine, loyers, foncier et annonces — modules à venir.</p></article>
          <article className="rounded-2xl border border-gray-200 bg-white p-5"><ShieldCheck aria-hidden="true" /><h2 className="mt-3 font-semibold">Sécurité</h2><p className="mt-2 text-sm">Authentification et MFA prévues en P02, isolation et RBAC en P03.</p></article>
        </section>
        <p className="mt-6 text-sm text-gray-600">Environnement de développement local. Aucune donnée réelle ni opération financière.</p>
      </main>
    </div>
  );
}
