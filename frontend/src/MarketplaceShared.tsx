import {useEffect,useState,useRef,type ReactNode,type PointerEvent as ReactPointerEvent} from 'react';
import {ChevronLeft,ChevronRight,Image as ImageIcon} from 'lucide-react';
import {AppLoading} from './AppStatus';
import type {Page} from './platform';
export function useListingLoad<T>(path:string,get:(path:string,signal?:AbortSignal)=>Promise<T>,revision=0){
 const [r,setR]=useState<{token:string;data:T|null;error:string}>({token:'',data:null,error:''});const token=path+'|'+revision;
 useEffect(()=>{if(!path)return;const c=new AbortController();get(path,c.signal).then(data=>{if(!c.signal.aborted)setR({token,data,error:''});}).catch(e=>{if(!c.signal.aborted)setR({token,data:null,error:e instanceof Error?e.message:'Service indisponible.'});});return()=>c.abort();},[path,get,token]);
 return r.token===token?r:{data:null,error:''};
}
export function Load({data,error,children}:{data:unknown;error:string;children:ReactNode}){return error?<p role="alert" className="auth-error">{error}</p>:data?<>{children}</>:<AppLoading label="Chargement des annonces…"/>;}
export function Pages({data,onPage}:{data:Page<unknown>;onPage:(n:number)=>void}){return <div className="list-pagination"><span>{data.count} résultat(s) · Page {data.page}/{data.pages}</span><button type="button" className="icon-button" disabled={data.page<=1} onClick={()=>onPage(data.page-1)} aria-label="Page précédente"><ChevronLeft size={17}/></button><button type="button" className="icon-button" disabled={data.page>=data.pages} onClick={()=>onPage(data.page+1)} aria-label="Page suivante"><ChevronRight size={17}/></button></div>;}
export function DragStrip({children,label,className=''}:{children:ReactNode;label:string;className?:string}){
 const ref=useRef<HTMLDivElement>(null),drag=useRef<{x:number;scroll:number;id:number;moved:boolean}|null>(null),block=useRef(false);
 function start(e:ReactPointerEvent<HTMLDivElement>){if(e.pointerType!=='mouse'||e.button!==0||!ref.current)return;block.current=false;drag.current={x:e.clientX,scroll:ref.current.scrollLeft,id:e.pointerId,moved:false};}
 function move(e:ReactPointerEvent<HTMLDivElement>){const d=drag.current;if(!d||!ref.current||e.pointerId!==d.id)return;const delta=e.clientX-d.x;if(Math.abs(delta)>5&&!d.moved){d.moved=true;ref.current.setPointerCapture?.(e.pointerId);}if(d.moved){ref.current.scrollLeft=d.scroll-delta;e.preventDefault();}}
 function end(){block.current=!!drag.current?.moved;drag.current=null;}
 return <div ref={ref} role="region" aria-label={label} tabIndex={0} className={'market-strip '+className} onPointerDown={start} onPointerMove={move} onPointerUp={end} onPointerCancel={end} onPointerLeave={()=>{if(!drag.current?.moved)drag.current=null;}} onClickCapture={e=>{if(block.current){e.preventDefault();e.stopPropagation();block.current=false;}}} onDragStart={e=>e.preventDefault()}>{children}</div>;
}
export function Gallery({photos,url,title}:{photos:string[];url:(p:string)=>string;title:string}){
 const [selected,setSelected]=useState(0);const index=Math.min(selected,Math.max(0,photos.length-1));
 return <div className="market-gallery">{photos.length?<><img className="market-main-photo" src={url(photos[index])} alt={title+' — photo '+(index+1)} draggable={false}/><DragStrip label="Galerie de photos" className="market-thumbs">{photos.map((p,i)=><button type="button" key={p} aria-label={'Photo '+(i+1)} aria-pressed={i===index} onClick={()=>setSelected(i)}><img src={url(p)} alt="" loading="lazy" draggable={false}/></button>)}</DragStrip></>:<div className="market-no-photo"><ImageIcon size={32}/><span>Aucune photo</span></div>}</div>;
}
