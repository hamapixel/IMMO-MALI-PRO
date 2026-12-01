import {Component,useEffect,useState,type ReactNode,type ErrorInfo} from 'react';
import {RefreshCw,WifiOff,AlertTriangle} from 'lucide-react';
import {ScreenLoadError} from './lazyScreen';

export function AppLoading({label='Chargement…',full=false}:{label?:string;full?:boolean}){
 const [show,setShow]=useState(false);
 useEffect(()=>{if(full)return;const timer=setTimeout(()=>setShow(true),350);return()=>clearTimeout(timer);},[full]);
 // Reserve a small local space without flashing the startup logo on fast navigation.
 if(!full)return <div className="module-loading" aria-busy="true" role="status" aria-label={label}>{show&&<span className="module-loading-line"><span className="module-spinner" aria-hidden="true"/><span>{label}</span></span>}</div>;
 return <div className="app-status app-status-full" role="status" aria-live="polite" aria-busy="true"><div className="app-status-card"><div className="app-loader-mark"><span className="app-loader-ring"/><img src="/logo.svg" alt="" width="58" height="58"/></div><strong>IMMO MALI PRO</strong><p>{label}</p><small>Une solution BTDIGIT</small></div></div>;
}
export function AppUnavailable({title,description,onRetry,full=true,offline=true,buttonLabel='Réessayer',onRefresh}:{title:string;description:string;onRetry:()=>void;full?:boolean;offline?:boolean;buttonLabel?:string;onRefresh?:()=>void}){
 const Icon=offline?WifiOff:AlertTriangle;
 return <div className={'app-status '+(full?'app-status-full':'app-status-inline')}><section className="app-status-card" role="alert">{full&&<><img className="app-status-logo" src="/logo.svg" alt="" width="64" height="64"/><strong>IMMO MALI PRO</strong></>}<h2><Icon size={21} aria-hidden="true"/><span>{title}</span></h2><p>{description}</p><button type="button" className="auth-primary" onClick={onRetry}><RefreshCw size={17} aria-hidden="true"/><span>{buttonLabel}</span></button>{onRefresh&&<button type="button" className="workspace-button" onClick={onRefresh}>Actualiser l’application</button>}{full&&<small>Une solution BTDIGIT</small>}</section></div>;
}
export class AppErrorBoundary extends Component<{children:ReactNode;full?:boolean},{failed:boolean;revision:number;assetFailure:boolean}>{
 state={failed:false,revision:0,assetFailure:false};
 static getDerivedStateFromError(error:unknown){return {failed:true,assetFailure:error instanceof ScreenLoadError};}
 componentDidCatch(error:Error,info:ErrorInfo){if(import.meta.env.DEV)console.error('[IMMO] Échec du rendu de la rubrique',error.name,info.componentStack);}
 render(){
  if(this.state.assetFailure)return <AppUnavailable full={this.props.full??false} offline={false} title="Cette rubrique n’a pas pu être chargée" description="Un fichier de l’application est momentanément inaccessible ou une mise à jour est disponible. Actualisez l’application après avoir vérifié votre connexion. Aucune opération n’est renvoyée automatiquement." buttonLabel="Actualiser l’application" onRetry={()=>window.location.reload()}/>;
  if(this.state.failed)return <AppUnavailable full={this.props.full??false} offline={false} title="Cet écran n’a pas pu s’afficher" description="Réessayez d’ouvrir cet écran. Si le problème persiste, actualisez l’application. Votre session n’est pas fermée automatiquement et aucun paiement n’est renvoyé." onRetry={()=>this.setState(s=>({failed:false,revision:s.revision+1,assetFailure:false}))} onRefresh={()=>window.location.reload()}/>;
  return <BoundaryContent key={this.state.revision}>{this.props.children}</BoundaryContent>;
 }
}
function BoundaryContent({children}:{children:ReactNode}){return <>{children}</>;}
