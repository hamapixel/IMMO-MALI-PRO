import {useEffect,useRef,useState} from 'react';
import {LocateFixed,Map,MapPin,Minus,Plus,ChevronLeft,ChevronRight,ChevronUp,ChevronDown,Check,Trash2} from 'lucide-react';

type Coordinates={lat:number;lng:number};
type Props={latitude:string;longitude:string;onChange:(latitude:string,longitude:string)=>void};
const limit=85.05112878;
const tileSize=256;
const clamp=(v:number,min:number,max:number)=>Math.min(max,Math.max(min,v));
const wrap=(lng:number)=>((lng+180)%360+360)%360-180;
const fmt=(n:number)=>n.toFixed(6);
export function parseCoordinates(lat:string,lng:string):Coordinates|null{
 if(!lat.trim()||!lng.trim())return null;
 const a=Number(lat),b=Number(lng);
 return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a)<=90&&Math.abs(b)<=180?{lat:a,lng:b}:null;
}
export function project({lat,lng}:Coordinates,z:number){
 const size=tileSize*2**z;
 const phi=clamp(lat,-limit,limit)*Math.PI/180;
 return {x:(wrap(lng)+180)/360*size,y:clamp((1-Math.asinh(Math.tan(phi))/Math.PI)/2*size,0,size-0.001)};
}
export function unproject(x:number,y:number,z:number):Coordinates{
 const size=tileSize*2**z;
 return {lat:Math.atan(Math.sinh(Math.PI*(1-2*clamp(y,0,size)/size)))*180/Math.PI,lng:wrap(x/size*360-180)};
}
function MapPicker({initial,onConfirm,onCancel}:{initial:Coordinates|null;onConfirm:(p:Coordinates)=>void;onCancel:()=>void}){
 const [center,setCenter]=useState<Coordinates>(initial??{lat:12.6392,lng:-8.0029});
 const [zoom,setZoom]=useState(initial?17:13);
 const [size,setSize]=useState({width:320,height:230});
 const [error,setError]=useState(false);
 const frame=useRef<HTMLDivElement>(null);
 const drag=useRef<{x:number;y:number;id:number}|null>(null);
 useEffect(()=>{
  const el=frame.current;if(!el)return;
  const resize=()=>{const r=el.getBoundingClientRect();if(r.width>0&&r.height>0)setSize({width:r.width,height:r.height});};
  resize();
  if(typeof ResizeObserver==='undefined')return;
  const observer=new ResizeObserver(resize);observer.observe(el);return()=>observer.disconnect();
 },[]);
 const world=project(center,zoom);
 const x0=world.x-size.width/2,y0=world.y-size.height/2,n=2**zoom;
 const tiles:{key:string;url:string;x:number;y:number}[]=[];
 for(let x=Math.floor(x0/tileSize);x<Math.ceil((x0+size.width)/tileSize);x++){
  for(let y=Math.floor(y0/tileSize);y<Math.ceil((y0+size.height)/tileSize);y++){
   if(y<0||y>=n)continue;
   const wrapped=((x%n)+n)%n;
   const template=import.meta.env.VITE_MAP_TILE_URL||'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
   tiles.push({key:zoom+'/'+x+'/'+y,url:template.replace('{z}',String(zoom)).replace('{x}',String(wrapped)).replace('{y}',String(y)),x:x*tileSize-x0,y:y*tileSize-y0});
  }
 }
 function shift(dx:number,dy:number){setCenter(previous=>{const p=project(previous,zoom);return unproject(p.x+dx,p.y+dy,zoom);});}
 return <div className="estate-map-picker">
  <p>Déplacez la carte ou cliquez sur un emplacement, puis confirmez le point au centre. Le centre initial est indicatif.</p>
  <div className="estate-map-frame" ref={frame} role="group" aria-label="Carte de sélection du bien"
    onPointerDown={e=>{if(e.button!==0)return;drag.current={x:e.clientX,y:e.clientY,id:e.pointerId};e.currentTarget.setPointerCapture?.(e.pointerId);}}
    onPointerCancel={()=>{drag.current=null;}}
    onPointerUp={e=>{const start=drag.current;drag.current=null;if(!start||start.id!==e.pointerId)return;const dx=e.clientX-start.x,dy=e.clientY-start.y;if(Math.hypot(dx,dy)>5){shift(-dx,-dy);}else{const rect=e.currentTarget.getBoundingClientRect();shift(e.clientX-rect.left-rect.width/2,e.clientY-rect.top-rect.height/2);}}}>
   {tiles.map(t=><img key={t.key} src={t.url} alt="" draggable={false} referrerPolicy="strict-origin-when-cross-origin" style={{left:t.x,top:t.y}} onError={()=>setError(true)}/>)}
   <span className="estate-map-marker" aria-hidden="true"><MapPin size={32} fill="#103d35" color="#fff"/></span>
  </div>
  <div className="estate-map-credit"><a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a><a href="https://www.openstreetmap.org/fixthemap" target="_blank" rel="noopener noreferrer">Signaler une erreur</a></div>
  <div className="estate-map-tools">
   <button type="button" className="icon-button" aria-label="Zoom avant" disabled={zoom>=19} onClick={()=>setZoom(z=>Math.min(19,z+1))}><Plus size={18}/></button>
   <button type="button" className="icon-button" aria-label="Zoom arrière" disabled={zoom<=3} onClick={()=>setZoom(z=>Math.max(3,z-1))}><Minus size={18}/></button>
   <button type="button" className="icon-button" aria-label="Déplacer vers l’ouest" onClick={()=>shift(-100,0)}><ChevronLeft size={18}/></button>
   <button type="button" className="icon-button" aria-label="Déplacer vers le nord" onClick={()=>shift(0,-100)}><ChevronUp size={18}/></button>
   <button type="button" className="icon-button" aria-label="Déplacer vers le sud" onClick={()=>shift(0,100)}><ChevronDown size={18}/></button>
   <button type="button" className="icon-button" aria-label="Déplacer vers l’est" onClick={()=>shift(100,0)}><ChevronRight size={18}/></button>
  </div>
  {error&&<p role="alert">Certaines images de carte sont indisponibles. Vérifiez la connexion ou saisissez les coordonnées manuellement.</p>}
  <p className="estate-map-coordinates" aria-live="polite">{fmt(center.lat)}, {fmt(center.lng)}</p>
  <div className="estate-location-actions"><button type="button" className="workspace-button" onClick={onCancel}>Fermer la carte</button><button type="button" className="property-primary" disabled={error} onClick={()=>onConfirm(center)}><Check size={16} aria-hidden="true"/> Confirmer le point</button></div>
 </div>;
}
export default function PropertyLocation({latitude,longitude,onChange}:Props){
 const [pending,setPending]=useState(false),[map,setMap]=useState(false),[notice,setNotice]=useState(''),[failure,setFailure]=useState('');
 const sequence=useRef(0);
 useEffect(()=>()=>{sequence.current++;},[]);
 const point=parseCoordinates(latitude,longitude);
 function apply(p:Coordinates){
  sequence.current++;setPending(false);onChange(fmt(p.lat),fmt(p.lng));setMap(false);setFailure('');
 }
 function locate(){
  if(!navigator.geolocation){setFailure('Le GPS n’est pas disponible sur cet appareil.');return;}
  setFailure('');setNotice('');setMap(false);setPending(true);
  const token=++sequence.current;
  try{
   navigator.geolocation.getCurrentPosition(position=>{
    if(token!==sequence.current)return;
    const {latitude,longitude,accuracy}=position.coords;
    if(!parseCoordinates(String(latitude),String(longitude))){setPending(false);setFailure('Coordonnées GPS invalides.');return;}
    apply({lat:latitude,lng:longitude});
    setNotice('Position récupérée'+(Number.isFinite(accuracy)?' · précision estimée : '+Math.round(accuracy)+' m':'')+'. Vérifiez que vous êtes bien au niveau du bien.');
   },error=>{
    if(token!==sequence.current)return;
    setPending(false);setFailure(error.code===1?'Localisation refusée. Autorisez-la dans votre navigateur ou utilisez la carte.':error.code===3?'La localisation prend trop de temps. Réessayez ou utilisez la carte.':'Position GPS indisponible. Utilisez la carte ou la saisie manuelle.');
   },{enableHighAccuracy:true,timeout:15000,maximumAge:0});
  }catch{if(token===sequence.current){setPending(false);setFailure('Impossible d’accéder à la localisation. Utilisez HTTPS ou localhost.');}}
 }
 function manual(lat:string,lng:string){sequence.current++;setPending(false);setNotice('');setFailure('');onChange(lat,lng);}
 return <div className="estate-location">
  <div className="estate-subheading"><MapPin size={16} aria-hidden="true"/> Coordonnées GPS (facultatives)</div>
  <p>Utilisez le GPS uniquement lorsque vous vous trouvez sur place.</p>
  <button type="button" className="property-primary estate-gps-button" disabled={pending} onClick={locate}><LocateFixed size={18} aria-hidden="true"/>{pending?'Recherche GPS…':'Utiliser ma position GPS'}</button>
  {pending&&<button type="button" className="workspace-button" onClick={()=>{sequence.current++;setPending(false);}}>Annuler la recherche GPS</button>}
  {notice&&<p className="estate-location-notice" role="status">{notice}</p>}{failure&&<p className="auth-error" role="alert">{failure}</p>}
  <div className="estate-field-grid">
   <label className="auth-field"><span className="estate-field-label"><LocateFixed size={16} aria-hidden="true"/>Latitude GPS</span><input type="number" min={-90} max={90} step="0.000001" placeholder="Automatique ou manuelle" value={latitude} onChange={e=>manual(e.target.value,longitude)}/></label>
   <label className="auth-field"><span className="estate-field-label"><LocateFixed size={16} aria-hidden="true"/>Longitude GPS</span><input type="number" min={-180} max={180} step="0.000001" placeholder="Automatique ou manuelle" value={longitude} onChange={e=>manual(latitude,e.target.value)}/></label>
  </div>
  <div className="estate-location-actions"><button type="button" className="workspace-button estate-map-button" aria-expanded={map} onClick={()=>{sequence.current++;setPending(false);setMap(v=>!v);}}><Map size={17} aria-hidden="true"/>{map?'Masquer la carte':'Choisir sur une carte'}</button>{(latitude||longitude)&&<button type="button" className="workspace-button estate-map-button" onClick={()=>{manual('','');setMap(false);}}><Trash2 size={16} aria-hidden="true"/> Effacer</button>}</div>
  {map&&<MapPicker initial={point} onConfirm={p=>{apply(p);setNotice('Point sélectionné sur la carte.');}} onCancel={()=>setMap(false)}/>}
 </div>;
}
