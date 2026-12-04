import {ArrowRight,CheckCircle2,ReceiptText,ShieldCheck} from 'lucide-react';
import {Modal} from './DeviceControls';

type Props={sandbox:boolean;amount?:number;plan?:string;message:string;onHistory?:()=>void;onAccess:()=>void;onClose:()=>void};
export default function PaymentSuccessDialog({sandbox,amount,plan,message,onHistory,onAccess,onClose}:Props){
 const title=sandbox?'Paiement de test confirmé':'Paiement confirmé';
 const money=typeof amount==='number'&&Number.isSafeInteger(amount)&&amount>0?new Intl.NumberFormat('fr-FR').format(amount)+' FCFA':null;
 return <Modal title="Confirmation SasPay" onClose={onClose}><div className="payment-success-dialog">
  <div className="payment-success-emblem"><CheckCircle2 size={38} strokeWidth={1.8}/></div>
  <span className="payment-success-kicker">{sandbox?'MODE TEST · SANDBOX':'ABONNEMENT CONFIRMÉ'}</span>
  <div role="status" aria-live="polite"><h3>{title}</h3><p>{message}</p></div>
  {money&&<div className="payment-success-summary"><span>{sandbox?'Montant simulé':'Montant confirmé'}</span><strong>{money}</strong>{plan&&<small>{plan}</small>}</div>}
  <div className="payment-success-actions"><button type="button" className="auth-primary" onClick={onAccess}>Accéder à mon logiciel <ArrowRight size={18}/></button>{onHistory&&<button type="button" className="workspace-button" onClick={onHistory}><ReceiptText size={18}/> Vérifier mon paiement</button>}</div>
  <p className="payment-success-foot"><ShieldCheck size={16}/><span>Confirmation vérifiée auprès de SasPay{sandbox?' · Aucun argent réel encaissé':''}</span></p>
 </div></Modal>;
}
