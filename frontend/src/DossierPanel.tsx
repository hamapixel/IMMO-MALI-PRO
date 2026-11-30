import {useEffect,useState,type FormEvent} from 'react';
import {platformGet,platformMutate,documentUrl,statusLabel,type Dossier} from './platform';
import {Modal} from './DeviceControls';
import {FileCheck,Download,Trash2} from 'lucide-react';

export default function DossierPanel({orgId}:{orgId:string}){
 const base='my/'+orgId+'/';
 const [d,setD]=useState<Dossier|null>(null);
 const [address,setAddress]=useState('');
 const [reference,setReference]=useState('');
 const [label,setLabel]=useState('');
 const [file,setFile]=useState<File|null>(null);
 const [fileKey,setFileKey]=useState(0);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 const [message,setMessage]=useState('');
 const [confirm,setConfirm]=useState<{title:string;action:()=>Promise<void>}|null>(null);
 function apply(value:Dossier){setD(value);setAddress(value.address);setReference(value.reference);}
 useEffect(()=>{const c=new AbortController();setD(null);setError('');setMessage('');platformGet<Dossier>(base+'dossier/',c.signal).then(x=>{if(!c.signal.aborted)apply(x);}).catch(e=>{if(!c.signal.aborted)setError(e.message);});return()=>c.abort();},[base]);
 async function run(action:()=>Promise<void>){if(busy)return;setBusy(true);setError('');setMessage('');try{await action();}catch(e){setError(e instanceof Error?e.message:'Opération impossible.');}finally{setBusy(false);}}
 const editable=d?.status==='draft'||d?.status==='rejected';
 function save(e:FormEvent){e.preventDefault();void run(async()=>{apply(await platformMutate<Dossier>(base+'dossier/',{address,reference},'PATCH'));setMessage('Informations enregistrées.');});}
 function upload(e:FormEvent){e.preventDefault();if(!file)return;void run(async()=>{if(file.size>2*1024*1024)throw new Error('PDF de 2 Mo maximum.');const form=new FormData();form.append('label',label);form.append('file',file);await platformMutate(base+'documents/',form);const fresh=await platformGet<Dossier>(base+'dossier/');setD(fresh);setLabel('');setFile(null);setFileKey(n=>n+1);setMessage('Pièce ajoutée.');});}
 return <section className="workspace-card"><div className="admin-section-heading"><div><h2>Dossier administratif</h2><p className="workspace-muted">Transmettez les justificatifs à BTDIGIT. Ils ne sont jamais publiés.</p></div><FileCheck size={24}/></div>
 {error&&<p role="alert" className="auth-error">{error}</p>}{message&&<p role="status" className="auth-success">{message}</p>}
 {!d?!error&&<p>Chargement…</p>:<>
 <span className="workspace-pill">{statusLabel(d.status)}</span>{d.reason&&<p className="admin-note">Décision BTDIGIT : {d.reason}</p>}
 <form onSubmit={save}><label className="auth-field">Adresse du siège ou domicile professionnel<input value={address} onChange={e=>setAddress(e.target.value)} maxLength={250} required disabled={!editable||busy}/></label><label className="auth-field">Référence administrative (facultative)<input value={reference} onChange={e=>setReference(e.target.value)} maxLength={120} disabled={!editable||busy}/></label>{editable&&<button className="workspace-button" disabled={busy}>Enregistrer les informations</button>}</form>
 <h3 className="mt-5">Pièces justificatives ({d.documents.length}/6)</h3>
 <div className="workspace-list">{d.documents.map(doc=><article className="workspace-item admin-row" key={doc.id}><div><h3>{doc.label}</h3><p className="workspace-muted">{Math.ceil(doc.size/1024)} Ko · PDF</p></div><div className="workspace-inline"><a className="workspace-button admin-action" href={documentUrl(base+'documents/'+doc.id+'/')} download><Download size={16}/> Télécharger</a>{editable&&<button className="icon-button workspace-danger" aria-label={'Retirer '+doc.label} disabled={busy} onClick={()=>setConfirm({title:'Retirer cette pièce ?',action:async()=>{await platformMutate(base+'documents/'+doc.id+'/delete/',{},'DELETE');setD(await platformGet<Dossier>(base+'dossier/'));}})}><Trash2 size={16}/></button>}</div></article>)}</div>
 {editable&&<><form onSubmit={upload} className="admin-form"><label className="auth-field">Intitulé du document<input required value={label} onChange={e=>setLabel(e.target.value)} maxLength={100}/></label><label className="auth-field">Fichier PDF (2 Mo maximum)<input key={fileKey} type="file" accept="application/pdf,.pdf" required onChange={e=>setFile(e.target.files?.[0]??null)}/></label><button className="workspace-button" disabled={busy||!file||d.documents.length>=6}>Ajouter la pièce</button></form><button className="auth-primary" disabled={busy||!d.address||!d.documents.length} onClick={()=>setConfirm({title:'Soumettre le dossier ?',action:async()=>{apply(await platformMutate<Dossier>(base+'submit/',{}));setMessage('Dossier transmis à BTDIGIT.');}})}>Soumettre pour vérification</button></>}
 </>}
 {confirm&&<Modal title={confirm.title} onClose={()=>setConfirm(null)}><p>Confirmez cette opération sur votre dossier administratif.</p><div className="dialog-actions"><button className="workspace-button" onClick={()=>setConfirm(null)}>Annuler</button><button className="auth-primary" onClick={()=>{const action=confirm.action;setConfirm(null);void run(action);}}>Confirmer</button></div></Modal>}
 </section>;
}
