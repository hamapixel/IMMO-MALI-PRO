import { useEffect, useState, type FormEvent } from 'react';
import { getOrganizations,getOrg,mutateOrg,type Organization,type Role,type Member,type Invitation,type Audit } from './organizations';
import type { User } from './auth';

type Tab='home'|'roles'|'staff'|'invitations'|'audit';
const labels:Record<Tab,string>={home:'Accueil',roles:'Rôles et permissions',staff:'Personnel',invitations:'Invitations',audit:'Journal d’audit'};
const auditLabels:Record<string,string>={'organization.created':'Organisation créée','role.created':'Rôle créé','role.updated':'Rôle modifié','membership.updated':'Accès employé modifié','invitation.created':'Invitation créée','invitation.accepted':'Invitation acceptée','invitation.revoked':'Invitation révoquée'};
function toggle<T>(values:T[],v:T){return values.includes(v)?values.filter(x=>x!==v):[...values,v];}
function RoleChecks({roles,value,onChange}:{roles:Role[];value:number[];onChange:(v:number[])=>void}){
 return <div className="workspace-permissions">{roles.map(r=><label key={r.id} className="workspace-check"><input type="checkbox" checked={value.includes(r.id)} onChange={()=>onChange(toggle(value,r.id))}/>{r.name}</label>)}</div>;
}
export default function Workspace({user,onLogout,onReauthenticate,busy,error}:{user:User;onLogout:()=>void;onReauthenticate:()=>void;busy:boolean;error:string}){
 const [orgs,setOrgs]=useState<Organization[]>([]);
 const [orgId,setOrgId]=useState('');
 const [tab,setTab]=useState<Tab>('home');
 const [loading,setLoading]=useState(true);
 const [pending,setPending]=useState(false);
 const [failure,setFailure]=useState('');
 const [message,setMessage]=useState('');
 const [revision,setRevision]=useState(0);
 const [roles,setRoles]=useState<Role[]>([]);
 const [catalog,setCatalog]=useState<Record<string,string>>({});
 const [members,setMembers]=useState<Member[]>([]);
 const [invitations,setInvitations]=useState<Invitation[]>([]);
 const [audits,setAudits]=useState<Audit[]>([]);
 const [editing,setEditing]=useState<number|null>(null);
 const [roleName,setRoleName]=useState('');
 const [permissions,setPermissions]=useState<string[]>([]);
 const [email,setEmail]=useState('');
 const [inviteRoles,setInviteRoles]=useState<number[]>([]);
 const [token,setToken]=useState('');
 const [issued,setIssued]=useState('');
 const [memberRoles,setMemberRoles]=useState<Record<number,number[]>>({});
 const org=orgs.find(o=>o.id===orgId);
 useEffect(()=>{
  const controller=new AbortController();
  getOrganizations(controller.signal).then(items=>{if(controller.signal.aborted)return;setOrgs(items);setOrgId(prev=>items.some(o=>o.id===prev)?prev:items[0]?.id??'');}).catch(e=>{if(!controller.signal.aborted){setOrgs([]);setOrgId('');setFailure(e instanceof Error?e.message:'Accès indisponible.');}}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return ()=>controller.abort();
 },[revision]);
 useEffect(()=>{
  if(!org?.is_owner||tab==='home')return;
  const controller=new AbortController();
  async function load(){
   if(!org)return;
   try{
    const r=await getOrg<{roles:Role[];catalog:Record<string,string>}>(org.id+'/roles/',controller.signal);
    if(controller.signal.aborted)return;
    setRoles(r.roles);setCatalog(r.catalog);
    if(tab==='staff'){const m=await getOrg<Member[]>(org.id+'/members/',controller.signal);if(!controller.signal.aborted){setMembers(m);setMemberRoles(Object.fromEntries(m.map(x=>[x.id,x.role_ids])));}}
    if(tab==='invitations'){const i=await getOrg<Invitation[]>(org.id+'/invitations/',controller.signal);if(!controller.signal.aborted)setInvitations(i);}
    if(tab==='audit'){const a=await getOrg<Audit[]>(org.id+'/audit/',controller.signal);if(!controller.signal.aborted)setAudits(a);}
   }catch(e){if(!controller.signal.aborted)setFailure(e instanceof Error?e.message:'Accès indisponible.');}
  }
  void load();return()=>controller.abort();
 },[org?.id,org?.is_owner,tab,revision]);
 function resetRole(){setEditing(null);setRoleName('');setPermissions([]);}
 function switchTab(next:Tab){setTab(next);setFailure('');setMessage('');setIssued('');resetRole();}
 function changeOrg(id:string){setOrgId(id);switchTab('home');setRoles([]);setCatalog({});setMembers([]);setInvitations([]);setAudits([]);setInviteRoles([]);setMemberRoles({});}
 async function run(action:()=>Promise<void>){if(pending)return;setPending(true);setFailure('');setMessage('');try{await action();}catch(e){setFailure(e instanceof Error?e.message:'Opération impossible.');}finally{setPending(false);}}
 function saveRole(e:FormEvent){e.preventDefault();if(!org)return;void run(async()=>{await mutateOrg(org.id+'/roles/'+(editing===null?'':editing+'/'),{name:roleName,permissions},editing===null?'POST':'PATCH');resetRole();setMessage('Rôle enregistré.');setRevision(n=>n+1);});}
 function invite(e:FormEvent){e.preventDefault();if(!org)return;void run(async()=>{const r=await mutateOrg<{token:string}>(org.id+'/invitations/',{email,role_ids:inviteRoles});setIssued(r.token);setEmail('');setInviteRoles([]);setMessage('Invitation créée. Transmettez le code en privé à son destinataire.');setRevision(n=>n+1);});}
 function accept(e:FormEvent){e.preventDefault();void run(async()=>{await mutateOrg('invitations/accept/',{token:token.trim()});setToken('');onReauthenticate();});}
 function saveMember(m:Member,active:boolean){if(!org)return;if(!active&&m.active&&!window.confirm('Suspendre immédiatement les accès de ce membre à cette organisation ?'))return;void run(async()=>{await mutateOrg(org.id+'/members/'+m.id+'/',{active,role_ids:memberRoles[m.id]??m.role_ids},'PATCH');setMessage('Accès mis à jour.');setRevision(n=>n+1);});}
 function revoke(i:Invitation){if(!org||!window.confirm('Révoquer cette invitation ?'))return;void run(async()=>{await mutateOrg(org.id+'/invitations/'+i.id+'/revoke/',{});setIssued('');setMessage('Invitation révoquée.');setRevision(n=>n+1);});}
 return <div className="workspace"><header className="workspace-header"><div><div className="auth-brand"><img src="/logo.svg" width="44" height="44" alt=""/><div><strong>IMMO MALI PRO</strong><small>Une solution BTDIGIT</small></div></div><button className="workspace-button" onClick={onLogout} disabled={busy||pending}>Se déconnecter</button></div></header><main className="workspace-main">
  <section className="workspace-hero"><p>Votre espace sécurisé</p><h1>Bienvenue, {user.name}</h1><p>{org?.name??(user.account_type==='client'?'Espace client':'Espace professionnel')}</p>{orgs.length>0&&<label className="auth-field">Organisation active<select value={orgId} onChange={e=>changeOrg(e.target.value)} disabled={pending}>{orgs.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label>}</section>
  {(error||failure)&&<p className="auth-error" role="alert">{error||failure}</p>}{message&&<p className="auth-success" role="status">{message}</p>}
  {loading?<p className="workspace-card">Chargement des accès…</p>:<>
   {org&&<nav className="workspace-tabs" aria-label="Navigation professionnelle">{(org.is_owner?['home','roles','staff','invitations','audit'] as Tab[]:['home'] as Tab[]).map(t=><button key={t} aria-pressed={tab===t} onClick={()=>switchTab(t)} disabled={pending}>{labels[t]}</button>)}</nav>}
   {(!org||tab==='home')&&<section className="workspace-card"><h2>{org?'Mon organisation':'Mon compte'}</h2><p className="workspace-muted">{org?(org.is_owner?'Vous êtes administrateur de cette organisation. Gérez vos collaborateurs quand vous le souhaitez.':'Accès collaborateur : vos droits sont définis par votre organisation.'):'Aucune organisation associée à ce compte.'}</p>{org&&<p className="workspace-muted mt-2">{org.permissions.length} permissions disponibles. Les modules métier seront intégrés progressivement.</p>}<button className="workspace-button mt-3" onClick={()=>{setLoading(true);setRevision(n=>n+1);}}>Actualiser mes accès</button></section>}
   {org?.is_owner&&tab==='roles'&&<div className="workspace-grid"><section className="workspace-card"><h2>{editing===null?'Créer un rôle':'Modifier un rôle'}</h2><form onSubmit={saveRole}><label className="auth-field">Nom du rôle<input value={roleName} onChange={e=>setRoleName(e.target.value)} maxLength={80} required/></label><div className="workspace-permissions">{Object.entries(catalog).map(([code,label])=><label className="workspace-check" key={code}><input type="checkbox" checked={permissions.includes(code)} onChange={()=>setPermissions(p=>toggle(p,code))}/>{label}</label>)}</div><button className="auth-primary" disabled={pending}>Enregistrer le rôle</button>{editing!==null&&<button type="button" className="workspace-button" onClick={resetRole}>Annuler</button>}</form></section><section className="workspace-card"><h2>Rôles disponibles</h2><div className="workspace-list">{roles.map(r=><article className="workspace-item" key={r.id}><h3>{r.name}</h3><p className="workspace-muted">{r.permissions.length} permissions</p><button className="workspace-button mt-2" onClick={()=>{setEditing(r.id);setRoleName(r.name);setPermissions(r.permissions);}} disabled={pending}>Modifier</button></article>)}</div></section></div>}
   {org?.is_owner&&tab==='staff'&&<section className="workspace-card"><h2>Personnel</h2><p className="workspace-muted">Le directeur peut gérer son activité sans recruter de collaborateurs.</p><button className="workspace-button mt-3" onClick={()=>switchTab('invitations')}>Inviter un employé</button><div className="workspace-list">{members.map(m=><article className="workspace-item" key={m.id}><h3>{m.name}</h3><p className="workspace-muted">{m.email}</p><span className="workspace-pill">{m.is_owner?'Administrateur':m.active?'Actif':'Suspendu'}</span>{!m.is_owner&&<><RoleChecks roles={roles} value={memberRoles[m.id]??m.role_ids} onChange={v=>setMemberRoles(old=>({...old,[m.id]:v}))}/><div className="workspace-inline"><button className="workspace-button" disabled={pending} onClick={()=>saveMember(m,m.active)}>Enregistrer les rôles</button><button className="workspace-button" disabled={pending} onClick={()=>saveMember(m,!m.active)}>{m.active?'Suspendre':'Réactiver'}</button></div></>}</article>)}</div></section>}
   {org?.is_owner&&tab==='invitations'&&<section className="workspace-card"><h2>Inviter un collaborateur</h2><form onSubmit={invite}><label className="auth-field">E-mail du collaborateur<input type="email" value={email} onChange={e=>setEmail(e.target.value)} required/></label><RoleChecks roles={roles} value={inviteRoles} onChange={setInviteRoles}/><button className="auth-primary" disabled={pending||inviteRoles.length===0}>Créer l’invitation</button></form>{issued&&<div className="recovery-box"><p>Code privé, valable 24 heures et affiché une seule fois.</p><input aria-label="Code d’invitation à transmettre" className="workspace-token" value={issued} readOnly onFocus={e=>e.target.select()}/></div>}<h2>Invitations récentes</h2><div className="workspace-list">{invitations.map(i=><article className="workspace-item" key={i.id}><h3>{i.email}</h3><p className="workspace-muted">{i.used?'Acceptée':i.revoked?'Révoquée':Date.parse(i.expires_at)<=Date.now()?'Expirée':'En attente'} · {new Date(i.expires_at).toLocaleString('fr-FR')}</p>{!i.used&&!i.revoked&&<button className="workspace-button mt-2" disabled={pending} onClick={()=>revoke(i)}>Révoquer</button>}</article>)}</div></section>}
   {org?.is_owner&&tab==='audit'&&<section className="workspace-card"><h2>Journal d’audit</h2><div className="workspace-list">{audits.map(a=><article className="workspace-item" key={a.id}><h3>{auditLabels[a.action]??a.action}</h3><p className="workspace-muted">{new Date(a.created_at).toLocaleString('fr-FR')} · Utilisateur #{a.actor_id}</p></article>)}</div></section>}
   {(!org||tab==='home')&&<section className="workspace-card"><h2>Rejoindre une organisation</h2><p className="workspace-muted">Utilisez le code privé reçu du directeur. Votre e-mail doit correspondre à l’invitation.</p><form onSubmit={accept}><label className="auth-field">Code d’invitation<input value={token} onChange={e=>setToken(e.target.value)} required minLength={30} maxLength={100} autoComplete="off"/></label><button className="auth-primary" disabled={pending}>Accepter l’invitation</button></form></section>}
  </>}
 </main></div>;
}
