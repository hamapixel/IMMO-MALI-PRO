import {useEffect,useRef,useState} from 'react';
import {CheckCircle2,ShieldCheck,RefreshCw,X} from 'lucide-react';
import PaymentSuccessDialog from './PaymentSuccessDialog';
import {paymentPost,type Checkout} from './subscriptionApi';

function reference(){
 const params=new URLSearchParams(location.search);
 let value=params.get('sandbox_return')??'';
 // Explicit live returns must never be treated as sandbox returns.
 if(params.has('payment_return'))return '';
 if(!value){try{value=sessionStorage.getItem('immo-sandbox-return')??'';}catch{/* storage unavailable */}}
 return /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)?value:'';
}
function clearReturn(id:string){
 try{if(sessionStorage.getItem('immo-sandbox-return')===id)sessionStorage.removeItem('immo-sandbox-return');}catch{/* storage unavailable */}
 const url=new URL(location.href);
 if(url.searchParams.get('sandbox_return')===id){url.searchParams.delete('sandbox_return');history.replaceState(history.state,'',url.pathname+url.search+url.hash);}
}
export default function SandboxPaymentReturn({onConfirmed,onHistory}:{onConfirmed:(payment:Checkout)=>void;onHistory?:(payment:Checkout)=>void}){
 const [id]=useState(reference),[visible,setVisible]=useState(true),[status,setStatus]=useState<'pending'|'confirmed'|'cancelled'|'review'>('pending'),[message,setMessage]=useState(''),[retry,setRetry]=useState(0);
 const [confirmed,setConfirmed]=useState<Checkout|null>(null);
 const callback=useRef(onConfirmed);callback.current=onConfirmed;
 useEffect(()=>{
  if(!id||!visible)return;
  let stopped=false,timer:ReturnType<typeof setTimeout>|undefined;
  const started=Date.now();
  async function verify(){
   try{
    const p=await paymentPost<Checkout>('intents/'+id+'/sandbox/refresh/',{});
    if(stopped)return;
    if(p.intent_id!==id||p.sandbox!==true||p.accounting_applied!==false)throw new Error('Réponse de test incohérente.');
    if(p.state==='completed'){
     if(typeof p.organization_id!=='string'||!p.organization_id)throw new Error('Organisation absente.');
     clearReturn(id);setConfirmed(p);setStatus('confirmed');setMessage('Bienvenue ! Votre paiement de test a été confirmé. Votre abonnement réel reste inchangé.');callback.current(p);return;
    }
    if(p.state==='failed'||p.state==='cancelled'){
     clearReturn(id);setStatus('cancelled');setMessage('Le paiement de test n’a pas abouti. Aucun abonnement modifié.');return;
    }
    if(p.state!=='pending'){setStatus('review');setMessage('La session de test nécessite une vérification. Ne relancez pas le paiement.');return;}
    setMessage('Confirmation du paiement de test en cours.');
   }catch{if(stopped)return;setMessage('Confirmation du test temporairement indisponible.');}
   if(Date.now()-started<90000)timer=setTimeout(verify,5000);
   else{setStatus('review');setMessage('Le test reste à confirmer. Consultez votre historique ou actualisez cette vérification.');}
  }
  void verify();
  return()=>{stopped=true;if(timer)clearTimeout(timer);};
 },[id,visible,retry]);
 if(!id||!visible)return null;
 if(status==='confirmed'&&confirmed)return <PaymentSuccessDialog sandbox amount={confirmed.amount_xof} message={message} onAccess={()=>{setVisible(false);onConfirmed(confirmed);}} onHistory={onHistory?()=>{setVisible(false);onHistory(confirmed);}:undefined} onClose={()=>setVisible(false)}/>;
 return <div className={'payment-return-alert payment-return-'+status} role="status">{status==='confirmed'?<CheckCircle2 size={26}/>:<ShieldCheck size={26}/>}<div><strong>{status==='confirmed'?'Paiement de test confirmé':status==='pending'?'Vérification du paiement de test':status==='cancelled'?'Test non confirmé':'Test à vérifier'}</strong><p>{message||'Nous vérifions votre transaction Sandbox auprès de SasPay.'}</p></div>{status==='review'&&<button type="button" className="workspace-button" onClick={()=>{setStatus('pending');setRetry(n=>n+1);}}><RefreshCw size={16}/> Actualiser</button>}<button type="button" className="icon-button" aria-label="Fermer le message de test" onClick={()=>setVisible(false)}><X size={18}/></button></div>;
}
