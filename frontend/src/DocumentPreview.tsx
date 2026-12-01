import {useEffect,useRef,useState,type ReactNode} from 'react';
import {ArrowLeft,Printer,Download} from 'lucide-react';
import {apiFetch} from './sessionEvents';

// Only explicitly marked, same-origin API links can open the viewer.
// Rebuild the document from an allowlist; no scripts, links, forms or remote images.
export function safePrintHtml(html:string){
 const doc=new DOMParser().parseFromString(html,'text/html');
 const allowed=new Set('BODY HEADER FOOTER MAIN SECTION ARTICLE DIV H1 H2 H3 H4 P SPAN STRONG B EM I SMALL BR HR TABLE THEAD TBODY TFOOT TR TH TD CAPTION COLGROUP COL DL DT DD UL OL LI IMG'.split(' '));
 function clean(node:Node):string{
  if(node.nodeType===3){const el=document.createElement('span');el.textContent=node.textContent;return el.innerHTML;}
  if(!(node instanceof Element)||!allowed.has(node.tagName))return '';
  const tag=node.tagName.toLowerCase(),el=document.createElement(tag);
  for(const name of ['class','colspan','rowspan','width','height','alt','style']){const v=node.getAttribute(name);if(v!==null)el.setAttribute(name,v);}
  if(tag==='img'){const src=node.getAttribute('src')||'';if(!/^data:image\/(png|jpeg|webp|gif);base64,[a-z0-9+/=]+$/i.test(src))return '';el.setAttribute('src',src);return el.outerHTML;}
  el.innerHTML=Array.from(node.childNodes).map(clean).join('');return el.outerHTML;
 }
 const styles=Array.from(doc.querySelectorAll('style')).map(s=>(s.textContent||'').replace(/<\/style/gi,'')).join('\n');
 const body=Array.from(doc.body.childNodes).map(clean).join('');
 return '<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:; base-uri \'none\'; form-action \'none\'"><style>'+styles+'\nhtml{background:white;color:#172b26}body{overflow-wrap:anywhere}img{max-width:100%}.screen{display:none}@media screen{body{padding:12px;box-sizing:border-box}}'+'</style></head><body>'+body+'</body></html>';
}
type Selection={url:string;label:string;trigger:HTMLElement};
export default function DocumentPreview({children}:{children:ReactNode}){
 const [selection,setSelection]=useState<Selection|null>(null),[html,setHtml]=useState(''),[file,setFile]=useState(''),[error,setError]=useState(''),[ready,setReady]=useState(false);
 const frame=useRef<HTMLIFrameElement>(null),dialog=useRef<HTMLDialogElement>(null),back=useRef<HTMLButtonElement>(null);
 useEffect(()=>{
  function open(e:MouseEvent){if(e.defaultPrevented||e.button!==0||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return;const a=e.target instanceof Element?e.target.closest<HTMLAnchorElement>('a[data-print-preview]'):null;if(!a)return;const u=new URL(a.href,location.href);if(u.origin!==location.origin||!u.pathname.startsWith('/api/'))return;e.preventDefault();setHtml('');setFile('');setError('');setReady(false);setSelection({url:u.pathname+u.search,label:a.textContent?.trim()||'Document',trigger:a});}
  document.addEventListener('click',open);return()=>document.removeEventListener('click',open);
 },[]);
 useEffect(()=>{if(!selection)return;const c=new AbortController();let objectUrl='';apiFetch(selection.url,{signal:c.signal,credentials:'same-origin',cache:'no-store'}).then(async r=>{if(!r.ok)throw new Error('Document indisponible ou accès refusé.');const type=r.headers.get('content-type')||'';if(type.includes('text/html')){const h=await r.text();if(!c.signal.aborted)setHtml(safePrintHtml(h));}else if(type.includes('application/pdf')){const blob=await r.blob();if(!c.signal.aborted){objectUrl=URL.createObjectURL(blob);setFile(objectUrl);}}else throw new Error('Ce format ne peut pas être prévisualisé.');}).catch(e=>{if(!c.signal.aborted)setError(e instanceof Error?e.message:'Impossible de charger le document.');});return()=>{c.abort();if(objectUrl)URL.revokeObjectURL(objectUrl);};},[selection]);
 useEffect(()=>{if(!selection)return;const d=dialog.current;if(d&&!d.open){if(typeof d.showModal==='function')d.showModal();else d.setAttribute('open','');}back.current?.focus();return()=>{if(d?.open&&typeof d.close==='function')d.close();};},[selection]);
 function close(){const trigger=selection?.trigger;setSelection(null);setHtml('');setFile('');setReady(false);trigger?.focus();}
 function print(){try{const w=frame.current?.contentWindow;if(!w)return;w.focus();w.print();}catch{setError('Impression indisponible sur cet appareil. Utilisez le téléchargement PDF si proposé.');}}
 return <>{children}{selection&&<dialog ref={dialog} className="document-preview" aria-label="Aperçu du document" onCancel={e=>{e.preventDefault();close();}}><header className="document-preview-toolbar"><button ref={back} type="button" className="workspace-button" onClick={close}><ArrowLeft size={18}/> Retour</button><div><h2>Aperçu du document</h2><p>{selection.label}</p></div><button type="button" className="property-primary" disabled={!ready||!html} onClick={print}><Printer size={18}/> Imprimer</button>{file&&<a className="workspace-button" href={file} download="document.pdf"><Download size={18}/> Télécharger PDF</a>}</header>{error&&<p role="alert" className="auth-error">{error}</p>}{!html&&!file&&!error&&<p role="status" className="workspace-muted">Chargement du document…</p>}{html&&<iframe ref={frame} title="Document à imprimer" className="document-preview-frame" sandbox="allow-same-origin allow-modals" srcDoc={html} onLoad={()=>setReady(true)}/>}{file&&<iframe title="Document PDF" className="document-preview-frame" src={file}/>}</dialog>}</>;
}
