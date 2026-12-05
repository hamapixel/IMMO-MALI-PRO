import { Activity, useEffect, useRef, useState, type FormEvent } from 'react';
import DocumentPreview from './DocumentPreview';
import Workspace,{type WorkspaceNavigation} from './Workspace';
import {currentInvitation} from './invitationLinks';
import {AppLoading,AppUnavailable} from './AppStatus';
import {SESSION_CHECK_EVENT} from './sessionEvents';
import {DeviceControls} from './DeviceControls';
import {recordServerContact} from './device';
import { ArrowLeft, Building2, Eye, EyeOff, LockKeyhole, ShieldCheck, House, Tag, ChevronRight } from 'lucide-react';
import { session, post, type AuthState, type AccountType } from './auth';

type Page='login'|'signup'|'forgot'|'reset';
function signupType():AccountType|null{const value=new URLSearchParams(location.search).get('inscription');return value==='agency'||value==='owner'||value==='client'?value:null;}
const roles:Record<string,string>={agency:'Agence immobilière',owner:'Propriétaire indépendant',client:'Espace client',superadmin:'Superadministration'};
function resetParams(){return new URLSearchParams(location.hash.startsWith('#reset?')?location.hash.slice(7):'');}
export default function AuthPage(){
 const [page,setPage]=useState<Page>(location.hash.startsWith('#reset?')?'reset':signupType()?'signup':'login');
 const [state,setState]=useState<AuthState>({state:'anonymous'});
 const [loading,setLoading]=useState(true);
 const [unavailable,setUnavailable]=useState(false);
 const stateRef=useRef<AuthState>({state:'anonymous'});
 const blockedRef=useRef(true);
 const verifiedAt=useRef(0);
 const navigationRef=useRef<WorkspaceNavigation|undefined>(undefined);
 const busyRef=useRef(false);
 const probeRef=useRef<(blocking?:boolean)=>void>(()=>{});
 const cancelRef=useRef<()=>void>(()=>{});
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [message,setMessage]=useState('');
 const [identity,setIdentity]=useState('');
 const [password,setPassword]=useState('');
 const [visible,setVisible]=useState(false);
 const [type,setType]=useState<AccountType>(()=>signupType()??'client');
 const [name,setName]=useState('');
 const [phone,setPhone]=useState('');
 const [email,setEmail]=useState('');
 const [code,setCode]=useState('');
 const [recovery,setRecovery]=useState(false);
 const [codes,setCodes]=useState<string[]>([]);
 useEffect(()=>{
   let alive=true, pending:AbortController|null=null, deadline:ReturnType<typeof setTimeout>|undefined;
   const cancel=()=>{if(deadline!==undefined)clearTimeout(deadline);deadline=undefined;pending?.abort();pending=null;};
   const failed=()=>{blockedRef.current=true;setUnavailable(true);setLoading(false);};
   const verify=(blocking=false)=>{
     if(!alive||busyRef.current||pending)return;
     const controller=new AbortController();pending=controller;
     if(blocking){blockedRef.current=true;setLoading(true);setUnavailable(false);}
     deadline=setTimeout(()=>{if(!alive||pending!==controller)return;cancel();failed();},12000);
     session(controller.signal).then(s=>{
       if(!alive||controller.signal.aborted||pending!==controller)return;
       cancel();
       const previous=stateRef.current;
       if(previous.state==='authenticated'&&(s.state!=='authenticated'||s.user.id!==previous.user.id)){
         navigationRef.current=undefined;
         setCodes([]);setPassword('');setCode('');setRecovery(false);
         setPage('login');setError('');
         setMessage(s.state==='authenticated'?'Le compte actif a changé.':'Votre session a expiré. Reconnectez-vous pour continuer.');
       }
       stateRef.current=s;blockedRef.current=false;verifiedAt.current=Date.now();
       // A successful background probe of the same account should not reset the UI.
       if(previous.state!=='authenticated'||s.state!=='authenticated'||previous.user.id!==s.user.id||previous.user.name!==s.user.name||previous.user.account_type!==s.user.account_type||previous.user.mfa_enabled!==s.user.mfa_enabled)setState(s);
       setUnavailable(false);setLoading(false);void recordServerContact();
     }).catch(()=>{if(!alive||controller.signal.aborted||pending!==controller)return;cancel();failed();});
   };
   const recheck=()=>{if(stateRef.current.state==='authenticated'||blockedRef.current)verify();};
   // focus, visibilitychange and pageshow may arrive together on mobile.
   // Only routine foreground checks are coalesced; explicit API denials and
   // network recovery still verify immediately.
   const foreground=()=>{if(blockedRef.current||Date.now()-verifiedAt.current>=30000)recheck();};
   const visible=()=>{if(document.visibilityState==='visible')foreground();};
   const pageShown=(event:PageTransitionEvent)=>{if(event.persisted)recheck();else foreground();};
   const networkLost=()=>{if(stateRef.current.state==='authenticated'||blockedRef.current){cancel();verify();}};
   const networkBack=()=>{if(blockedRef.current){cancel();verify();}else recheck();};
   probeRef.current=verify;cancelRef.current=cancel;
   verify(true);
   window.addEventListener('focus',foreground);
   window.addEventListener('pageshow',pageShown);
   window.addEventListener('online',networkBack);
   window.addEventListener('offline',networkLost);
   window.addEventListener(SESSION_CHECK_EVENT,recheck);
   document.addEventListener('visibilitychange',visible);
   const interval=setInterval(()=>{if(document.visibilityState!=='hidden')recheck();},60000);
   return()=>{alive=false;cancel();clearInterval(interval);window.removeEventListener('focus',foreground);window.removeEventListener('pageshow',pageShown);window.removeEventListener('online',networkBack);window.removeEventListener('offline',networkLost);window.removeEventListener(SESSION_CHECK_EVENT,recheck);document.removeEventListener('visibilitychange',visible);};
 },[]);
 function navigate(next:Page){setPage(next);setError('');setMessage('');setPassword('');setVisible(false);setCode('');setRecovery(false);}
 function accept(s:AuthState){cancelRef.current();navigationRef.current=undefined;stateRef.current=s;blockedRef.current=false;verifiedAt.current=Date.now();setUnavailable(false);setLoading(false);setState(s);setPassword('');setCode('');setRecovery(false);if(s.state==='authenticated')setCodes(s.recovery_codes??[]);}
 async function run(action:()=>Promise<void>){if(busyRef.current)return;busyRef.current=true;cancelRef.current();setBusy(true);setError('');setMessage('');try{await action();}catch(e){setError(e instanceof Error?e.message:'Opération impossible.');}finally{busyRef.current=false;setBusy(false);}}
 function submit(e:FormEvent){e.preventDefault();void run(async()=>{
   if(state.state==='enroll'||state.state==='mfa'){accept(await post<AuthState>('mfa/verify/',{code,recovery}));return;}
   if(page==='login'){accept(await post<AuthState>('login/',{identity,password}));return;}
   if(page==='signup'){
     await post('register/',{name,phone,email,account_type:type,password});
     setIdentity(phone);navigate('login');setMessage('Compte créé. Connectez-vous pour continuer.');return;
   }
   if(page==='forgot'){const result=await post<{detail:string}>('password/reset/',{email});setMessage(result.detail);return;}
   const params=resetParams();
   const result=await post<{detail:string}>('password/confirm/',{uid:params.get('uid'),token:params.get('token'),password});
   history.replaceState(null,'',location.pathname+location.search);accept({state:'anonymous'});navigate('login');setMessage(result.detail);
 });}
 function signOut(){void run(async()=>{accept(await post<AuthState>('logout/',{}));setCodes([]);navigate('login');});}
 const passwordField=<label className="auth-field">Mot de passe<div className="password-wrap"><input type={visible?'text':'password'} required value={password} onChange={e=>setPassword(e.target.value)} autoComplete={page==='login'?'current-password':'new-password'} minLength={page==='login'?1:12} maxLength={128}/><button type="button" className="eye" aria-label={visible?'Masquer le mot de passe':'Afficher le mot de passe'} onClick={()=>setVisible(v=>!v)}>{visible?<EyeOff size={19}/>:<Eye size={19}/>}</button></div></label>;
 if(loading)return <AppLoading full label="Vérification de votre session…"/>;
 const recoveryScreen=<AppUnavailable title="Serveur momentanément inaccessible" description={state.state==='authenticated'?'Votre espace est temporairement verrouillé. Réessayez pour reprendre votre saisie si votre session est toujours valide. Aucune opération n’est renvoyée automatiquement.':'Votre session n’a pas été déclarée expirée. Vérifiez la connexion ou le serveur, puis réessayez. Aucune opération n’est renvoyée automatiquement.'} onRetry={()=>probeRef.current()}/>;
 const challenge=state.state==='mfa'||state.state==='enroll';
 if(!loading&&state.state==='authenticated'&&page!=='reset'&&codes.length===0){
   // Activity hides the private view and suspends effects (including native
   // dialogs) without destroying in-memory form state on a transient failure.
   // Confirmed logout/expiry/account change still destroys the workspace.
   return <><Activity key={state.user.id+'-'+state.user.account_type} mode={unavailable?'hidden':'visible'}><DocumentPreview><Workspace initialNavigation={navigationRef.current} onNavigationChange={v=>{navigationRef.current=v;}} user={state.user} onLogout={signOut} busy={busy} error={error} onReauthenticate={()=>{setCodes([]);accept({state:'anonymous'});navigate('login');setMessage('Invitation acceptée. Reconnectez-vous pour activer votre accès professionnel.');}}/></DocumentPreview></Activity>{unavailable&&recoveryScreen}</>;
 }
 if(unavailable)return recoveryScreen;
 return <main className="auth-shell"><div className="auth-device"><DeviceControls/></div>
   <section className="auth-panel">
    <aside className="auth-visual"><img src="/logo.svg" width="72" height="72" alt=""/><p className="auth-kicker">UNE SOLUTION BTDIGIT</p><h1>L’immobilier,<br/>autrement.</h1><p>Votre patrimoine, vos loyers et vos clients. Un espace de travail conçu pour le Mali.</p><Building2 className="auth-building" size={96} strokeWidth={1}/></aside>
    <div className="auth-content">
     <div className="auth-brand"><img src="/logo.svg" width="46" height="46" alt=""/><div><strong>IMMO MALI</strong><small>Une solution BTDIGIT</small></div></div>
     {error&&<p className="auth-error" role="alert">{error}</p>}
     {message&&<p className="auth-success" role="status">{message}</p>}
     {state.state==='authenticated'&&page!=='reset'?<>
       <div className="auth-icon"><ShieldCheck/></div><h2>Bienvenue, {state.user.name}</h2><p className="auth-sub">{roles[state.user.account_type]}</p>
       {codes.length>0&&<section className="recovery-box"><h3>Conservez vos codes de récupération</h3><p>Ils ne seront affichés qu’une fois. Chaque code est utilisable une seule fois.</p><div className="recovery-grid">{codes.map(c=><code key={c}>{c}</code>)}</div><button type="button" className="auth-primary" onClick={()=>setCodes([])}>J’ai conservé mes codes</button></section>}
       <p className="auth-sub">Votre compte est sécurisé. Conservez vos codes de récupération pour accéder à votre espace.</p>
       <button className="auth-primary" disabled={busy} onClick={signOut}>Se déconnecter</button>
     </>:<form onSubmit={submit}>
       {challenge?<><div className="auth-icon"><ShieldCheck/></div><h2>{state.state==='enroll'?'Sécurisez votre compte':'Vérification de sécurité'}</h2><p className="auth-sub">{state.state==='enroll'?'Scannez le QR code avec votre application d’authentification, puis saisissez le code.':'Saisissez le code de votre application d’authentification.'}</p>
       {state.state==='enroll'&&<div className="qr-box"><img src={state.qr} width="170" height="170" alt="QR code de configuration TOTP"/><small>Clé manuelle</small><code>{state.secret}</code></div>}
       <label className="auth-field">{recovery?'Code de récupération':'Code à 6 chiffres'}<input autoComplete="one-time-code" inputMode={recovery?'text':'numeric'} value={code} onChange={e=>setCode(recovery?e.target.value.toUpperCase():e.target.value.replace(/[^0-9]/g,'').slice(0,6))} required maxLength={recovery?16:6} minLength={recovery?16:6}/></label>
       <button className="auth-primary" disabled={busy}>Vérifier et continuer</button>{state.state==='mfa'&&<button type="button" className="auth-link" onClick={()=>{setRecovery(r=>!r);setCode('');}}>{recovery?'Utiliser le code à 6 chiffres':'Utiliser un code de récupération'}</button>}<button type="button" className="auth-link" onClick={signOut} disabled={busy}>Annuler et revenir</button>
       </>:page==='login'?<><h2>Bienvenue</h2><p className="auth-sub">{currentInvitation()?'Vous avez reçu une invitation. Connectez-vous avec l’e-mail invité ou créez votre compte pour rejoindre l’entreprise.':'Connectez-vous à votre espace immobilier.'}</p><label className="auth-field">Téléphone ou e-mail<input value={identity} onChange={e=>setIdentity(e.target.value)} autoComplete="username" placeholder="+223 ou e-mail" required maxLength={254}/></label>{passwordField}<div className="auth-links"><button type="button" className="auth-link" onClick={()=>navigate('forgot')}>Mot de passe oublié ?</button></div><button className="auth-primary" disabled={busy}>{busy?'Connexion…':'Se connecter'}</button><p className="auth-footer">Pas encore de compte ? <button type="button" className="auth-link" onClick={()=>navigate('signup')}>S’inscrire</button></p></>
       :page==='signup'?<><h2>Créer un compte</h2><p className="auth-sub">{currentInvitation()?'Pour rejoindre une entreprise, choisissez Client et renseignez l’e-mail invité.':'Choisissez votre profil.'}</p><label className="auth-field">Type de compte<select value={type} onChange={e=>setType(e.target.value as AccountType)}><option value="client">Client</option><option value="agency">Agence immobilière</option><option value="owner">Propriétaire indépendant</option></select></label><label className="auth-field">{type==='agency'?'Nom de l’agence':'Nom et prénom'}<input autoComplete={type==='agency'?'organization':'name'} value={name} onChange={e=>setName(e.target.value)} required maxLength={150}/></label><label className="auth-field">Téléphone<input type="tel" autoComplete="tel" value={phone} onChange={e=>setPhone(e.target.value)} placeholder="+223 XX XX XX XX" required maxLength={40}/></label><label className="auth-field">E-mail {type==='client'&&!currentInvitation()?'(facultatif)':''}<input type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} required={type!=='client'||!!currentInvitation()} maxLength={254}/></label>{passwordField}<small className="auth-sub">12 caractères minimum. Les professionnels activeront la double authentification.</small><button className="auth-primary" disabled={busy}>Créer mon compte</button><p className="auth-footer">Déjà inscrit ? <button type="button" className="auth-link" onClick={()=>navigate('login')}>Se connecter</button></p></>
       :page==='forgot'?<><h2>Mot de passe oublié</h2><p className="auth-sub">Saisissez l’adresse e-mail associée à votre compte.</p><label className="auth-field">Adresse e-mail<input type="email" autoComplete="email" required value={email} onChange={e=>setEmail(e.target.value)}/></label><button className="auth-primary" disabled={busy}>Envoyer un lien</button><button type="button" className="auth-link back" onClick={()=>navigate('login')}><ArrowLeft size={16}/> Retour</button></>
       :<><h2>Nouveau mot de passe</h2>{passwordField}<button className="auth-primary" disabled={busy}>Modifier le mot de passe</button></>}
     </form>}
     <nav className="auth-public-links" aria-label="Découvrir nos services">
      <a href="/accueil"><House size={17}/><span>Découvrir IMMO MALI</span><ChevronRight size={15}/></a>
      <a href="/annonces"><Building2 size={17}/><span>Consulter les annonces immobilières</span><ChevronRight size={15}/></a>
      <a href="/tarifs"><Tag size={17}/><span>Voir les tarifs</span><ChevronRight size={15}/></a>
     </nav><div className="auth-security"><LockKeyhole size={14}/> Connexion sécurisée · BTDIGIT</div>
    </div>
   </section>
 </main>;
}
