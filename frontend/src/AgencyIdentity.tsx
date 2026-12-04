import {useEffect,useRef,useState,type FormEvent} from 'react';
import {Building2,ImagePlus,Pencil,KeyRound,Eye,EyeOff,ShieldCheck,Save} from 'lucide-react';
import {getOrg,mutateOrg,type Organization} from './organizations';
import {post,type User} from './auth';
import {Modal} from './DeviceControls';

type Brand={slogan:string;logo:boolean;banner:boolean;version:string};
const empty:Brand={slogan:'',logo:false,banner:false,version:''};
const imageUrl=(id:string,kind:string,version:string)=>'/api/v1/organizations/'+id+'/branding/'+kind+'/?v='+encodeURIComponent(version);
export function OrganizationAvatar({org,name}:{org?:Organization;name:string}){
 const [brand,setBrand]=useState<Brand|null>(null),[failed,setFailed]=useState(false);
 useEffect(()=>{
  const abort=new AbortController();
  setBrand(null);setFailed(false);
  if(!org)return;
  let updated=false;
  const receive=(event:Event)=>{const detail=(event as CustomEvent<{orgId:string;brand:Brand}>).detail;if(detail?.orgId===org.id){updated=true;setBrand(detail.brand);setFailed(false);}};
  window.addEventListener('immo:branding-updated',receive);
  Promise.resolve(getOrg<Brand>(org.id+'/branding/',abort.signal)).then(value=>{if(!abort.signal.aborted&&!updated&&value&&typeof value.logo==='boolean')setBrand(value);}).catch(()=>{});
  return()=>{abort.abort();window.removeEventListener('immo:branding-updated',receive);};
 },[org?.id]);
 return <span className="profile-avatar">{org&&brand?.logo&&!failed?<img src={imageUrl(org.id,'logo',brand.version)} alt="Logo de l’organisation" onError={()=>setFailed(true)}/>:name.slice(0,2).toUpperCase()}</span>;
}
export function AgencyIdentity({org,user}:{org?:Organization;user:User}){
 const [brand,setBrand]=useState<Brand>(empty),[edit,setEdit]=useState(false),[slogan,setSlogan]=useState(''),[logo,setLogo]=useState<File|null>(null),[banner,setBanner]=useState<File|null>(null),[removeLogo,setRemoveLogo]=useState(false),[removeBanner,setRemoveBanner]=useState(false);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const lock=useRef(false);
 useEffect(()=>{const abort=new AbortController();setBrand(empty);setError('');if(org)Promise.resolve(getOrg<Brand>(org.id+'/branding/',abort.signal)).then(value=>{if(!abort.signal.aborted&&value&&typeof value.slogan==='string')setBrand(value);}).catch(e=>{if(!abort.signal.aborted)setError(e.message);});return()=>abort.abort();},[org?.id]);
 function start(){setSlogan(brand.slogan);setLogo(null);setBanner(null);setRemoveLogo(false);setRemoveBanner(false);setError('');setMessage('');setEdit(true);}
 async function save(e:FormEvent){e.preventDefault();if(!org?.is_owner||lock.current)return;lock.current=true;setBusy(true);setError('');
 try{const data=new FormData();data.append('slogan',slogan);for(const [kind,file,remove] of [['logo',logo,removeLogo],['banner',banner,removeBanner]] as const){if(file){if(file.size>2*1024*1024)throw new Error('Chaque image doit faire au maximum 2 Mio.');data.append(kind,file);}else if(remove)data.append('remove_'+kind,'true');}
 const saved=await mutateOrg<Brand>(org.id+'/branding/',data);setBrand(saved);window.dispatchEvent(new CustomEvent('immo:branding-updated',{detail:{orgId:org.id,brand:saved}}));setEdit(false);setMessage('Identité visuelle enregistrée.');
 }catch(e){setError(e instanceof Error?e.message:'Enregistrement impossible.');}finally{lock.current=false;setBusy(false);}}
 const name=org?.name??user.name;
 return <><section className="agency-identity">
 {org&&brand.banner&&<img className="agency-cover" src={imageUrl(org.id,'banner',brand.version)} alt="Bannière de l’agence"/>}
 <div className="agency-identity-content"><div className="agency-logo">{org&&brand.logo?<img src={imageUrl(org.id,'logo',brand.version)} alt="Logo de l’agence"/>:<Building2 size={34}/>}</div><div className="agency-identity-text"><small>{org?'MON ORGANISATION':'MON COMPTE'}</small><h2>{name}</h2><p>{brand.slogan||(org?'Votre immobilier, votre sérénité.':'Votre espace professionnel')}</p></div>{org?.is_owner&&<button type="button" className="workspace-button agency-edit" onClick={start}><Pencil size={17}/>Personnaliser</button>}</div>
 </section>{message&&<p role="status" className="auth-success">{message}</p>}{error&&!edit&&<p role="alert" className="auth-error">{error}</p>}
 {edit&&<Modal title="Personnaliser l’identité de l’agence" onClose={()=>{if(!busy)setEdit(false);}}><form className="agency-brand-form" onSubmit={save}><label className="auth-field">Slogan<input value={slogan} maxLength={120} placeholder="Votre immobilier, votre sérénité." onChange={e=>setSlogan(e.target.value)}/></label><label className="auth-field"><span><ImagePlus size={17}/> Logo (JPEG ou PNG, 2 Mio)</span><input type="file" accept="image/jpeg,image/png" onChange={e=>{setLogo(e.target.files?.[0]??null);setRemoveLogo(false);}}/></label>{brand.logo&&<label className="agency-remove"><input type="checkbox" checked={removeLogo} onChange={e=>{setRemoveLogo(e.target.checked);setLogo(null);}}/>Retirer le logo actuel</label>}<label className="auth-field"><span><ImagePlus size={17}/> Bannière (JPEG ou PNG, 2 Mio)</span><input type="file" accept="image/jpeg,image/png" onChange={e=>{setBanner(e.target.files?.[0]??null);setRemoveBanner(false);}}/></label>{brand.banner&&<label className="agency-remove"><input type="checkbox" checked={removeBanner} onChange={e=>{setRemoveBanner(e.target.checked);setBanner(null);}}/>Retirer la bannière actuelle</label>}<p className="workspace-muted">Une image horizontale est recommandée pour la bannière. Les images restent privées dans votre organisation.</p>{error&&<p role="alert" className="auth-error">{error}</p>}<button className="auth-primary" disabled={busy}><Save size={17}/>{busy?'Enregistrement…':'Enregistrer'}</button></form></Modal>}</>;
}

export function ChangePassword(){
 const [open,setOpen]=useState(false),[current,setCurrent]=useState(''),[password,setPassword]=useState(''),[confirmation,setConfirmation]=useState(''),[visible,setVisible]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[message,setMessage]=useState('');
 const lock=useRef(false);
 function clear(){setCurrent('');setPassword('');setConfirmation('');setVisible(false);setError('');}
 async function save(e:FormEvent){e.preventDefault();if(lock.current)return;setError('');if(password!==confirmation){setError('Les nouveaux mots de passe doivent correspondre.');return;}lock.current=true;setBusy(true);try{const result=await post<{detail:string}>('password/change/',{current_password:current,new_password:password,confirmation});clear();setOpen(false);setMessage(result.detail);}catch(e){setError(e instanceof Error?e.message:'Modification impossible.');}finally{lock.current=false;setBusy(false);}}
 return <><button type="button" className="workspace-button professional-profile-link" onClick={()=>{clear();setMessage('');setOpen(true);}}><KeyRound size={18}/>Changer mon mot de passe</button>{message&&<p role="status" className="auth-success">{message}</p>}{open&&<Modal title="Changer le mot de passe" onClose={()=>{if(!busy){clear();setOpen(false);}}}><form className="agency-brand-form" onSubmit={save}><p className="workspace-muted"><ShieldCheck size={16}/> Les autres sessions seront invalidées après modification.</p><label className="auth-field">Mot de passe actuel<input type={visible?'text':'password'} autoComplete="current-password" required maxLength={128} value={current} onChange={e=>setCurrent(e.target.value)}/></label><label className="auth-field">Nouveau mot de passe<input type={visible?'text':'password'} autoComplete="new-password" required maxLength={128} value={password} onChange={e=>setPassword(e.target.value)}/></label><label className="auth-field">Confirmer le nouveau mot de passe<input type={visible?'text':'password'} autoComplete="new-password" required maxLength={128} value={confirmation} onChange={e=>setConfirmation(e.target.value)}/></label><button type="button" className="workspace-button" aria-pressed={visible} onClick={()=>setVisible(v=>!v)}>{visible?<EyeOff size={17}/>:<Eye size={17}/>} {visible?'Masquer':'Afficher'} les mots de passe</button>{error&&<p role="alert" className="auth-error">{error}</p>}<button className="auth-primary" disabled={busy}>{busy?'Modification…':'Modifier le mot de passe'}</button></form></Modal>}</>;
}
