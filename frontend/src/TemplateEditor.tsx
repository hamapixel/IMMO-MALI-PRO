import {useEffect,useRef,useState,type FormEvent,type ReactNode} from 'react';
import {FileText,ShieldCheck,ImagePlus,Save,Eye,BookOpen,Bold,Underline,Heading as HeadingIcon,ListOrdered,Trash2} from 'lucide-react';
import {leaseGet,leaseMutate,type Template} from './leaseApi';

const PREFIX='#!immo-clauses-v1\n';
const categories=[
 ['commerce','Location commerciale','Boutique, magasin ou local commercial','Le local est destiné à l’activité commerciale convenue entre les parties. Toute modification de cette destination est à convenir par écrit.'],
 ['residence','Location résidentielle','Maison ou villa','Le bien est destiné à l’habitation selon les conditions convenues. Les parties précisent les occupants autorisés et les règles d’usage.'],
 ['appartement','Location d’appartement','Appartement ou studio','Les parties précisent les règles d’utilisation des parties communes et la répartition des charges.'],
 ['chambre','Location de chambre','Chambre ou porte dans une concession','Les parties précisent les espaces privatifs et partagés ainsi que les règles d’accès et d’entretien.'],
 ['bureau','Location professionnelle','Bureau ou espace professionnel','Le local est destiné à l’activité professionnelle convenue. Les parties précisent les conditions d’accès et les équipements mis à disposition.'],
 ['entrepot','Location d’entrepôt','Hangar ou dépôt','Les parties précisent les usages autorisés du dépôt, les produits stockés et les conditions de sécurité convenues.'],
] as const;
function preset(category:typeof categories[number]){
 return [
 '# Article 1 — Destination du bien',category[3],
 '# Article 2 — Loyer et échéance','Le montant et la date de paiement sont précisés dans le contrat. Les modalités de paiement sont convenues entre les parties.',
 '# Article 3 — Caution et avance','Les parties précisent les modalités de versement, d’imputation et de restitution, le cas échéant.',
 '# Article 4 — Charges et entretien','Les parties conviennent de la répartition des charges, de l’entretien et des réparations. Un état des lieux peut être établi contradictoirement.',
 '# Article 5 — Durée et fin du contrat','Les modalités de renouvellement et de fin de contrat sont définies dans les conditions particulières et conformément aux règles applicables.',
 '# Article 6 — Autres conditions','Les parties précisent les éventuelles conditions complémentaires avant signature.',
 ].join('\n');
}
function Inline({value}:{value:string}){return <>{value.split(/(\*\*[^*\n]+\*\*|__[^_\n]+__)/g).map((s,i)=>s.startsWith('**')&&s.endsWith('**')&&s.length>4?<strong key={i}>{s.slice(2,-2)}</strong>:s.startsWith('__')&&s.endsWith('__')&&s.length>4?<u key={i}>{s.slice(2,-2)}</u>:<span key={i}>{s}</span>)}</>;}
export function ClausePreview({value,formatted}:{value:string;formatted:boolean}){
 if(formatted)return <>{value.split('\n').map((line,i)=>line.startsWith('# ')?<h4 key={i}><Inline value={line.slice(2)}/></h4>:<p key={i}><Inline value={line||'\u00a0'}/></p>)}</>;
 const heading=/^\s*\*\*(Article\s+\d+\b[^*\r\n]*?)(?:\*\*)?\s*$/i;
 const lines=value.split(/\r?\n/);
 if(!lines.some(line=>heading.test(line)))return <p>{value}</p>;
 const blocks:{title?:string;text?:string}[]=[];
 let paragraph:string[]=[];
 function flush(){if(paragraph.length){blocks.push({text:paragraph.join('\n')});paragraph=[];}}
 for(const line of lines){const match=line.match(heading);if(match){flush();blocks.push({title:match[1].trim()});}else paragraph.push(line);}
 flush();
 return <>{blocks.map((block,i)=>block.title!==undefined?<h4 key={i}>{block.title}</h4>:<p key={i}>{block.text}</p>)}</>;
}
function SectionTitle({icon,title,sub}:{icon:ReactNode;title:string;sub:string}){return <div className="estate-section-heading"><span className="estate-section-icon">{icon}</span><div><h3>{title}</h3><p>{sub}</p></div></div>;}
export default function TemplateEditor({base,organization,item,duplicate=false,cancel,saved}:{base:string;organization:string;item?:Template;duplicate?:boolean;cancel:()=>void;saved:()=>void}){
 const initial=item?.clauses??'';
 const [name,setName]=useState(duplicate?((item?.name??'').slice(0,90)+' — copie'):item?.name??''),[header,setHeader]=useState(item?.header??''),[clauses,setClauses]=useState(initial.startsWith(PREFIX)?initial.slice(PREFIX.length):initial),[formatted,setFormatted]=useState(initial.startsWith(PREFIX)),[active,setActive]=useState(duplicate?true:item?.active??true);
 const [library,setLibrary]=useState(''),[pendingPreset,setPendingPreset]=useState(false),[preview,setPreview]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [file,setFile]=useState<File|null>(null),[filePreview,setFilePreview]=useState(''),[oldLogo,setOldLogo]=useState(''),[removeLogo,setRemoveLogo]=useState(false),[logoPending,setLogoPending]=useState(!!item?.has_logo),[logoError,setLogoError]=useState('');
 const field=useRef<HTMLTextAreaElement>(null),fileField=useRef<HTMLInputElement>(null);
 useEffect(()=>{
  if(!item?.has_logo)return;
  const c=new AbortController();
  leaseGet<Template&{logo:string}>(base+'templates/'+item.id+'/',c.signal).then(t=>{
   if(c.signal.aborted)return;
   if(t.logo?.startsWith('data:image/png;base64,')||t.logo?.startsWith('data:image/jpeg;base64,'))setOldLogo(t.logo);
   else setLogoError('Impossible de charger le logo existant.');
   setLogoPending(false);
  }).catch(()=>{if(!c.signal.aborted){setLogoError('Impossible de charger le logo existant.');setLogoPending(false);}});
  return()=>c.abort();
 },[base,item?.id,item?.has_logo]);
 useEffect(()=>{
  if(!file){setFilePreview('');return;}
  const reader=new FileReader();
  reader.onload=()=>{if(typeof reader.result==='string')setFilePreview(reader.result);};
  reader.readAsDataURL(file);return()=>{if(reader.readyState===FileReader.LOADING)reader.abort();};
 },[file]);
 const shownLogo=file?filePreview:removeLogo?'':oldLogo;
 function chooseFile(f:File|undefined){
  if(!f)return;
  if(!['image/png','image/jpeg'].includes(f.type)||f.size>256*1024||f.size<12){setError('Choisissez un logo JPEG ou PNG de 256 Kio maximum.');if(fileField.current)fileField.current.value='';return;}
  setError('');setFile(f);setRemoveLogo(false);
 }
 function applyPreset(){
  const selected=categories.find(x=>x[0]===library);if(!selected)return;
  setName(selected[1]);setClauses(preset(selected));setFormatted(true);setPendingPreset(false);
 }
 function format(kind:'title'|'bold'|'underline'|'number'){
  const el=field.current;if(!el)return;
  let a=el.selectionStart,b=el.selectionEnd;
  let selected=clauses.slice(a,b),replacement='';
  if(kind==='title'||kind==='number'){
   a=clauses.lastIndexOf('\n',Math.max(0,a-1))+1;
   // lastIndexOf at zero can match a leading newline; keep the first line accessible.
   if(el.selectionStart===0)a=0;
   const next=clauses.indexOf('\n',b);b=next<0?clauses.length:next;
   selected=clauses.slice(a,b);
   replacement=selected.split('\n').map((line,i)=>kind==='title'?'# '+line.replace(/^# /,''):(i+1)+'. '+line.replace(/^\d+\.\s*/,'')).join('\n');
  }else{
   const marker=kind==='bold'?'**':'__';replacement=marker+(selected||'Texte')+marker;
  }
  const next=clauses.slice(0,a)+replacement+clauses.slice(b);
  if(next.length>10000-PREFIX.length){setError('Limite de caractères atteinte.');return;}
  setFormatted(true);setClauses(next);
  requestAnimationFrame(()=>{el.focus();el.setSelectionRange(a,a+replacement.length);});
 }
 async function submit(e:FormEvent){
  e.preventDefault();if(busy)return;setError('');
  if(duplicate&&item?.has_logo&&!file&&!removeLogo&&(logoPending||logoError)){setError('Attendez le chargement du logo ou choisissez de le retirer.');return;}
  const payload={name,header,clauses:formatted?PREFIX+clauses:clauses,active,...(file?{}:removeLogo?{remove_logo:true}:duplicate&&item?.has_logo?{copy_logo_from:item.id}:{})};
  if(payload.clauses.length>10000){setError('Les clauses dépassent la limite autorisée.');return;}
  setBusy(true);
  try{
   let body:object=payload;
   if(file){const form=new FormData();form.append('payload',JSON.stringify(payload));form.append('file',file);body=form;}
   const editing=!!item&&!duplicate;
   await leaseMutate(base+'templates/'+(editing?item.id+'/':''),body,editing?'PATCH':'POST');saved();
  }catch(e){setError(e instanceof Error?e.message:'Enregistrement impossible.');}
  finally{setBusy(false);}
 }
 return <form className="estate-form property-form template-editor" onSubmit={submit}>
 {error&&<p role="alert" className="auth-error">{error}</p>}
 <div className="template-editor-top"><div><strong>{duplicate?'Créer une copie indépendante':'Personnaliser votre contrat'}</strong><p className="client-hint">Les contrats actifs déjà signés ou validés ne sont pas modifiés.</p></div><button type="button" className="workspace-button admin-action" aria-expanded={preview} onClick={()=>setPreview(x=>!x)}><Eye size={17}/> {preview?'Masquer l’aperçu':'Aperçu A4'}</button></div>
 <div className="estate-layout"><section className="estate-section"><SectionTitle icon={<BookOpen size={20}/>} title="Bibliothèque de modèles" sub="Exemples à personnaliser et à faire valider juridiquement."/>
 <label className="auth-field">Modèle proposé<select value={library} onChange={e=>{setLibrary(e.target.value);setPendingPreset(false);}}><option value="">Créer mon propre modèle</option>{categories.map(c=><option key={c[0]} value={c[0]}>{c[1]}</option>)}</select></label>
 {library&&<><p className="client-hint">{categories.find(x=>x[0]===library)?.[2]}</p><button type="button" className="workspace-button" onClick={()=>{if(clauses.trim()||name.trim())setPendingPreset(true);else applyPreset();}}>Utiliser ce modèle</button></>}
 {pendingPreset&&<div className="admin-note"><p>Remplacer le nom et les clauses actuellement saisis ?</p><div className="workspace-inline"><button type="button" className="workspace-button" onClick={()=>setPendingPreset(false)}>Annuler</button><button type="button" className="property-primary" onClick={applyPreset}>Confirmer</button></div></div>}
 <SectionTitle icon={<FileText size={20}/>} title="Identification et entête" sub="Le nom de votre organisation est ajouté automatiquement."/>
 <label className="auth-field">Nom du modèle<input required maxLength={100} value={name} onChange={e=>setName(e.target.value)}/></label>
 <label className="auth-field">Adresse et contacts de l’entête<textarea maxLength={250} value={header} onChange={e=>setHeader(e.target.value)}/></label>
 <label className="workspace-check"><input type="checkbox" checked={active} onChange={e=>setActive(e.target.checked)}/> Modèle actif</label>
 <div className="template-logo-section"><strong>Logo du contrat (facultatif)</strong>{logoPending&&<p className="client-hint">Chargement du logo…</p>}{logoError&&!removeLogo&&!file&&<p role="alert" className="auth-error">{logoError}</p>}{shownLogo&&<img className="template-logo-preview" src={shownLogo} alt="Logo du contrat"/>}<label className="client-upload-zone"><ImagePlus size={23}/><span><strong>{file?.name??'Choisir un logo'}</strong><small>JPEG ou PNG · 256 Kio maximum</small></span><input ref={fileField} type="file" aria-label="Choisir un logo" accept="image/png,image/jpeg" onChange={e=>chooseFile(e.target.files?.[0])}/></label>
 {(file||(!removeLogo&&item?.has_logo))&&<button type="button" className="workspace-button admin-action" onClick={()=>{setFile(null);setRemoveLogo(true);if(fileField.current)fileField.current.value='';}}><Trash2 size={16}/> Retirer le logo</button>}</div>
 </section><section className="estate-section"><SectionTitle icon={<ShieldCheck size={20}/>} title="Clauses personnalisées" sub="Sélectionnez du texte pour le mettre en forme. Le rendu apparaît dans l’aperçu."/>
 <div className="template-format-toolbar" role="group" aria-label="Mise en forme des clauses"><button type="button" className="workspace-button" onClick={()=>format('title')}><HeadingIcon size={17}/> Titre</button><button type="button" className="workspace-button" onClick={()=>format('bold')}><Bold size={17}/> Gras</button><button type="button" className="workspace-button" onClick={()=>format('underline')}><Underline size={17}/> Souligné</button><button type="button" className="workspace-button" onClick={()=>format('number')}><ListOrdered size={17}/> Numérotation</button></div>
 <label className="auth-field">Clauses<textarea ref={field} className="lease-clauses template-clause-input" maxLength={10000-(formatted?PREFIX.length:0)} value={clauses} onChange={e=>setClauses(e.target.value)} placeholder="Rédigez les conditions générales…"/></label>
 <p className="client-hint">{clauses.length} / {10000-(formatted?PREFIX.length:0)} caractères. Les marques de mise en forme sont interprétées dans l’aperçu et à l’impression.</p>
 <div className="admin-note">Les exemples sont une aide à la rédaction, pas des contrats juridiquement certifiés. Faites valider les clauses avant utilisation commerciale au Mali.</div></section></div>
 {preview&&<section className="template-preview" aria-label="Aperçu A4"><div className="template-preview-heading"><strong>Aperçu A4 — données fictives</strong><button type="button" className="workspace-button" onClick={()=>setPreview(false)}>Fermer l’aperçu</button></div><div className="template-paper"><header>{shownLogo&&<img src={shownLogo} alt="Logo de l’entête"/>}<div><strong>{organization}</strong><p>{header}</p></div></header><h3>Contrat de location</h3><p>Référence : EXEMPLE · Brouillon</p><h4>1. Parties et bien loué</h4><p>Bailleur : Exemple<br/>Locataire : Exemple<br/>Bien : Local de démonstration</p><h4>2. Durée et conditions financières</h4><p>Début : JJ/MM/AAAA<br/>Loyer mensuel : 35 000 FCFA<br/>Caution et avance : selon le bail<br/>Jour d’échéance : 5</p><h4>3. Clauses et conditions particulières</h4><ClausePreview value={clauses} formatted={formatted}/><h4>4. Signatures manuscrites</h4><div className="template-signatures"><span>Bailleur</span><span>Locataire</span><span>Agence</span></div></div><p className="client-hint">Aperçu indicatif : la pagination finale dépend du contenu et du navigateur. L’impression réelle est disponible depuis le bail.</p></section>}
 <div className="estate-footer"><button type="button" className="workspace-button" onClick={cancel} disabled={busy}>Annuler</button><button type="submit" className="auth-primary" disabled={busy}><Save size={17}/> {busy?'Enregistrement…':'Enregistrer'}</button></div>
 </form>;
}
