import {useEffect,useRef,useState} from 'react';
import {ArrowRight,Building2,Download,House,LayoutGrid,Menu,Moon,Sun,Tag,UserRound,X} from 'lucide-react';
import {DeviceControls,useDevice} from './DeviceControls';
import './public-polish.css';

const links=[
 {href:'/accueil',label:'Accueil',icon:House},
 {href:'/accueil#fonctionnalites',label:'Fonctionnalités',icon:LayoutGrid},
 {href:'/tarifs',label:'Tarifs',icon:Tag},
 {href:'/annonces',label:'Annonces',icon:Building2},
 {href:'/accueil#faq',label:'FAQ',icon:UserRound},
];
export default function PublicHeader({active}:{active:'home'|'pricing'|'market'}){
 const [open,setOpen]=useState(false);
 const trigger=useRef<HTMLButtonElement>(null);
 const dialog=useRef<HTMLDialogElement>(null);
 const device=useDevice();
 useEffect(()=>{
  if(!open)return;
  const panel=dialog.current;
  if(!panel)return;
  if(typeof panel.showModal==='function'){if(!panel.open)panel.showModal();}
  else panel.setAttribute('open','');
  const previous=document.body.style.overflow;document.body.style.overflow='hidden';
  const media=typeof matchMedia==='function'?matchMedia('(min-width: 901px)'):null;
  const resize=()=>{if(media?.matches)setOpen(false);};
  media?.addEventListener?.('change',resize);
  return()=>{if(panel.open&&typeof panel.close==='function')panel.close();document.body.style.overflow=previous;media?.removeEventListener?.('change',resize);trigger.current?.focus();};
 },[open]);
 const current=(href:string)=>href==='/accueil'&&active==='home'||href==='/tarifs'&&active==='pricing'||href==='/annonces'&&active==='market';
 function item(href:string,label:string,Icon:typeof House){return <a key={href} href={href} aria-current={current(href)?'page':undefined} onClick={()=>setOpen(false)}><Icon size={19}/><span>{label}</span><ArrowRight size={16} className="public-menu-arrow"/></a>;}
 return <header className="public-header">
  <div className="public-header-inner">
   <a href="/accueil" className="public-brand"><img src="/logo.svg" alt="" width="42" height="42"/><span><strong>IMMO MALI</strong><small>Une solution BTDIGIT</small></span></a>
   <nav className="public-desktop-nav" aria-label="Navigation principale">{links.map(({href,label})=><a href={href} key={href} aria-current={current(href)?'page':undefined}>{label}</a>)}</nav>
   <div className="public-header-actions"><div className="public-desktop-tools"><DeviceControls compact/></div><a href="/" className="public-space-link">Mon espace</a><button ref={trigger} type="button" className="public-burger" aria-label="Ouvrir le menu" aria-expanded={open} aria-haspopup="dialog" onClick={()=>setOpen(true)}><Menu size={23}/></button></div>
  </div>
  {open&&<dialog ref={dialog} className="public-drawer" aria-label="Menu principal" onCancel={e=>{e.preventDefault();setOpen(false);}} onClick={e=>{if(e.target===e.currentTarget)setOpen(false);}}>
    <div className="public-drawer-inner">
     <div className="public-drawer-head"><a href="/accueil" className="public-brand" onClick={()=>setOpen(false)}><img src="/logo.svg" alt="" width="44" height="44"/><span><strong>IMMO MALI</strong><small>Une solution BTDIGIT</small></span></a><button type="button" className="public-burger public-close" aria-label="Fermer le menu" onClick={()=>setOpen(false)} autoFocus><X size={22}/></button></div>
     <p className="public-menu-label">NAVIGATION</p><nav className="public-menu-links" aria-label="Navigation mobile">{links.map(({href,label,icon})=>item(href,label,icon))}{item('/','Mon espace',UserRound)}</nav>
     <p className="public-menu-label">PRÉFÉRENCES</p><div className="public-menu-links"><button type="button" onClick={device.toggleTheme}>{device.theme==='light'?<Moon size={19}/>:<Sun size={19}/>}<span>{device.theme==='light'?'Mode sombre':'Mode clair'}</span></button>{!device.installed&&<button type="button" onClick={()=>{setOpen(false);device.install();}}><Download size={19}/><span>Installer l’application</span></button>}</div>
     <a className="public-drawer-cta" href="/?inscription=agency" onClick={()=>setOpen(false)}>Créer un compte <ArrowRight size={18}/></a>
    </div>
  </dialog>}
 </header>;
}
