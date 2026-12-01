import {Component,useEffect,useState,type ReactNode} from 'react';
import {RefreshCw,WifiOff,AlertTriangle} from 'lucide-react';

export function AppLoading({label='Chargement…',full=false}:{label?:string;full?:boolean}){
 const [show,setShow]=useState(false);
 useEffect(()=>{if(full)return;const timer=setTimeout(()=>setShow(true),350);return()=>clearTimeout(timer);},[full]);
 // Reserve a small local space without flashing the startup logo on fast navigation.
 if(!full)return <div className="module-loading" aria-busy="true" role="status" aria-label={label}>{show&&<span className="module-loading-line"><span className="module-spinner" aria-hidden="true"/><span>{label}</span></span>}</div>;
 return <div className="app-status app-status-full" role="status" aria-live="polite" aria-busy="true"><div className="app-status-card"><div className="app-loader-mark"><span className="app-loader-ring"/><img src="/logo.svg" alt="" width="58" height="58"/></div><strong>IMMO MALI PRO</strong><p>{label}</p><small>Une solution BTDIGIT</small></div></div>;
}
export function AppUnavailable({title,description,onRetry,full=true,offline=true}:{title:string;description:string;onRetry:()=>void;full?:boolean;offline?:boolean}){
 const Icon=offline?WifiOff:AlertTriangle;
 return <div className={'app-status '+(full?'app-status-full':'app-status-inline')}><section className="app-status-card" role="alert"><img className="app-status-logo" src="/logo.svg" alt="" width="64" height="64"/><strong>IMMO MALI PRO</strong><h2><Icon size={21} aria-hidden="true"/><span>{title}</span></h2><p>{description}</p><button type="button" className="auth-primary" onClick={onRetry}><RefreshCw size={17} aria-hidden="true"/><span>Réessayer</span></button><small>Une solution BTDIGIT</small></section></div>;
}
export class AppErrorBoundary extends Component<{children:ReactNode;full?:boolean},{failed:boolean;revision:number}>{
 state={failed:false,revision:0};
 static getDerivedStateFromError(){return {failed:true};}
 render(){
  if(this.state.failed)return <AppUnavailable full={this.props.full??false} offline={false} title="Cet écran n’a pas pu s’afficher" description="Une erreur d’affichage est survenue. Réessayez d’ouvrir cet écran. Votre session n’est pas fermée automatiquement." onRetry={()=>this.setState(s=>({failed:false,revision:s.revision+1}))}/>;
  return <BoundaryContent key={this.state.revision}>{this.props.children}</BoundaryContent>;
 }
}
function BoundaryContent({children}:{children:ReactNode}){return <>{children}</>;}
