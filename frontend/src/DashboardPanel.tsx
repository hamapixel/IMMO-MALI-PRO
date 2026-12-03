import {useEffect,useState} from 'react';
import {House,Users,Wallet,CreditCard,ShoppingBag,AlertCircle,ArrowRight,RefreshCw,BarChart3} from 'lucide-react';
import type {Organization} from './organizations';
export type DashboardTab='properties'|'tenants'|'leases'|'rents'|'cash'|'sales';
type Data={date:string;property:{total:number;available:number;occupied:number;maintenance:number;other:number}|null;rent:{active_leases:number;active_tenants:number;late:number;late_tenants:number;received:number;trend:{month:string;amount:number}[]}|null;cash:{balance:number}|null;sales:{active:number;received:number}|null};
const fmt=new Intl.NumberFormat('fr-FR');
const money=(n:number)=>fmt.format(n)+' FCFA';
const month=(v:string)=>new Intl.DateTimeFormat('fr-FR',{month:'short',timeZone:'UTC'}).format(new Date(v+'T00:00:00Z'));
const shortcuts=[{tab:'properties',label:'Gérer les biens',icon:House},{tab:'tenants',label:'Gérer les locataires',icon:Users},{tab:'leases',label:'Gérer les baux',icon:CreditCard},{tab:'rents',label:'Enregistrer un règlement',icon:Wallet},{tab:'cash',label:'Consulter la caisse',icon:Wallet},{tab:'sales',label:'Suivre les ventes',icon:ShoppingBag}] as const;
export default function DashboardPanel({org,allowed,onNavigate}:{org:Organization;allowed:DashboardTab[];onNavigate:(tab:DashboardTab)=>void}){
 const [data,setData]=useState<Data|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState(''),[revision,setRevision]=useState(0);
 useEffect(()=>{const c=new AbortController();setLoading(true);setError('');setData(null);
 // An optional overview failure must not interrupt the authenticated workspace.
 fetch('/api/v1/dashboard/'+encodeURIComponent(org.id)+'/',{signal:c.signal,credentials:'same-origin',cache:'no-store'}).then(async r=>{if(!r.ok)throw new Error();return await r.json() as Data;}).then(d=>{if(!c.signal.aborted)setData(d);}).catch(()=>{if(!c.signal.aborted)setError('Les indicateurs sont momentanément indisponibles. Vos autres rubriques restent accessibles.');}).finally(()=>{if(!c.signal.aborted)setLoading(false);});return()=>c.abort();},[org.id,org.permissions.join('|'),revision]);
 const p=data?.property,r=data?.rent;
 const max=Math.max(1,...(r?.trend.map(x=>x.amount)??[]));
 const open=(tab:DashboardTab)=>allowed.includes(tab)?()=>onNavigate(tab):undefined;
 const metrics=[
 ...(p?[{label:'Biens et logements',value:fmt.format(p.total),detail:fmt.format(p.available)+' disponibles · '+fmt.format(p.occupied)+' occupés',icon:House,tab:'properties' as const}]:[]),
 ...(r?[{label:'Locataires avec bail actif',value:fmt.format(r.active_tenants),detail:fmt.format(r.active_leases)+' baux actifs',icon:Users,tab:'tenants' as const},{label:'Loyers encaissés ce mois',value:money(r.received),detail:'Versements non annulés',icon:Wallet,tab:'rents' as const},{label:'Loyers en retard',value:money(r.late),detail:fmt.format(r.late_tenants)+' locataire(s) concerné(s)',icon:AlertCircle,tab:'rents' as const}]:[]),
 ...(data?.cash?[{label:'Solde de trésorerie',value:money(data.cash.balance),detail:'Tous comptes autorisés',icon:CreditCard,tab:'cash' as const}]:[]),
 ...(data?.sales?[{label:'Ventes encaissées ce mois',value:money(data.sales.received),detail:fmt.format(data.sales.active)+' ventes sous contrat',icon:ShoppingBag,tab:'sales' as const}]:[])];
 return <section className="commercial-dashboard">
 <div className="dashboard-title"><div><h2>Vue d’ensemble</h2><p className="workspace-muted">{data?'Situation au '+new Intl.DateTimeFormat('fr-FR',{dateStyle:'long',timeZone:'UTC'}).format(new Date(data.date+'T00:00:00Z')):'Suivez votre activité immobilière.'}</p></div><button type="button" className="workspace-button" onClick={()=>setRevision(x=>x+1)} disabled={loading}><RefreshCw size={16}/> Actualiser les chiffres</button></div>
 {loading&&<p role="status" className="workspace-muted">Chargement des indicateurs…</p>}
 {error&&<p role="alert" className="workspace-muted">{error}</p>}
 {data&&<>{metrics.length===0?<p className="workspace-muted">Aucun indicateur métier autorisé pour ce compte.</p>:<div className="dashboard-kpis">{metrics.map(m=><article className="workspace-card dashboard-kpi" key={m.label}><div className="dashboard-kpi-top"><span className={'dashboard-symbol '+(m.label==='Loyers en retard'?'dashboard-warning':'')}><m.icon size={20}/></span>{open(m.tab)&&<button type="button" className="icon-button" aria-label={'Ouvrir : '+m.label} onClick={open(m.tab)}><ArrowRight size={16}/></button>}</div><span>{m.label}</span><strong>{m.value}</strong><small>{m.detail}</small></article>)}</div>}
 {(p||r)&&<div className="dashboard-analysis">
 {r&&<section className="workspace-card dashboard-trend"><div className="dashboard-title"><div><h3><BarChart3 size={18}/> Loyers encaissés</h3><p className="workspace-muted">6 derniers mois · règlements non annulés</p></div></div><div className="dashboard-bars" role="img" aria-label={r.trend.map(x=>month(x.month)+': '+money(x.amount)).join(', ')}>{r.trend.map(x=><div className="dashboard-bar" key={x.month}><span className="dashboard-bar-value">{x.amount?fmt.format(x.amount):'0'}</span><div className="dashboard-bar-track"><div style={{height:(x.amount/max*100)+'%'}}/></div><small>{month(x.month)}</small></div>)}</div></section>}
 {p&&<section className="workspace-card dashboard-occupancy"><h3>Situation du patrimoine</h3><p className="workspace-muted">Biens autonomes et logements, sans double comptage</p><div className="dashboard-distribution" aria-hidden="true">{[p.occupied,p.available,p.maintenance,p.other].map((n,i)=><span key={i} className={'dashboard-segment-'+i} style={{flex:n||0}}/>)}</div>{[['Occupés',p.occupied],['Disponibles',p.available],['En travaux',p.maintenance],['Autres statuts',p.other]].map(([label,n],i)=><div className="dashboard-legend" key={label}><span className={'dashboard-segment-'+i}/><span>{label}</span><strong>{n}</strong></div>)}</section>}
 </div>}</>}
 {shortcuts.some(x=>allowed.includes(x.tab))&&<section className="workspace-card dashboard-quick"><h3>Accès rapides</h3><div>{shortcuts.filter(x=>allowed.includes(x.tab)).map(x=><button type="button" key={x.tab} className="workspace-button" onClick={()=>onNavigate(x.tab)}><x.icon size={18}/><span>{x.label}</span><ArrowRight size={16}/></button>)}</div></section>}
 </section>;
}
