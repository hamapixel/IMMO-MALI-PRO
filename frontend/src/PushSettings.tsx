import {useEffect,useRef,useState} from 'react';
import {BellRing,BellOff} from 'lucide-react';
import {apiFetch} from './sessionEvents';
type Status={enabled:boolean;public_key:string|null;registered:boolean};
const path='/api/v1/notifications/push/device/';
async function parse<T>(r:Response):Promise<T>{if(!r.ok)throw new Error('Service de notifications indisponible.');return await r.json() as T;}
async function mutate(method:'POST'|'DELETE',payload:object){
 const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));
 return parse<{registered:boolean}>(await apiFetch(path,{method,credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-CSRFToken':csrf.csrfToken},body:JSON.stringify(payload)}));
}
function supported(){return window.isSecureContext&&'serviceWorker' in navigator&&'PushManager' in window&&'Notification' in window;}
function publicKey(value:string){return Uint8Array.from(atob(value.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-value.length%4)%4)),c=>c.charCodeAt(0));}
async function ready(){
 let timer:number|undefined;
 try{return await Promise.race([navigator.serviceWorker.ready,new Promise<never>((_,reject)=>{timer=window.setTimeout(()=>reject(new Error('Service worker non disponible. Actualisez la page.')),10000);})]);}
 finally{if(timer!==undefined)window.clearTimeout(timer);}
}
export default function PushSettings(){
 const [status,setStatus]=useState<Status|null>(null),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const lock=useRef(false);
 useEffect(()=>{const c=new AbortController();apiFetch(path,{credentials:'same-origin',cache:'no-store',signal:c.signal}).then(r=>parse<Status>(r)).then(x=>{if(!c.signal.aborted)setStatus(x);}).catch(()=>{if(!c.signal.aborted)setError('Impossible de vérifier les notifications externes.');});return()=>c.abort();},[]);
 async function toggle(){
  if(lock.current||!status)return;lock.current=true;setBusy(true);setError('');
  try{
   if(status.registered){
    await mutate('DELETE',{});
    setStatus(s=>s?{...s,registered:false}:s);
    if(supported()){const reg=await navigator.serviceWorker.getRegistration();const sub=await reg?.pushManager.getSubscription();await sub?.unsubscribe();}
    return;
   }
   if(!supported()||!status.enabled||!status.public_key)throw new Error('Web Push non disponible sur cet appareil.');
   // Permission request occurs only after an explicit click.
   const permission=Notification.permission==='granted'?'granted':await Notification.requestPermission();
   if(permission!=='granted')throw new Error('Autorisation refusée. Vérifiez les réglages de votre navigateur.');
   const registration=await ready();
   const key=publicKey(status.public_key);
   let subscription=await registration.pushManager.getSubscription();
   if(subscription){const previous=subscription.options.applicationServerKey;const old=previous?new Uint8Array(previous):null;if(!old||old.length!==key.length||old.some((v,i)=>v!==key[i])){await subscription.unsubscribe();subscription=null;}}
   subscription??=await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
   await mutate('POST',subscription.toJSON());
   setStatus(s=>s?{...s,registered:true}:s);
  }catch(e){setError(e instanceof Error?e.message:'Impossible de modifier les notifications.');}
  finally{lock.current=false;setBusy(false);}
 }
 const available=supported();
 return <section className="push-settings"><div className="push-settings-title"><BellRing size={19}/><div><strong>Notifications sur cet appareil</strong><p>Recevoir une alerte même lorsque l’application est fermée, sans SMS. Aucun détail privé sur l’écran verrouillé.</p></div></div>
 {!available&&<p className="workspace-muted">Navigateur non compatible. Sur iPhone, installez la PWA sur l’écran d’accueil puis ouvrez-la.</p>}
 {status&&!status.enabled&&<p className="workspace-muted">Les notifications externes ne sont pas encore activées par BTDIGIT.</p>}
 {status?.registered&&<p className="workspace-muted">Activées pour votre session actuelle. La déconnexion les désactive.</p>}
 {error&&<p role="alert" className="auth-error">{error}</p>}
 <button type="button" className="workspace-button" disabled={busy||!status||(!status.registered&&(!available||!status.enabled))} onClick={()=>void toggle()}>{status?.registered?<BellOff size={16}/>:<BellRing size={16}/>} {busy?'Veuillez patienter…':status?.registered?'Désactiver sur cet appareil':'Activer sur cet appareil'}</button></section>;
}
