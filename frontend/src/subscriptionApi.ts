import {apiFetch} from './sessionEvents';
export type Billing='monthly'|'annual';
export type Checkout={intent_id:string;organization_id:string;amount_xof:number;state:string;checkout_url:string|null;sandbox:boolean;accounting_applied:boolean};
export type Intent={id:string;amount_xof:number;currency:string;state:string;expires_at:string;checkout_enabled:boolean};
export type PaymentRecord=Intent&{plan_id:number;billing:Billing;created_at:string;checkout:Checkout|null};
export type PaymentHistory={items:PaymentRecord[];page:number;pages:number;count:number;sandbox_enabled:boolean};
async function parse<T>(r:Response):Promise<T>{
 let data:unknown;try{data=await r.json();}catch{throw new Error('Service indisponible.');}
 if(!r.ok){const d=typeof data==='object'&&data!==null&&'detail'in data?data.detail:data;throw new Error(typeof d==='string'?d:Array.isArray(d)?d.join(' '):'Opération refusée.');}
 return data as T;
}
export async function paymentGet<T>(path:string,signal?:AbortSignal){return parse<T>(await apiFetch('/api/v1/payments/'+path,{credentials:'same-origin',cache:'no-store',signal}));}
export async function paymentPost<T>(path:string,payload:object){
 const csrf=await parse<{csrfToken:string}>(await apiFetch('/api/v1/auth/csrf/',{credentials:'same-origin',cache:'no-store'}));
 return parse<T>(await apiFetch('/api/v1/payments/'+path,{method:'POST',credentials:'same-origin',cache:'no-store',headers:{'Content-Type':'application/json','X-CSRFToken':csrf.csrfToken},body:JSON.stringify(payload)}));
}
export function safeCheckout(url:string|null,mode:'live'|'sandbox'='live'){
 if(!url||url.length>300||/[\\\s\u0000-\u001f\u007f]/.test(url))return null;
 try{const u=new URL(url);return u.protocol==='https:'&&u.host===(mode==='sandbox'?'sandbox-checkout.saspay.me':'pay.saspay.me')&&!u.username&&!u.password&&!u.search&&!u.hash&&(mode==='sandbox'?u.pathname!=='/':u.pathname.startsWith('/checkout/'))?u.href:null;}catch{return null;}
}

export type LivePayment={id:string;organization_id:string;plan_id:number;plan_name:string;billing:Billing;amount_xof:number;state:'creating'|'unknown'|'pending'|'review'|'completed'|'cancelled';created_at:string;checkout_url:string|null;accounting_applied:boolean};
export type LiveHistory={enabled:boolean;items:LivePayment[];page:number;pages:number;count:number};

export function rememberLivePayment(id:string){try{sessionStorage.setItem('immo-live-return',id);}catch{/* browser storage unavailable */}}

// Same-tab navigation lets the hosted checkout return to the authenticated app.
export function openSandboxCheckout(id:string,url:string){
 const link=safeCheckout(url,'sandbox');if(!link)throw new Error('URL de paiement de test invalide.');
 try{sessionStorage.setItem('immo-sandbox-return',id);}catch{/* storage unavailable */}
 window.location.assign(link);
}
