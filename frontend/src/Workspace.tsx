import type {DashboardTab,DashboardIntent} from './DashboardPanel';
import NotificationCenter from './NotificationCenter';
import { Suspense, useEffect, useState, type FormEvent, type ReactNode } from 'react';
import { getOrganizations,getOrg,mutateOrg,type Organization,type Role,type Member,type Invitation,type Audit } from './organizations';
import type { User } from './auth';
import {currentInvitation,invitationLink,invitationToken,clearInvitation} from './invitationLinks';
import {AgencyIdentity,ChangePassword,OrganizationAvatar} from './AgencyIdentity';
import PaymentReturn,{liveReturnReference} from './PaymentReturn';
import SandboxPaymentReturn,{sandboxReturnReference} from './SandboxPaymentReturn';
import { LayoutDashboard, Users, ShieldCheck, MailPlus, History, UserRound, Link2, RefreshCw, PanelLeftClose, PanelLeftOpen, Menu, X, LogOut, Building2, Search, ChevronLeft, ChevronRight, FileCheck, House, CreditCard, Wallet, Percent, Map, ShoppingBag, CalendarDays, Wrench, type LucideIcon } from 'lucide-react';
import { DeviceControls, Modal } from './DeviceControls';
import { recordServerContact, readServerContact } from './device';
import { checkHealth } from './api';
import type {AdminTab} from './PlatformPanel';
import {AppLoading,AppErrorBoundary} from './AppStatus';
import {lazyScreen} from './lazyScreen';

const DashboardPanel=lazyScreen(()=>import('./DashboardPanel'));
const PlatformPanel=lazyScreen(()=>import('./PlatformPanel'));
const DossierPanel=lazyScreen(()=>import('./DossierPanel'));
const MyPlanPanel=lazyScreen(()=>import('./MyPlanPanel'));
const PropertyPanel=lazyScreen(()=>import('./PropertyPanel'));
const ClientPanel=lazyScreen(()=>import('./ClientPanel'));
const LeasePanel=lazyScreen(()=>import('./LeasePanel'));
const RentPanel=lazyScreen(()=>import('./RentPanel'));
const CashPanel=lazyScreen(()=>import('./CashPanel'));
const PayoutPanel=lazyScreen(()=>import('./PayoutPanel'));
const LandPanel=lazyScreen(()=>import('./LandPanel'));
const SalePanel=lazyScreen(()=>import('./SalePanel'));
const OperationsPanel=lazyScreen(()=>import('./OperationsPanel'));
const ClientPortal=lazyScreen(()=>import('./ClientPortal'));
const ReportsPanel=lazyScreen(()=>import('./ReportsPanel'));
const ListingPanel=lazyScreen(()=>import('./ListingPanel'));


type Tab=AdminTab|'roles'|'staff'|'invitations'|'audit'|'join'|'sync'|'dossier'|'my-plan'|'properties'|'branches'|'landlords'|'tenants'|'mandates'|'leases'|'rents'|'cash'|'payouts'|'land'|'buyers'|'sellers'|'sales'|'tasks'|'prospects'|'visits'|'maintenance'|'portal'|'listings'|'moderation'|'reports';
const labels:Record<Tab,string>={home:'Accueil',roles:'Rôles et permissions',staff:'Personnel',invitations:'Invitations',audit:'Journal d’audit',join:'Rejoindre une organisation',profile:'Mon profil',sync:'Connexion et synchronisation',agencies:'Agences immobilières',owners:'Propriétaires indépendants',verification:'Vérifications','platform-users':'Utilisateurs',plans:'Abonnements','platform-audit':'Audit plateforme',dossier:'Dossier administratif','my-plan':'Mon abonnement',properties:'Patrimoine immobilier',branches:'Agences et succursales',landlords:'Bailleurs',tenants:'Locataires',mandates:'Mandats de gestion',leases:'Contrats et baux',rents:'Loyers et encaissements',cash:'Caisse et comptabilité',payouts:'Commissions et reversements',land:'Foncier et réservations',buyers:'Acheteurs',sellers:'Vendeurs',sales:'Ventes immobilières',tasks:'Tâches et activités',prospects:'Prospection',visits:'Visites immobilières',maintenance:'Maintenance',portal:'Espace client',listings:'Mes annonces',moderation:'Modération des annonces',reports:'Rapports et documents'};
const icons:Record<Tab,LucideIcon>={home:LayoutDashboard,roles:ShieldCheck,staff:Users,invitations:MailPlus,audit:History,join:Link2,profile:UserRound,sync:RefreshCw,agencies:Building2,owners:House,verification:FileCheck,'platform-users':Users,plans:CreditCard,'platform-audit':History,dossier:FileCheck,'my-plan':CreditCard,properties:House,branches:Building2,landlords:UserRound,tenants:Users,mandates:FileCheck,leases:FileCheck,rents:CreditCard,cash:Wallet,payouts:Percent,land:Map,buyers:ShoppingBag,sellers:UserRound,sales:ShoppingBag,tasks:FileCheck,prospects:Users,visits:CalendarDays,maintenance:Wrench,portal:UserRound,listings:ShoppingBag,moderation:ShieldCheck,reports:History};
const auditLabels:Record<string,string>={'listing.created':'Annonce créée','listing.updated':'Annonce modifiée','listing.submit':'Annonce soumise','listing.withdraw':'Annonce retirée','listing.archive':'Annonce archivée','listing.approve':'Annonce publiée','listing.reject':'Annonce refusée','listing.photo_added':'Photo publique ajoutée','listing.photo_removed':'Photo publique retirée','portal.issued':'Code d’accès client créé','portal.claimed':'Demande d’accès client reçue','portal.approved':'Accès client confirmé','portal.revoked':'Accès client révoqué','portal.document':'Document client consulté','portal.maintenance_requested':'Signalement de locataire reçu','operations.created':'Dossier d’activité créé','operations.updated':'Dossier d’activité modifié','operations.transition':'Statut d’activité modifié','operations.converted':'Prospect converti','operations.provider_created':'Prestataire ajouté','operations.provider_updated':'Prestataire modifié','operations.expense_linked':'Dépense de maintenance rattachée','operations.exported':'Rapport d’activité exporté','operations.evidence_added':'Justificatif de maintenance ajouté','operations.evidence_downloaded':'Justificatif de maintenance téléchargé','sale.created':'Contrat de vente validé','sale.payment':'Règlement de vente enregistré','sale.remit':'Reversement vendeur enregistré','sale.operation_reversed':'Mouvement de vente corrigé','sale.completed':'Vente clôturée','sale.cancelled':'Vente annulée','sale.contract_printed':'Convention de vente imprimée','sale.receipt_printed':'Justificatif de vente imprimé','sale.report_exported':'Registre des ventes exporté','land.reservation_converted':'Réservation convertie en vente','organization.created':'Organisation créée','role.created':'Rôle créé','role.updated':'Rôle modifié','membership.updated':'Accès employé modifié','invitation.created':'Invitation créée','invitation.accepted':'Invitation acceptée','invitation.revoked':'Invitation révoquée','branch.created':'Succursale créée','branch.updated':'Succursale modifiée','property.created':'Bien créé','property.updated':'Bien modifié','property.assignment':'Affectations modifiées','unit.created':'Logement créé','unit.updated':'Logement modifié','property.photo_added':'Photo ajoutée','property.photo_removed':'Photo retirée','client.role_removed':'Relation client retirée','client.created':'Client créé','client.updated':'Client modifié','client.role_added':'Relation client ajoutée','client.assignment':'Affectations client modifiées','ownership.created':'Bien rattaché à un bailleur','mandate.created':'Mandat créé','mandate.updated':'Mandat modifié','mandate.active':'Mandat activé','mandate.ended':'Mandat terminé','client.document_added':'Document client ajouté','client.document_removed':'Document client retiré','client.document_downloaded':'Document client téléchargé','rent.generated':'Échéances générées','rent.operation_created':'Opération financière enregistrée','rent.operation_reversed':'Opération financière annulée','rent.receipt_printed':'Justificatif imprimé','report.exported':'Rapport exporté','subscription.assigned':'Abonnement attribué','verification.reviewed':'Décision de vérification administrative','verification.document_downloaded':'Pièce administrative téléchargée','organization.status':'Statut de l’organisation modifié','profile.updated':'Profil modifié','profile.password_changed':'Mot de passe modifié','payment.live_created':'Paiement d’abonnement préparé','payment.live_review':'Paiement à rapprocher'};
const accountLabels:Record<User['account_type'],string>={agency:'Agence immobilière',owner:'Propriétaire indépendant',client:'Client',superadmin:'Superadministration'};
function auditTitle(action:string){return auditLabels[action]??'Autre opération enregistrée';}
function auditDate(value:string){const date=new Date(value);return Number.isNaN(date.getTime())?'Date non renseignée':date.toLocaleString('fr-FR',{timeZone:'Africa/Bamako',dateStyle:'short',timeStyle:'medium'});}
function toggle<T>(values:T[],v:T){return values.includes(v)?values.filter(x=>x!==v):[...values,v];}
function FilteredList<T>({items,searchText,renderItem,label}:{items:T[];searchText:(item:T)=>string;renderItem:(item:T)=>ReactNode;label:string}){
 const [query,setQuery]=useState('');const [page,setPage]=useState(1);const size=8;
 const filtered=items.filter(i=>searchText(i).toLocaleLowerCase('fr').includes(query.trim().toLocaleLowerCase('fr')));
 const max=Math.max(1,Math.ceil(filtered.length/size));const current=Math.min(page,max);
 return <><label className="list-search"><Search size={17}/><input aria-label={'Rechercher '+label} placeholder={'Rechercher '+label+'…'} value={query} onChange={e=>{setQuery(e.target.value);setPage(1);}}/></label>
 <div className="workspace-list">{filtered.slice((current-1)*size,current*size).map(renderItem)}</div>
 {!filtered.length&&<p className="empty-list">Aucun résultat pour le moment.</p>}
 {filtered.length>size&&<div className="list-pagination"><span>{(current-1)*size+1}–{Math.min(current*size,filtered.length)} sur {filtered.length}</span><button type="button" className="icon-button" aria-label="Page précédente" disabled={current===1} onClick={()=>setPage(current-1)}><ChevronLeft size={18}/></button><button type="button" className="icon-button" aria-label="Page suivante" disabled={current===max} onClick={()=>setPage(current+1)}><ChevronRight size={18}/></button></div>}</>;
}
function RoleChecks({roles,value,onChange}:{roles:Role[];value:number[];onChange:(v:number[])=>void}){
 return <div className="workspace-permissions">{roles.map(r=><label key={r.id} className="workspace-check"><input type="checkbox" checked={value.includes(r.id)} onChange={()=>onChange(toggle(value,r.id))}/>{r.name}</label>)}</div>;
}
export type WorkspaceNavigation={orgId:string;tab:string};
type WorkspaceProps={user:User;onLogout:()=>void;onReauthenticate:()=>void;busy:boolean;error:string;initialNavigation?:WorkspaceNavigation;onNavigationChange?:(v:WorkspaceNavigation)=>void};
function returnMode(): 'live'|'sandbox'|null {
 return liveReturnReference()?'live':sandboxReturnReference()?'sandbox':null;
}
export default function Workspace(props:WorkspaceProps){
 const [mode,setMode]=useState(returnMode);
 const [destination,setDestination]=useState<WorkspaceNavigation|undefined>(undefined);
 useEffect(()=>{const resume=(event:PageTransitionEvent)=>{if(event.persisted){const next=returnMode();if(next)setMode(next);}};window.addEventListener('pageshow',resume);return()=>window.removeEventListener('pageshow',resume);},[]);
 function enter(orgId:string,tab:'home'|'my-plan'){setDestination({orgId,tab});setMode(null);}
 if(mode)return <main className="payment-return-screen"><header className="payment-return-brand"><img src="/logo.svg" alt="" width="44" height="44"/><div><strong>IMMO MALI</strong><small>Paiement sécurisé</small></div></header>{mode==='live'?<PaymentReturn onConfirmed={p=>enter(p.organization_id,'home')} onHistory={p=>enter(p.organization_id,'my-plan')} onDismiss={()=>setMode(null)}/>:<SandboxPaymentReturn onConfirmed={p=>enter(p.organization_id,'home')} onHistory={p=>enter(p.organization_id,'my-plan')} onDismiss={()=>setMode(null)}/>}</main>;
 return <WorkspaceContent {...props} initialNavigation={destination??props.initialNavigation}/>;
}

function WorkspaceContent({user,onLogout,onReauthenticate,busy,error,initialNavigation,onNavigationChange}:WorkspaceProps){
 const [orgs,setOrgs]=useState<Organization[]>([]);
 const [orgId,setOrgId]=useState(initialNavigation?.orgId??'');
 const [tab,setTab]=useState<Tab>(()=>user.account_type!=='superadmin'&&currentInvitation()?'join':initialNavigation&&Object.hasOwn(labels,initialNavigation.tab)?initialNavigation.tab as Tab:'home');
 const [loading,setLoading]=useState(true);
 const [intent,setIntent]=useState<DashboardIntent|undefined>();
 const [leaseTenant,setLeaseTenant]=useState<{id:number;name:string}|undefined>();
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
 const [token,setToken]=useState(currentInvitation);
 const [issued,setIssued]=useState('');
 const [memberRoles,setMemberRoles]=useState<Record<number,number[]>>({});
 const org=orgs.find(o=>o.id===orgId);
 const [collapsed,setCollapsed]=useState(false);
 const [mobileMenu,setMobileMenu]=useState(false);
 const [confirmation,setConfirmation]=useState<{title:string;description:string;action:()=>void}|null>(null);
 const [lastContact,setLastContact]=useState<string|null>(null);
 const [syncBusy,setSyncBusy]=useState(false);
 const [syncStatus,setSyncStatus]=useState('');
 const admin=user.account_type==='superadmin';
 const hasProperty=!!org?.permissions.some(p=>p==='property.view'||p==='property.create'||p==='property.update');
 const clientTabs:Tab[]=[];
 if(org?.kind==='agency'&&org.permissions.some(p=>p==='property.landlord.view'||p==='property.landlord.manage'))clientTabs.push('landlords');
 if(org?.permissions.some(p=>p==='tenant.view'||p==='tenant.manage'))clientTabs.push('tenants');
 if(org?.kind==='agency'&&org.is_owner&&org.permissions.includes('property.mandate.manage'))clientTabs.push('mandates');
 if(org?.permissions.some(p=>p==='lease.create'||p==='lease.validate')&&(org.is_owner||['tenant.view','property.view'].every(p=>org.permissions.includes(p))))clientTabs.push('leases');
 if(org?.permissions.some(p=>['rent.collect','rent.reverse','receipt.print'].includes(p)))clientTabs.push('rents');
 if(org?.permissions.includes('cash.view'))clientTabs.push('cash');
 if(org?.kind==='agency'&&org.permissions.includes('cash.view')&&org.permissions.some(p=>['payout.create','payout.approve','report.financial'].includes(p)))clientTabs.push('payouts');
 if(org?.permissions.includes('land.view'))clientTabs.push('land','buyers','sellers','sales');
 if(org?.permissions.includes('task.manage'))clientTabs.push('tasks');
 if(org?.permissions.includes('prospect.manage'))clientTabs.push('prospects');
 if(org?.permissions.includes('visit.manage'))clientTabs.push('visits');
 if(org?.permissions.includes('maintenance.manage'))clientTabs.push('maintenance');
 if(org?.permissions.some(p=>['listing.publish','listing.unpublish'].includes(p)))clientTabs.push('listings');
 if(org?.permissions.includes('report.financial')&& (org.permissions.includes('cash.view')||org.permissions.includes('property.view')||(org.permissions.includes('tenant.view')&&org.permissions.some(p=>['rent.collect','rent.reverse','receipt.print'].includes(p)))))clientTabs.push('reports');
 const nav:Tab[]=admin?['home','agencies','owners','platform-users','verification','moderation','plans','platform-audit','profile','sync']:org?.is_owner?['home',...(hasProperty?['properties'] as Tab[]:[]),'branches',...clientTabs,'portal','dossier','my-plan','roles','staff','invitations','audit','join','profile','sync']:['home',...(hasProperty?['properties'] as Tab[]:[]),...clientTabs,'portal','join','profile','sync'];
 useEffect(()=>{if(!loading&&!nav.includes(tab))setTab('home');else if(!loading)onNavigationChange?.({orgId,tab});},[loading,tab,orgId,nav.join('|'),onNavigationChange]);
 useEffect(()=>{let active=true;if(tab==='sync')void readServerContact().then(v=>{if(active)setLastContact(v);});return()=>{active=false;};},[tab]);
 async function verifyConnection(){setSyncBusy(true);setSyncStatus('');try{if(!await checkHealth())throw new Error();await recordServerContact();setLastContact(new Date().toISOString());setSyncStatus('Serveur disponible. Aucune opération métier en attente.');}catch{setSyncStatus('Serveur inaccessible. Réessayez lorsque la connexion est disponible.');}finally{setSyncBusy(false);}}

 useEffect(()=>{
  const controller=new AbortController();
  getOrganizations(controller.signal).then(items=>{if(controller.signal.aborted)return;setOrgs(items);if(!items.length&&user.account_type==='client'&&!initialNavigation)setTab(prev=>prev==='home'?'portal':prev);if(orgId&&!items.some(o=>o.id===orgId))setTab('home');setOrgId(prev=>items.some(o=>o.id===prev)?prev:items[0]?.id??'');}).catch(e=>{if(!controller.signal.aborted){setOrgs([]);setOrgId('');setFailure(e instanceof Error?e.message:'Accès indisponible.');}}).finally(()=>{if(!controller.signal.aborted)setLoading(false);});
  return ()=>controller.abort();
 },[revision]);
 useEffect(()=>{
  if(!org?.is_owner||!['roles','staff','invitations','audit'].includes(tab))return;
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
 function switchTab(next:Tab,nextIntent?:DashboardIntent){setIntent(nextIntent);setLeaseTenant(undefined);setMobileMenu(false);setTab(next);setFailure('');setMessage('');setIssued('');resetRole();}
 function openTenantLease(tenant:{id:number;name:string}){if(!nav.includes('leases')||!org?.permissions.includes('lease.create'))return;switchTab('leases','new');setLeaseTenant(tenant);}
 function changeOrg(id:string){setOrgId(id);switchTab('home');setRoles([]);setCatalog({});setMembers([]);setInvitations([]);setAudits([]);setInviteRoles([]);setMemberRoles({});}
 async function run(action:()=>Promise<void>){if(pending)return;setPending(true);setFailure('');setMessage('');try{await action();}catch(e){setFailure(e instanceof Error?e.message:'Opération impossible.');}finally{setPending(false);}}
 function saveRole(e:FormEvent){e.preventDefault();if(!org)return;void run(async()=>{await mutateOrg(org.id+'/roles/'+(editing===null?'':editing+'/'),{name:roleName,permissions},editing===null?'POST':'PATCH');resetRole();setMessage('Rôle enregistré.');setRevision(n=>n+1);});}
 function invite(e:FormEvent){e.preventDefault();if(!org)return;void run(async()=>{const r=await mutateOrg<{token:string}>(org.id+'/invitations/',{email,role_ids:inviteRoles});setIssued(r.token);setEmail('');setInviteRoles([]);setMessage('Invitation créée. Transmettez le lien en privé à son destinataire.');setRevision(n=>n+1);});}
 function accept(e:FormEvent){e.preventDefault();const value=invitationToken(token);if(!value){setFailure('Ce lien ou code d’invitation est invalide.');return;}void run(async()=>{await mutateOrg('invitations/accept/',{token:value});clearInvitation(value);setToken('');onReauthenticate();});}
 async function copyInvitation(){try{await navigator.clipboard.writeText(invitationLink(issued));setMessage('Lien d’invitation copié.');}catch{setFailure('Copie automatique indisponible. Sélectionnez le lien et copiez-le manuellement.');}}
 function saveMember(m:Member,active:boolean){if(!org)return;const action=()=>void run(async()=>{await mutateOrg(org.id+'/members/'+m.id+'/',{active,role_ids:memberRoles[m.id]??m.role_ids},'PATCH');setMessage('Accès mis à jour.');setRevision(n=>n+1);});if(!active&&m.active){setConfirmation({title:'Suspendre ce collaborateur ?',description:'Ses accès à cette organisation seront immédiatement retirés en ligne.',action});}else action();}
 function revoke(i:Invitation){if(!org)return;setConfirmation({title:'Révoquer cette invitation ?',description:'Le code ne pourra plus être utilisé.',action:()=>void run(async()=>{await mutateOrg(org.id+'/invitations/'+i.id+'/revoke/',{});setIssued('');setMessage('Invitation révoquée.');setRevision(n=>n+1);})});}
 if(!admin&&!loading&&tab==='portal')return <AppErrorBoundary><Suspense fallback={<AppLoading label="Chargement de votre espace client…"/>}><ClientPortal user={user} onLogout={onLogout} busy={busy} error={error} onProfessional={()=>switchTab(org?'home':'join')}/></Suspense></AppErrorBoundary>;
 return <div className={'workspace premium-workspace '+(collapsed?'sidebar-collapsed':'')}>
  <header className="premium-header"><div className="premium-header-start"><button type="button" className="icon-button desktop-toggle" aria-label={collapsed?'Développer le menu':'Réduire le menu'} onClick={()=>setCollapsed(v=>!v)}>{collapsed?<PanelLeftOpen size={21}/>:<PanelLeftClose size={21}/>}</button><button type="button" className="icon-button mobile-toggle" aria-label="Ouvrir le menu" aria-expanded={mobileMenu} onClick={()=>setMobileMenu(v=>!v)}><Menu size={23}/></button><img src="/logo.svg" width="36" height="36" alt=""/><strong>IMMO MALI</strong></div><div className="premium-header-end"><a className="icon-button" href="/annonces" title="Annonces publiques" aria-label="Annonces publiques"><ShoppingBag size={19}/></a><NotificationCenter/><DeviceControls compact/><button type="button" className="profile-chip" onClick={()=>switchTab('profile')} aria-label="Ouvrir mon profil"><OrganizationAvatar key={org?.id??user.id} org={org} name={user.name}/><span className="profile-name">{user.name}</span></button><button type="button" className="icon-button" onClick={onLogout} disabled={busy||pending} aria-label="Se déconnecter" title="Se déconnecter"><LogOut size={20}/></button></div></header>
  {mobileMenu&&<button className="sidebar-backdrop" aria-label="Fermer le menu" onClick={()=>setMobileMenu(false)}/>}
  <aside className={'premium-sidebar '+(mobileMenu?'mobile-open':'')}><div className="sidebar-org"><Building2 size={22}/><div><strong>{org?.name??(user.account_type==='superadmin'?'BTDIGIT':'Mon espace')}</strong><small>{user.account_type==='superadmin'?'Superadministration':org?.kind==='agency'?'Agence immobilière':org?.kind==='owner'?'Propriétaire indépendant':'Espace client'}</small></div><button className="icon-button mobile-toggle" aria-label="Fermer le menu latéral" onClick={()=>setMobileMenu(false)}><X size={19}/></button></div>
   {orgs.length>1&&<label className="auth-field sidebar-select">Organisation active<select value={orgId} onChange={e=>changeOrg(e.target.value)} disabled={pending}>{orgs.map(o=><option key={o.id} value={o.id}>{o.name}</option>)}</select></label>}
   <p className="sidebar-label">ESPACE DE TRAVAIL</p><nav aria-label="Navigation principale">{nav.map(t=>{const Icon=icons[t];return <button key={t} type="button" title={labels[t]} aria-label={labels[t]} aria-pressed={tab===t} onClick={()=>switchTab(t)} disabled={pending}><Icon size={19}/><span>{labels[t]}</span></button>;})}</nav><div className="sidebar-footer"><ShieldCheck size={17}/><span>Une solution BTDIGIT</span></div>
  </aside>
  <main className="workspace-main premium-main"><div className="page-heading"><div><p className="workspace-muted">{org?.name??'IMMO MALI'} / {labels[tab]}</p><h1>{tab==='home'?'Tableau de bord':labels[tab]}</h1></div>{org&&<span className="workspace-pill">{org.is_owner?'Administrateur':'Collaborateur'}</span>}</div>
  {tab==='home'&&<section className="workspace-hero"><p>Votre espace sécurisé</p><h2>Bienvenue, {user.name}</h2><p>{user.account_type==='superadmin'?'Superadministration BTDIGIT':org?.name??'Espace client'}</p></section>}
  {(error||failure)&&<p className="auth-error" role="alert">{error||failure}</p>}{failure&&!org&&!admin&&<button type="button" className="workspace-button" onClick={()=>{setFailure('');setLoading(true);setRevision(n=>n+1);}}>Réessayer les accès</button>}{message&&<p className="auth-success" role="status">{message}</p>}
  {loading||!nav.includes(tab)?<AppLoading label="Chargement de votre espace…"/>:<AppErrorBoundary key={orgId+'-'+tab}><Suspense fallback={<AppLoading label="Chargement de la rubrique…"/>}>

   {tab==='home'&&!admin&&org&&<DashboardPanel key={org.id} org={org} allowed={nav.filter((x):x is DashboardTab=>['landlords','properties','tenants','leases','rents','cash','sales'].includes(x))} onNavigate={switchTab}/>}
   {tab==='home'&&!admin&&<section className="workspace-card"><h2>{org?'Mon organisation':'Mon compte'}</h2><p className="workspace-muted">{org?(org.is_owner?'Vous êtes administrateur de cette organisation. Gérez vos collaborateurs quand vous le souhaitez.':'Accès collaborateur : vos droits sont définis par votre organisation.'):'Aucune organisation associée à ce compte.'}</p>{org&&<div className="dashboard-metrics"><article><ShieldCheck size={23}/><strong>{org.permissions.length}</strong><span>Permissions disponibles</span></article><article><Building2 size={23}/><strong>{orgs.length}</strong><span>Organisations accessibles</span></article><article><Users size={23}/><strong>{org.is_owner?'Directeur':'Employé'}</strong><span>Votre accès</span></article></div>}<button className="workspace-button mt-3" onClick={()=>{setLoading(true);setRevision(n=>n+1);}}>Actualiser mes accès</button></section>}
   {org?.is_owner&&tab==='roles'&&<div className="workspace-grid"><section className="workspace-card"><h2>{editing===null?'Créer un rôle':'Modifier un rôle'}</h2><form onSubmit={saveRole}><label className="auth-field">Nom du rôle<input value={roleName} onChange={e=>setRoleName(e.target.value)} maxLength={80} required/></label><div className="workspace-permissions">{Object.entries(catalog).map(([code,label])=><label className="workspace-check" key={code}><input type="checkbox" checked={permissions.includes(code)} onChange={()=>setPermissions(p=>toggle(p,code))}/>{label}</label>)}</div><button className="auth-primary" disabled={pending}>Enregistrer le rôle</button>{editing!==null&&<button type="button" className="workspace-button" onClick={resetRole}>Annuler</button>}</form></section><section className="workspace-card"><h2>Rôles disponibles</h2><FilteredList items={roles} searchText={r=>r.name} label="un rôle" renderItem={r=><article className="workspace-item" key={r.id}><h3>{r.name}</h3><p className="workspace-muted">{r.permissions.length} permissions</p><button className="workspace-button mt-2" onClick={()=>{setEditing(r.id);setRoleName(r.name);setPermissions(r.permissions);}} disabled={pending}>Modifier</button></article>}/></section></div>}
   {org?.is_owner&&tab==='staff'&&<section className="workspace-card"><h2>Personnel</h2><p className="workspace-muted">Le directeur peut gérer son activité sans recruter de collaborateurs.</p><button className="workspace-button mt-3" onClick={()=>switchTab('invitations')}>Inviter un employé</button><FilteredList items={members} searchText={m=>m.name+' '+m.email} label="un collaborateur" renderItem={m=><article className="workspace-item" key={m.id}><h3>{m.name}</h3><p className="workspace-muted">{m.email}</p><span className="workspace-pill">{m.is_owner?'Administrateur':m.active?'Actif':'Suspendu'}</span>{!m.is_owner&&<><RoleChecks roles={roles} value={memberRoles[m.id]??m.role_ids} onChange={v=>setMemberRoles(old=>({...old,[m.id]:v}))}/><div className="workspace-inline"><button className="workspace-button" disabled={pending} onClick={()=>saveMember(m,m.active)}>Enregistrer les rôles</button><button className="workspace-button" disabled={pending} onClick={()=>saveMember(m,!m.active)}>{m.active?'Suspendre':'Réactiver'}</button></div></>}</article>}/></section>}
   {org?.is_owner&&tab==='invitations'&&<section className="workspace-card"><h2>Inviter un collaborateur</h2><form onSubmit={invite}><label className="auth-field">E-mail du collaborateur<input type="email" value={email} onChange={e=>setEmail(e.target.value)} required/></label><RoleChecks roles={roles} value={inviteRoles} onChange={setInviteRoles}/><button className="auth-primary" disabled={pending||inviteRoles.length===0}>Créer l’invitation</button></form>{issued&&<div className="recovery-box"><p>Lien privé, valable 24 heures et utilisable une seule fois avec l’e-mail invité.</p><input aria-label="Lien d’invitation à transmettre" className="workspace-token" value={invitationLink(issued)} readOnly onFocus={e=>e.target.select()}/><button type="button" className="workspace-button mt-2" onClick={()=>void copyInvitation()}>Copier le lien</button><details className="mt-2"><summary>Afficher le code manuel</summary><input aria-label="Code d’invitation à transmettre" className="workspace-token" value={issued} readOnly onFocus={e=>e.target.select()}/></details></div>}<h2>Invitations récentes</h2><FilteredList items={invitations} searchText={i=>i.email} label="une invitation" renderItem={i=><article className="workspace-item" key={i.id}><h3>{i.email}</h3><p className="workspace-muted">{i.used?'Acceptée':i.revoked?'Révoquée':Date.parse(i.expires_at)<=Date.now()?'Expirée':'En attente'} · {new Date(i.expires_at).toLocaleString('fr-FR')}</p>{!i.used&&!i.revoked&&<button className="workspace-button mt-2" disabled={pending} onClick={()=>revoke(i)}>Révoquer</button>}</article>}/></section>}
   {org?.is_owner&&tab==='audit'&&<section className="workspace-card audit-panel"><div className="audit-panel-head"><span className="audit-symbol"><History size={24}/></span><div><h2>Historique des opérations</h2><p className="workspace-muted">Consultez les dernières actions enregistrées dans cette organisation.</p></div><span className="workspace-pill">{audits.length} opération(s) chargée(s)</span></div><FilteredList items={audits} searchText={a=>auditTitle(a.action)+' '+a.action+' '+a.actor_id+' '+(a.actor_id===user.id?user.name:'')+' '+auditDate(a.created_at)} label="une opération" renderItem={a=><article className="workspace-item audit-entry" key={a.id}><span className="audit-symbol"><History size={19}/></span><div className="audit-entry-body"><h3>{auditTitle(a.action)}</h3><p className="workspace-muted"><UserRound size={14}/><span>{a.actor_id===user.id?user.name+' (vous)':'Utilisateur #'+a.actor_id}</span></p>{!Object.hasOwn(auditLabels,a.action)&&<small className="audit-reference">Référence : {a.action}</small>}</div><time dateTime={a.created_at}><CalendarDays size={15}/>{auditDate(a.created_at)}</time></article>}/></section>}
   {(tab==='join'||(!org&&tab==='home'&&user.account_type!=='superadmin'))&&<section className="workspace-card join-card"><h2>Rejoindre une organisation</h2><p className="workspace-muted">Ouvrez le lien privé reçu du directeur ou collez-le ci-dessous. Votre compte doit utiliser l’e-mail invité.</p><form onSubmit={accept}><label className="auth-field">Lien ou code d’invitation<input value={token} onChange={e=>setToken(e.target.value)} placeholder="Collez le lien ou le code" required maxLength={2048} autoComplete="off"/></label><button className="auth-primary" disabled={pending||!token.trim()}>{pending?'Vérification…':'Accepter l’invitation'}</button></form></section>}
   {tab==='profile'&&!admin&&<div className="professional-profile">
 <AgencyIdentity key={org?.id??user.id} org={org} user={user}/>
 <div className="professional-profile-grid">
 <section className="workspace-card professional-profile-card"><div className="professional-profile-heading"><span className="audit-symbol"><UserRound size={22}/></span><h2>Informations du compte</h2></div><dl><div><dt>Nom du compte</dt><dd>{user.name}</dd></div><div><dt>Type de compte</dt><dd>{accountLabels[user.account_type]}</dd></div><div><dt>Identifiant</dt><dd>#{user.id}</dd></div></dl></section>
 <section className="workspace-card professional-profile-card"><div className="professional-profile-heading"><span className="audit-symbol"><ShieldCheck size={22}/></span><h2>Sécurité du compte</h2></div><div className="professional-mfa" data-enabled={user.mfa_enabled}><ShieldCheck size={20}/><div><strong>Double authentification : {user.mfa_enabled?'Activée':'Non activée'}</strong><p>{user.mfa_enabled?'Une vérification supplémentaire protège votre connexion.':'La double authentification n’est pas activée sur ce compte.'}</p></div></div><ChangePassword/><button type="button" className="workspace-button professional-profile-link" onClick={()=>switchTab('sync')}><RefreshCw size={18}/>Vérifier ma connexion<ChevronRight size={16}/></button></section>
 {org&&<section className="workspace-card professional-profile-card"><div className="professional-profile-heading"><span className="audit-symbol"><Building2 size={22}/></span><h2>Organisation active</h2></div><dl><div><dt>Nom</dt><dd>{org.name}</dd></div><div><dt>Type</dt><dd>{org.kind==='agency'?'Agence immobilière':'Propriétaire indépendant'}</dd></div><div><dt>Votre accès</dt><dd>{org.is_owner?'Administrateur':'Collaborateur'}</dd></div></dl></section>}
 <section className="workspace-card professional-profile-card"><div className="professional-profile-heading"><span className="audit-symbol"><LayoutDashboard size={22}/></span><h2>Accès rapides</h2></div><div className="professional-profile-shortcuts">{([{tab:'home',label:'Retour au tableau de bord'},{tab:'dossier',label:'Consulter mon dossier administratif'},{tab:'my-plan',label:'Consulter mon abonnement'},{tab:'audit',label:'Consulter le journal d’audit'}] as {tab:Tab;label:string}[]).filter(x=>nav.includes(x.tab)).map(x=>{const Icon=icons[x.tab];return <button type="button" className="workspace-button professional-profile-link" key={x.tab} onClick={()=>switchTab(x.tab)}><Icon size={18}/>{x.label}<ChevronRight size={16}/></button>;})}<a className="workspace-button professional-profile-link" href="/annonces"><ShoppingBag size={18}/>Voir les annonces publiques<ChevronRight size={16}/></a></div></section>
 </div></div>}
   {admin&&tab!=='sync'&&tab!=='moderation'&&<PlatformPanel tab={tab as AdminTab} onPasswordChanged={()=>location.reload()} onProfileUpdated={()=>location.reload()}/>}
   {org?.is_owner&&!admin&&tab==='dossier'&&<DossierPanel key={org.id} orgId={org.id}/>}
   {org?.is_owner&&!admin&&tab==='my-plan'&&<MyPlanPanel key={org.id} orgId={org.id} onRefreshAccess={()=>setRevision(n=>n+1)}/>}
   {org&&!admin&&(tab==='properties'||tab==='branches')&&<PropertyPanel key={org.id+'-'+tab} org={org} tab={tab} initialCreate={intent==='new'}/>}
   {org&&!admin&&(tab==='landlords'||tab==='tenants'||tab==='mandates'||tab==='buyers'||tab==='sellers')&&<ClientPanel key={org.id+'-'+tab} org={org} tab={tab} initialCreate={intent==='new'} onCreateLease={nav.includes('leases')&&org.permissions.includes('lease.create')?openTenantLease:undefined}/>}
   {org&&!admin&&tab==='leases'&&<LeasePanel key={org.id} org={org} initialCreate={intent==='new'} initialTenant={leaseTenant}/>}
   {org&&!admin&&tab==='rents'&&<RentPanel key={org.id} org={org} initialFilter={intent==='collect'?'remaining':intent==='late'?'late':undefined}/>}
   {org&&!admin&&tab==='cash'&&<CashPanel key={org.id} org={org}/>}
   {org&&!admin&&tab==='payouts'&&<PayoutPanel key={org.id} org={org}/>}
   {org&&!admin&&tab==='land'&&<LandPanel key={org.id} org={org}/>}
   {org&&!admin&&tab==='sales'&&<SalePanel key={org.id} org={org}/>}
   {org&&!admin&&tab==='reports'&&<ReportsPanel key={org.id} org={org}/>}
   {org&&!admin&&tab==='listings'&&<ListingPanel key={org.id} org={org} onDossier={org.is_owner?()=>switchTab('dossier'):undefined}/>}
   {admin&&tab==='moderation'&&<ListingPanel admin/>}
   {org&&!admin&&(tab==='tasks'||tab==='prospects'||tab==='visits'||tab==='maintenance')&&<OperationsPanel key={org.id+'-'+tab} org={org} kind={tab==='tasks'?'task':tab==='prospects'?'prospect':tab==='visits'?'visit':'maintenance'}/>}
   {tab==='sync'&&<section className="workspace-card"><h2>Connexion au serveur</h2><p className="workspace-muted">Dernier contact enregistré sur cet appareil : {lastContact?new Date(lastContact).toLocaleString('fr-FR'):'Non enregistré'}</p><p className="workspace-muted">Les données privées nécessitent une connexion au serveur. Les opérations financières ne sont pas renvoyées automatiquement après une interruption.</p><button type="button" className="workspace-button mt-3" disabled={syncBusy} onClick={()=>void verifyConnection()}>{syncBusy?'Vérification…':'Vérifier la connexion'}</button>{syncStatus&&<p role="status" className="workspace-muted mt-3">{syncStatus}</p>}</section>}
  </Suspense></AppErrorBoundary>}
 </main>{confirmation&&<Modal title={confirmation.title} onClose={()=>setConfirmation(null)}><p>{confirmation.description}</p><div className="dialog-actions"><button type="button" className="workspace-button" onClick={()=>setConfirmation(null)}>Annuler</button><button type="button" className="danger-button" onClick={()=>{const action=confirmation.action;setConfirmation(null);action();}}>Confirmer</button></div></Modal>}</div>;
}
