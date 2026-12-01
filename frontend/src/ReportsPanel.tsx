import {useEffect,useState} from 'react';
import {BarChart3,Building2,Wallet,ShoppingBag,FileSpreadsheet,Printer,FileText,ChevronLeft,ChevronRight,RefreshCw} from 'lucide-react';
import {apiFetch} from './sessionEvents';
import type {Organization} from './organizations';
type Kind='finance'|'property'|'rent'|'sales';
type Metric={label:string;value:number;money:boolean};
type Analytics={title:string;money:boolean;groups:{label:string;values:{label:string;value:number}[]}[]};
type Report={chart:Analytics;totals:Metric[];title:string;period:string;headers:string[];rows:(string|number)[][];metrics:{label:string;value:number;money:boolean}[];note:string;count:number;page:number;pages:number;branches:{id:number;name:string}[]};
const tabs=[{id:'finance',label:'Finances',icon:Wallet,needs:['cash.view']},{id:'property',label:'Immobilier',icon:Building2,needs:['property.view']},{id:'rent',label:'Loyers',icon:BarChart3,needs:['tenant.view']},{id:'sales',label:'Ventes',icon:ShoppingBag,needs:['land.view','cash.view']}] as const;
const money=(n:number)=>new Intl.NumberFormat('fr-FR').format(n)+' FCFA';
const iso=(d:Date)=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
function range(p:string){const t=new Date(),a=new Date(t);if(p==='week')a.setDate(a.getDate()-(a.getDay()+6)%7);if(p==='month')a.setDate(1);if(p==='year')a.setMonth(0,1);return [iso(a),iso(t)];}
function ReportChart({chart}:{chart:Analytics}){
 const max=Math.max(1,...chart.groups.flatMap(g=>g.values.map(v=>Math.abs(v.value))));
 const format=(v:number)=>chart.money?money(v):new Intl.NumberFormat('fr-FR').format(v);
 return <section className="workspace-card reports-chart" aria-label={chart.title}><h3>{chart.title}</h3>{!chart.groups.some(g=>g.values.some(v=>v.value!==0))?<p className="workspace-muted">Aucune activité à représenter pour cette sélection.</p>:<div className="reports-chart-scroll">{chart.groups.map(g=><div key={g.label} className="reports-chart-group"><strong>{g.label}</strong>{g.values.map((v,i)=><div className="reports-chart-row" key={v.label}><span className="reports-chart-label">{v.label}</span><div><div className="reports-chart-track" aria-hidden="true"><span className={'reports-chart-fill reports-series-'+(i%4)} style={{width:(Math.abs(v.value)/max*100)+'%'}}/></div><span className="reports-chart-value">{format(v.value)}</span></div></div>)}</div>)}</div>}</section>;
}
export default function ReportsPanel({org}:{org:Organization}){
 const allowed=tabs.filter(t=>t.needs.every(p=>org.permissions.includes(p))&&(t.id!=='rent'||org.permissions.some(p=>['rent.collect','rent.reverse','receipt.print'].includes(p))));
 const [kind,setKind]=useState<Kind>(allowed[0]?.id??'finance'),[preset,setPreset]=useState('month'),[start,setStart]=useState(()=>range('month')[0]),[end,setEnd]=useState(()=>range('month')[1]),[branch,setBranch]=useState(''),[q,setQ]=useState(''),[page,setPage]=useState(1),[paper,setPaper]=useState('landscape'),[revision,setRevision]=useState(0);
 const [data,setData]=useState<Report|null>(null),[branches,setBranches]=useState<Report['branches']>([]),[error,setError]=useState(''),[loading,setLoading]=useState(true);
 const params=new URLSearchParams({start,end,branch,q,page:String(page)}),url='/api/v1/reports/'+org.id+'/'+kind+'/?'+params.toString();
 const authorized=org.permissions.includes('report.financial')&&allowed.some(t=>t.id===kind);
 useEffect(()=>{if(!authorized)return;const c=new AbortController();setLoading(true);setData(null);setError('');apiFetch(url,{signal:c.signal,credentials:'same-origin',cache:'no-store'}).then(async r=>{const body=await r.json();if(!r.ok)throw new Error(typeof body.detail==='string'?body.detail:'Rapport indisponible.');return body as Report;}).then(d=>{if(!c.signal.aborted){setData(d);setBranches(d.branches);}}).catch(e=>{if(!c.signal.aborted)setError(e instanceof Error?e.message:'Erreur de chargement.');}).finally(()=>{if(!c.signal.aborted)setLoading(false);});return()=>c.abort();},[url,revision,authorized]);
 function period(p:string){setPreset(p);setPage(1);if(p!=='custom'){const [a,b]=range(p);setStart(a);setEnd(b);}}
 function exportUrl(mode:string){return url+'&export='+mode+'&paper='+paper;}
 if(!authorized)return <p className="auth-error">Aucun rapport autorisé pour ce compte.</p>;
 return <section className="reports-page">
 <div className="reports-intro"><div><h2>Rapports et analyses</h2><p className="workspace-muted">Indicateurs, registres et documents de votre organisation.</p></div><button className="workspace-button" onClick={()=>setRevision(n=>n+1)}><RefreshCw size={16}/> Actualiser</button></div>
 <div className="reports-tabs" aria-label="Types de rapports">{allowed.map(t=><button key={t.id} aria-pressed={kind===t.id} onClick={()=>{setKind(t.id);setPage(1);setBranch('');setQ('');}}><t.icon size={19}/>{t.label}</button>)}</div>
 <div className="workspace-card reports-filters">
 {kind!=='property'&&<label className="auth-field">Période<select value={preset} onChange={e=>period(e.target.value)}><option value="today">Aujourd’hui</option><option value="week">Cette semaine</option><option value="month">Ce mois</option><option value="year">Cette année</option><option value="custom">Personnalisée</option></select></label>}
 {kind!=='property'&&preset==='custom'&&<><label className="auth-field">Début<input type="date" lang="fr" value={start} onChange={e=>{setStart(e.target.value);setPage(1);}}/></label><label className="auth-field">Fin<input type="date" lang="fr" value={end} onChange={e=>{setEnd(e.target.value);setPage(1);}}/></label></>}
 <label className="auth-field">Agence<select value={branch} onChange={e=>{setBranch(e.target.value);setPage(1);}}><option value="">Toutes les agences autorisées</option>{branches.map(b=><option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
 <label className="auth-field">Recherche<input value={q} maxLength={100} placeholder="Rechercher…" onChange={e=>{setQ(e.target.value);setPage(1);}}/></label>
 </div>
 {loading&&<p role="status" className="workspace-muted">Chargement du rapport…</p>}
 {error&&<p role="alert" className="auth-error">{error}</p>}
 {data&&!loading&&<><div className="reports-metrics">{data.metrics.map(m=><article key={m.label} className="workspace-card"><span>{m.label}</span><strong>{m.money?money(m.value):m.value}</strong></article>)}</div>
 <ReportChart chart={data.chart}/>
 <section className="workspace-card reports-document"><div><h3>{data.title}</h3><p className="workspace-muted">{data.period} · {data.count} ligne(s)</p></div><div className="reports-actions"><label className="auth-field">Orientation<select value={paper} onChange={e=>setPaper(e.target.value)}><option value="landscape">A4 paysage</option><option value="portrait">A4 portrait</option></select></label><a className="workspace-button" href={exportUrl('xlsx')}><FileSpreadsheet size={17}/> Excel</a><a className="workspace-button" href={exportUrl('pdf')} download><FileText size={17}/> Télécharger PDF</a><a className="property-primary" href={exportUrl('print')} target="_blank" rel="noopener noreferrer"><Printer size={17}/> Impression</a></div>
 <p className="reports-note">{data.note}</p>
 {data.rows.length===0?<p className="empty-list">Aucune donnée pour ces filtres.</p>:<><div className="reports-table"><table><thead><tr>{data.headers.map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{data.rows.map((r,i)=><tr key={i}>{r.map((v,j)=><td key={j}>{typeof v==='number'?money(v):v}</td>)}</tr>)}</tbody></table></div><div className="reports-mobile">{data.rows.map((r,i)=><article key={i}>{r.map((v,j)=><div key={j}><span>{data.headers[j]}</span><strong>{typeof v==='number'?money(v):v}</strong></div>)}</article>)}</div></>}
 <section className="reports-total-section" aria-label="Totaux de la sélection"><h3>Totaux de la sélection</h3><p className="workspace-muted">Toutes les lignes filtrées, pas uniquement la page affichée.</p><div className="reports-totals">{data.totals.map(m=><div key={m.label}><span>{m.label}</span><strong>{m.money?money(m.value):m.value}</strong></div>)}</div></section><div className="list-pagination"><span>Page {data.page}/{data.pages}</span><button className="icon-button" aria-label="Page précédente" disabled={data.page<=1} onClick={()=>setPage(data.page-1)}><ChevronLeft size={18}/></button><button className="icon-button" aria-label="Page suivante" disabled={data.page>=data.pages} onClick={()=>setPage(data.page+1)}><ChevronRight size={18}/></button></div></section></>}
 </section>;
}
