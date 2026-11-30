import {createContext,useContext,useEffect,useRef,useState,type ReactNode} from 'react';
import {Download,Moon,Sun,Wifi,WifiOff,X} from 'lucide-react';
import {applyTheme,initialTheme,useOnline,type Theme} from './device';

interface InstallPrompt extends Event {prompt():Promise<void>;userChoice:Promise<{outcome:'accepted'|'dismissed'}>}
type Device={theme:Theme;toggleTheme:()=>void;online:boolean;installed:boolean;install:()=>void};
const DeviceContext=createContext<Device>({theme:'light',toggleTheme:()=>{},online:true,installed:true,install:()=>{}});
function isStandalone(){return (typeof window.matchMedia==='function'&&window.matchMedia('(display-mode: standalone)').matches)||(navigator as Navigator&{standalone?:boolean}).standalone===true;}

export function Modal({title,children,onClose,wide=false}:{title:string;children:ReactNode;onClose:()=>void;wide?:boolean}){
 const ref=useRef<HTMLDialogElement>(null);
 useEffect(()=>{const dialog=ref.current;if(dialog&&!dialog.open){if(typeof dialog.showModal==='function')dialog.showModal();else dialog.setAttribute('open','');}return()=>{if(dialog?.open&&typeof dialog.close==='function')dialog.close();};},[]);
 return <dialog ref={ref} className={wide?"premium-dialog premium-dialog-wide":"premium-dialog"} aria-label={title} onCancel={e=>{e.preventDefault();onClose();}}><div className="dialog-heading"><h2>{title}</h2><button type="button" className="icon-button" aria-label="Fermer" onClick={onClose}><X size={20}/></button></div>{children}</dialog>;
}
export function DeviceProvider({children}:{children:ReactNode}){
 const online=useOnline();
 const [theme,setTheme]=useState(initialTheme);
 const [installed,setInstalled]=useState(isStandalone);
 const prompt=useRef<InstallPrompt|null>(null);
 const [instructions,setInstructions]=useState(false);
 useEffect(()=>{applyTheme(theme);},[theme]);
 useEffect(()=>{
  const capture=(event:Event)=>{event.preventDefault();prompt.current=event as InstallPrompt;};
  const done=()=>{prompt.current=null;setInstalled(true);setInstructions(false);};
  window.addEventListener('beforeinstallprompt',capture);window.addEventListener('appinstalled',done);
  const media=typeof window.matchMedia==='function'?window.matchMedia('(display-mode: standalone)'):null;
  const change=()=>setInstalled(isStandalone());media?.addEventListener?.('change',change);
  return()=>{window.removeEventListener('beforeinstallprompt',capture);window.removeEventListener('appinstalled',done);media?.removeEventListener?.('change',change);};
 },[]);
 async function install(){
  if(!prompt.current){setInstructions(true);return;}
  const event=prompt.current;prompt.current=null;
  try{await event.prompt();await event.userChoice;}catch{setInstructions(true);}
 }
 const ios=/iPhone|iPad|iPod/i.test(navigator.userAgent)||(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 return <DeviceContext.Provider value={{theme,toggleTheme:()=>setTheme(t=>t==='light'?'dark':'light'),online,installed,install:()=>void install()}}>{children}
 {instructions&&<Modal title="Installer IMMO MALI PRO" onClose={()=>setInstructions(false)}><div className="install-intro"><img src="/icon-192.png" alt="" width="64" height="64"/><p>Retrouvez votre application directement sur votre appareil.</p></div>{ios?<p>Dans Safari, ouvrez le menu Partager, puis choisissez « Sur l’écran d’accueil » et confirmez.</p>:<p>Dans Chrome ou Edge, ouvrez le menu du navigateur et recherchez « Installer l’application » ou « Ajouter à l’écran d’accueil ». Si l’option n’apparaît pas, utilisez un navigateur compatible et une connexion HTTPS (ou localhost).</p>}<button type="button" className="auth-primary" onClick={()=>setInstructions(false)}>Compris</button></Modal>}
 </DeviceContext.Provider>;
}
export const useDevice=()=>useContext(DeviceContext);
export function DeviceControls({compact=false}:{compact?:boolean}){
 const d=useDevice();
 return <div className="device-controls"><span className={'network-chip '+(d.online?'':'network-off')} title="État réseau détecté par le navigateur">{d.online?<Wifi size={15}/>:<WifiOff size={15}/>}<span>{d.online?'En ligne':'Hors connexion'}</span></span><button type="button" className="icon-button" onClick={d.toggleTheme} aria-label={d.theme==='light'?'Activer le mode sombre':'Activer le mode clair'}>{d.theme==='light'?<Moon size={19}/>:<Sun size={19}/>}</button>{!d.installed&&<button type="button" className="install-button" onClick={d.install} aria-label="Installer l’application"><Download size={18}/><span>{compact?'Installer':'Installer l’application'}</span></button>}</div>;
}
export function OnlineGate({children}:{children:ReactNode}){
 const {online}=useDevice();
 if(online)return <>{children}</>;
 return <main className="offline-screen"><DeviceControls/><section className="workspace-card"><img src="/logo.svg" width="76" height="76" alt=""/><h1>Vous êtes hors connexion</h1><p>L’application reste disponible, mais vos informations privées sont verrouillées. Reconnectez-vous pour vérifier votre session et retrouver votre espace.</p><p className="workspace-muted">Aucune opération métier n’est mise en attente dans cette version.</p><button className="auth-primary" type="button" onClick={()=>location.reload()}>Réessayer</button></section></main>;
}
