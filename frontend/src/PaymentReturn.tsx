import {useEffect,useRef,useState} from 'react';
import {CheckCircle2,ShieldCheck,RefreshCw,X} from 'lucide-react';
import PaymentSuccessDialog from './PaymentSuccessDialog';
import {paymentPost,type LivePayment} from './subscriptionApi';

function reference(){
 const params=new URLSearchParams(location.search);if(params.has('sandbox_return'))return '';
 let value=params.get('payment_return')??'';if(!value){try{value=sessionStorage.getItem('immo-live-return')??'';}catch{/* unavailable */}}
 return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)?value:'';
}
function clearReturn(){try{sessionStorage.removeItem('immo-live-return');}catch{/* unavailable */}const url=new URL(location.href);url.searchParams.delete('payment_return');history.replaceState(history.state,'',url.pathname+url.search+url.hash);}
export default function PaymentReturn({onConfirmed,onHistory}:{onConfirmed:(payment:LivePayment)=>void;onHistory?:(payment:LivePayment)=>void}){
 const [id,setId]=useState(reference),[message,setMessage]=useState(''),[status,setStatus]=useState<'pending'|'confirmed'|'review'|'cancelled'>('pending'),[visible,setVisible]=useState(true),[retry,setRetry]=useState(0);
 const [confirmed,setConfirmed]=useState<LivePayment|null>(null);
 const callback=useRef(onConfirmed);callback.current=onConfirmed;
 useEffect(()=>{const resume=()=>{const value=reference();if(value){setId(value);setVisible(true);}};window.addEventListener('pageshow',resume);window.addEventListener('focus',resume);return()=>{window.removeEventListener('pageshow',resume);window.removeEventListener('focus',resume);};},[]);
 useEffect(()=>{
  if(!id||!visible)return;
  let stopped=false,timer:ReturnType<typeof setTimeout>|undefined;
  const started=Date.now();
  async function verify(){
   try{
    const p=await paymentPost<LivePayment>('live/'+id+'/refresh/',{});
    if(stopped)return;
    if(p.state==='completed'&&p.accounting_applied){
     clearReturn();setConfirmed(p);setStatus('confirmed');setMessage('Bienvenue ! Votre formule '+p.plan_name+' '+(p.billing==='annual'?'annuelle':'mensuelle')+' est confirmée. Votre espace est actif.');callback.current(p);return;
    }
    if(p.state==='cancelled'||p.state==='review'||p.state==='unknown'){
     clearReturn();setStatus(p.state==='cancelled'?'cancelled':'review');setMessage(p.state==='cancelled'?'Le paiement n’a pas été confirmé. Votre abonnement est inchangé.':'Votre paiement nécessite une vérification par BTDIGIT. Ne payez pas une seconde fois.');return;
    }
    setMessage('Confirmation du paiement en cours. Ne payez pas une seconde fois.');
   }catch{if(stopped)return;setMessage('Confirmation temporairement indisponible. Le serveur poursuivra la vérification.');}
   if(Date.now()-started<90000)timer=setTimeout(verify,5000);
   else {setStatus('review');setMessage('Le paiement reste à confirmer. Le serveur poursuit la vérification. Vous pouvez continuer à utiliser votre espace.');}
  }
  void verify();
  return()=>{stopped=true;if(timer)clearTimeout(timer);};
 },[id,visible,retry]);
 if(!id||!visible)return null;
 if(status==='confirmed'&&confirmed)return <PaymentSuccessDialog sandbox={false} amount={confirmed.amount_xof} plan={confirmed.plan_name+' · '+(confirmed.billing==='annual'?'Annuel':'Mensuel')} message={message} onAccess={()=>{setVisible(false);onConfirmed(confirmed);}} onHistory={onHistory?()=>{setVisible(false);onHistory(confirmed);}:undefined} onClose={()=>setVisible(false)}/>;
 return <div className={'payment-return-alert payment-return-'+status} role="status">{status==='confirmed'?<CheckCircle2 size={26}/>:<ShieldCheck size={26}/>}<div><strong>{status==='confirmed'?'Paiement confirmé':status==='pending'?'Vérification de votre paiement':status==='cancelled'?'Paiement non confirmé':'Paiement à vérifier'}</strong><p>{message||'Nous vérifions votre transaction auprès de SasPay.'}</p></div>{status==='review'&&<button type="button" className="workspace-button" onClick={()=>{setStatus('pending');setRetry(n=>n+1);}}><RefreshCw size={16}/> Actualiser</button>}<button type="button" className="icon-button" aria-label="Fermer le message de paiement" onClick={()=>setVisible(false)}><X size={18}/></button></div>;
}
